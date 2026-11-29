"""Two-stage, offline DQN ablation from seed-specific random initializations."""

import argparse
import copy
import hashlib
import itertools
import multiprocessing
import random
import shutil
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import torch

from src.data_processing.common import file_hash, read, records

from .dqn import Policy, masked_target
from .finetune import new_policy
from .offline_ablation import pool_indices
from .offline_guard import no_network
from .offline_training import tensors, write_csv
from .provider import dump, load_config

CONFIG = Path("configs/from-scratch-ablation.json")


def archives(opt):
    first, second = (load_config(Path(opt[k])) for k in ("stage1_config", "stage2_config"))
    v2 = Path(first["offline_training"]["output"])
    v3 = Path(second["runs"])
    old = v2 / "dataset/transitions.jsonl"
    merged = v3 / "dataset/combined_transitions.jsonl"
    meta = read(v3 / "dataset/dataset_manifest.json")
    hashes = {str(p): file_hash(p) for p in (old, merged)}
    if hashes != {str(old): meta["source_hash"], str(merged): meta["sha256"]}:
        raise ValueError("Archive hash mismatch")
    rows = list(records(old))
    history = [r for r in rows if r["subset"] == "train"]
    diag = [r for r in rows if r["subset"] == "diagnostic"]
    data = list(records(merged))
    if (len(history), len(data), len(diag)) != (784, 982, 165):
        raise ValueError("Unexpected archive size")
    if any(
        any(
            r[k] != c[k]
            for k in (
                "transition_id",
                "task_id",
                "state",
                "action_mask",
                "action",
                "new_reward",
                "next_state",
                "next_action_mask",
                "done",
            )
        )
        for r, c in zip(history, data[: len(history)], strict=True)
    ):
        raise ValueError("Historical train rows or their order changed")
    train_ids = {r["task_id"] for r in data}
    allowed = {r["task_id"] for r in records(Path(second["dataset"]) / "tasks/train_tasks.jsonl")}
    if (
        not all(r["subset"] == "train" for r in data)
        or train_ids & {r["task_id"] for r in diag}
        or not train_ids.union(r["task_id"] for r in diag) <= allowed
        or len({r["transition_id"] for r in data}) != len(data)
    ):
        raise ValueError("Duplicate or overlapping partitions")
    for row in data + diag:
        if not row["action_mask"][row["action"]] or bool(any(row["next_action_mask"])) == row["done"]:
            raise ValueError("Invalid archived action mask")
        row.setdefault("original_state", row["state"])
    return first, second, history, data, diag, hashes


def weight_hash(net):
    h = hashlib.sha256()
    for v in net.state_dict().values():
        h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


@torch.inference_mode()
def measure(policy, d):
    s, a, r, sp, mask, done, legal = d[:7]
    q = policy.online(s)
    pred, target = policy.td_values(*d[:6])
    residual = (pred - r - policy.cfg["gamma"] * masked_target(policy.online(sp), mask, done)).abs()
    greedy = q.masked_fill(~legal, -torch.inf).argmax(1)
    if not legal.gather(1, greedy[:, None]).all():
        raise ValueError("Illegal diagnostic action")
    values = dict(
        bellman_mae=residual.mean().item(),
        target_mae=(pred - target).abs().mean().item(),
        terminal_mae=residual[done].mean().item(),
        q_max=q[legal].max().item(),
        strong_fraction=(greedy % 2).float().mean().item(),
    )
    if not np.isfinite(list(values.values())).all():
        raise ValueError("Nonfinite diagnostic")
    return values


def fresh_settings(cfg, seed, capacity, sync, device):
    cfg = copy.deepcopy(cfg)
    cfg["seed"] = seed
    cfg["dqn"].update(capacity=capacity, sync=sync, device=device)
    return cfg


def settings_grid(opt):
    fifo = list(itertools.product(["fifo"], opt["capacities"], opt["sync_intervals"], opt["seeds"]))
    extra = opt.get("source_stratified")
    if extra:
        fifo.extend(
            itertools.product(["source_stratified"], extra["capacities"], [extra["sync"]], opt["seeds"])
        )
    return fifo


def run_name(retention, cap, sync, seed):
    prefix = "pool" if retention == "fifo" else "source-stratified"
    return f"{prefix}-{cap}-sync-{sync}-seed-{seed}"


def select_pool(src, retention, cap, seed):
    """For a single archive source the stratified control reduces to uniform retention."""
    if retention == "source_stratified" and len({r["data_source"] for r in src}) == 1:
        indices = sorted(random.Random(f"retention:{seed}").sample(range(len(src)), min(cap, len(src))))
    else:
        indices = pool_indices(src, dict(capacity=cap, retention=retention), seed)
    return [src[i] for i in indices]


def train(args):
    opt, root, retention, cap, sync, seed = args
    torch.set_num_threads(1)
    with no_network() as guard:
        first, second, history, data, diag, _ = archives(opt)
        path = root / run_name(retention, cap, sync, seed)
        path.mkdir()
        v2 = Path(first["offline_training"]["output"])
        cfg1, cfg2 = [fresh_settings(c, seed, cap, sync, opt["device"]) for c in (first, second)]
        p = Policy(cfg1, read(v2 / "config_snapshot.json"))
        initial = weight_hash(p.online)
        assert not p.optimizer.state and initial == weight_hash(p.target)
        d = tensors(diag, p)
        ds = [dict(update=0, **measure(p, d))]
        updates = 0
        logs = []
        stages = []
        for stage, (src, total) in enumerate(
            (
                (history, first["offline_training"]["gradient_updates"]),
                (data, second["fine_tuning"]["updates"]),
            ),
            1,
        ):
            if stage == 2:
                previous = p
                p = new_policy(cfg2)
                for module in (p.online, p.target):
                    module.load_state_dict(previous.online.state_dict())
                assert not p.optimizer.state and weight_hash(p.online) == stages[-1]["weights"]
            batch = p.cfg["batch"]
            pool = select_pool(src, retention, cap, seed)
            x = tensors(pool, p)[:6]
            rng = random.Random(seed)  # V3 restarts its sampler and Adam at the stage boundary.
            sampled = hashlib.sha256()
            used = set()
            for step in range(1, total + 1):
                idx = rng.sample(range(len(pool)), batch)
                sampled.update(np.asarray(idx, dtype="<u2").tobytes())
                used.update(idx)
                selection = torch.tensor(idx, device=p.device)
                loss, _, _, norm = p.optimize(*(z[selection] for z in x))
                updates += 1
                synced = step % sync == 0
                if synced:
                    p.target.load_state_dict(p.online.state_dict())
                logs.append(
                    dict(
                        update=updates, stage=stage, loss=loss.item(), grad_norm=norm.item(), sync=int(synced)
                    )
                )
                if updates % opt["diagnostic_interval"] == 0:
                    ds.append(dict(update=updates, **measure(p, d)))
            if not np.isfinite([[r["loss"], r["grad_norm"]] for r in logs[-total:]]).all():
                raise ValueError("Nonfinite optimization")
            info = dict(
                stage=stage,
                updates=total,
                pool=len(pool),
                tasks=len({r["task_id"] for r in pool}),
                new_rows=sum(r["data_source"] == "real-collection-v3" for r in pool),
                distinct_sampled=len(used),
                draw_hash=sampled.hexdigest(),
                weights=weight_hash(p.online),
                lr=p.optimizer.param_groups[0]["lr"],
            )
            stages.append(info)
            p.save(
                path / f"update-{updates}.pt",
                dict(
                    gradient_updates=updates,
                    new_environment_steps=0,
                    seed=seed,
                    capacity=cap,
                    sync=sync,
                    stage=stage,
                    stage_updates=total,
                    initial_weights=initial,
                ),
            )
        write_csv(path / "training.csv", logs)
        write_csv(path / "diagnostics.csv", ds)
        result = dict(
            retention=retention,
            capacity=cap,
            sync=sync,
            seed=seed,
            initial_weights=initial,
            stages=stages,
            model_api_calls=0,
            blocked_requests=guard["blocked"],
        )
        dump(path / "result.json", result)
        return path.name


def run(opt, root, workers):
    with no_network():
        first, second, history, data, diag, hashes = archives(opt)
    root.mkdir(parents=True, exist_ok=False)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    tasks = [(opt, root, *setting) for setting in settings_grid(opt)]
    reused = []
    provenance = None
    if prior := opt.get("reuse"):
        old = Path(prior)
        prior_manifest = read(old / "manifest.json")
        for k in ("device", "stage1_config", "stage2_config", "seeds", "diagnostic_interval"):
            if opt[k] != prior_manifest["config"][k]:
                raise ValueError(f"Incompatible prior configuration: {k}")
        if hashes != prior_manifest["source_hashes"] or prior_manifest["python_torch_version"] != str(
            torch.__version__
        ):
            raise ValueError("Prior inputs or torch version differ")
        provenance = dict(path=prior, manifest_sha256=file_hash(old / "manifest.json"))
        for name in prior_manifest["runs"]:
            if name not in {run_name(*x[2:]) for x in tasks}:
                raise ValueError("Unexpected prior cell")
            shutil.copytree(old / name, root / name)
            reused.append(name)
        tasks = [x for x in tasks if run_name(*x[2:]) not in reused]
    start = time.monotonic()
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as executor:
        new_runs = list(executor.map(train, tasks))
    results = reused + new_runs
    if any(file_hash(Path(p)) != sha for p, sha in hashes.items()):
        raise ValueError("Source data changed")
    dump(
        root / "manifest.json",
        dict(
            config=opt,
            workers=workers,
            device=opt["device"],
            runs=results,
            reused_runs=reused,
            new_run_count=len(new_runs),
            reuse_origin=provenance,
            code_commit=commit,
            python_torch_version=str(torch.__version__),
            elapsed_seconds=time.monotonic() - start,
            source_hashes=hashes,
            stage1_rows=len(history),
            stage2_rows=len(data),
            diagnostic_rows=len(diag),
            diagnostic_tasks=len({r["task_id"] for r in diag}),
            first_updates=first["offline_training"]["gradient_updates"],
            second_updates=second["fine_tuning"]["updates"],
            external_api_calls=0,
            new_episodes=0,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int)
    args = parser.parse_args()
    config = read(args.config)
    run(config, args.output or Path(config["output"]), args.workers or config["workers"])
