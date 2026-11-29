"""Paired, offline-only replay capacity and hard target synchronization experiments."""

import argparse
import copy
import random
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from src.data_processing.common import file_hash, read, records

from .dqn import masked_target
from .finetune import new_policy
from .offline_guard import no_network
from .offline_training import tensors, write_csv
from .provider import dump, load_config

CONFIG = Path("configs/offline-ablation-v5.json")


def pool_indices(rows, group, seed):
    """Apply FIFO in original merge order, or sample proportionally within the two sources."""
    n = min(group["capacity"], len(rows))
    if group["retention"] == "fifo":
        return list(range(len(rows) - n, len(rows)))
    if group["retention"] != "source_stratified":
        raise ValueError("Unknown retention rule")
    sources = sorted({r["data_source"] for r in rows})
    if len(sources) != 2:
        raise ValueError("Stratification expects the two original source archives")
    buckets = [[i for i, r in enumerate(rows) if r["data_source"] == s] for s in sources]
    first = round(n * len(buckets[0]) / len(rows))
    rng = random.Random(f"retention:{seed}")
    return sorted(rng.sample(buckets[0], first) + rng.sample(buckets[1], n - first))


def load_archives(cfg, varchive):
    """Verify frozen inputs against recorded hashes and isolate the three task partitions."""
    v3 = Path(cfg["runs"])
    v2 = Path(cfg["offline_training"]["output"])
    manifest = read(v3 / "dataset/dataset_manifest.json")
    train_path = v3 / "dataset/combined_transitions.jsonl"
    history = v2 / "dataset/transitions.jsonl"
    init = v3 / "checkpoints/update_0000.pt"
    reference = v3 / "checkpoints/update_0500.pt"
    checks = read(v3 / "metrics/integrity.json")["checkpoints"]
    expected = {
        train_path: manifest["sha256"],
        history: manifest["source_hash"],
        init: checks[init.name]["sha256"],
        reference: checks[reference.name]["sha256"],
    }
    if any(file_hash(p) != sha for p, sha in expected.items()):
        raise ValueError("Historical data/checkpoint digest mismatch")
    train = list(records(train_path))
    diag = [r for r in records(history) if r["subset"] == "diagnostic"]
    val = []
    selection = varchive / "task_selection.json"
    expected[selection] = file_hash(selection)
    for task in read(selection)["tasks"]:
        p = varchive / "dqn" / task["task_id"] / "steps.jsonl"
        expected[p] = file_hash(p)
        val.extend(records(p))
    partitions = [{r["task_id"] for r in rs} for rs in (train, diag, val)]
    if (len(train), len(diag), len(val)) != (982, 165, 92) or any(
        a & b for i, a in enumerate(partitions) for b in partitions[i + 1 :]
    ):
        raise ValueError("Unexpected or overlapping partitions")
    for rs in (train, diag, val):
        if len({(r["episode_id"], r["step_id"]) for r in rs}) != len(rs) or any(
            not r["action_mask"][r["action"]] for r in rs
        ):
            raise ValueError("Duplicate or illegal recorded transition")
    if not all(r["subset"] == "train" for r in train):
        raise ValueError("Only train experience may be sampled")
    # The generic tensor loader also returns a historical V1 encoding, unused here.
    for r in train:
        r.setdefault("original_state", r["state"])
    return train, diag, val, init, reference, expected


@torch.inference_mode()
def diagnostics(policy, batch, fixed):
    """Compare current-target TD with a sync-independent online Bellman residual on observed actions."""
    s, a, reward, sp, next_mask, done, mask = batch[:7]
    pred, target = policy.td_values(s, a, reward, sp, next_mask, done)
    online_y = reward + policy.cfg["gamma"] * masked_target(policy.online(sp), next_mask, done)
    q = policy.online(s)
    greedy = q.masked_fill(~mask, -torch.inf).argmax(1)
    if not mask.gather(1, greedy[:, None]).all() or not torch.isfinite(q[mask]).all():
        raise ValueError("Invalid greedy action or Q")
    return dict(
        td_mae=(pred - target).abs().mean().item(),
        bellman_mae=(pred - online_y).abs().mean().item(),
        initial_target_mae=(pred - fixed).abs().mean().item(),
        q_max=q[mask].max().item(),
        strong_fraction=(greedy % 2).float().mean().item(),
    )


def train_one(cfg, opt, group, seed, train, diag, val, init, reference, output):
    settings = copy.deepcopy(cfg)
    settings["dqn"].update(capacity=group["capacity"], sync=group["sync"])
    settings["seed"] = seed
    policy = new_policy(settings)
    policy.load(init, weights_only=True)
    indices = pool_indices(train, group, seed)
    pool = [train[i] for i in indices]
    x, d = tensors(pool, policy), tensors(diag, policy)
    fixed = policy.td_values(*d[:6])[1]
    rng = random.Random(seed)
    train_rows, metrics = [], []
    steps = cfg["fine_tuning"]["updates"]
    draws = Counter()
    for step in range(steps + 1):
        if step:
            sample = rng.sample(range(len(pool)), policy.cfg["batch"])
            draws.update(sample)
            idx = torch.tensor(sample, device=policy.device)
            loss, _, _, norm = policy.optimize(*(z[idx] for z in x[:6]))
            sync = step % group["sync"] == 0
            if sync:
                policy.target.load_state_dict(policy.online.state_dict())
            train_rows.append(dict(update=step, loss=loss.item(), gradient_norm=norm.item(), sync=int(sync)))
        if step % opt["diagnostic_interval"] == 0 or step == steps:
            metrics.append(dict(update=step, **diagnostics(policy, d, fixed)))
    if not np.isfinite([[r["loss"], r["gradient_norm"]] for r in train_rows]).all() or not all(
        np.isfinite(list(r.values())).all() for r in metrics
    ):
        raise ValueError("Non-finite optimization or diagnostic")
    policy.save(output, dict(gradient_updates=steps, new_environment_steps=0, seed=seed, group=group))
    restored = new_policy(settings)
    restored.load(output, weights_only=True)
    if any(
        not torch.equal(v, restored.online.state_dict()[k]) for k, v in policy.online.state_dict().items()
    ):
        raise ValueError("Weights differ after reload")
    actual = torch.load(reference, weights_only=True, map_location=policy.device)["online"]
    delta = max((v - actual[k]).abs().max().item() for k, v in policy.online.state_dict().items())
    choices = []
    for r in val:
        # Use the same single-state evaluation path as the original deployed policy.
        action, _ = policy.choose(r["state"], r["action_mask"], training=False)
        choices.append(
            dict(
                task_id=r["task_id"],
                step=r["step_id"],
                recorded=r["action"],
                greedy=action,
                recorded_mismatch=r["evaluation"]["mismatch"],
                legal=int(r["action_mask"][action]),
            )
        )
    frac = np.mean([r["greedy"] != r["recorded"] for r in choices])
    mse = [r["bellman_mae"] for r in metrics]
    updates = [r["update"] for r in metrics]
    result = dict(
        pool=len(pool),
        tasks=len({r["task_id"] for r in pool}),
        v3=sum(r["data_source"] == "real-collection-v3" for r in pool),
        distinct_sampled=len(draws),
        draws=sum(draws.values()),
        syncs=sum(r["sync"] for r in train_rows),
        bellman_auc=np.trapezoid(mse, updates) / steps,
        **metrics[-1],
        last50_loss=np.mean([r["loss"] for r in train_rows[-50:]]),
        changed_v4=frac,
        weight_delta_from_v3=delta,
    )
    return train_rows, metrics, choices, result, str(policy.device)


def run(config, destination=None):
    opt = read(config)
    cfg = load_config(Path(opt["v3_config"]))
    out = destination or Path(opt["output"])
    train, diag, val, init, ref, source = load_archives(cfg, Path(opt["validation_archive"]))
    out.mkdir(parents=True, exist_ok=False)
    (out / "checkpoints").mkdir()
    logs = {k: [] for k in ("training", "diagnostics", "archived-decisions", "results")}
    start = time.monotonic()
    with no_network() as guard:
        for group, g in opt["groups"].items():
            for seed in opt["seeds"]:
                path = out / "checkpoints" / f"{group}-{seed}.pt"
                training, metrics, decisions, result, device = train_one(
                    cfg, opt, g, seed, train, diag, val, init, ref, path
                )
                for key, rows in zip(logs, (training, metrics, decisions, [result]), strict=True):
                    logs[key].extend(dict(group=group, seed=seed, **r) for r in rows)
                if (
                    group == "reference"
                    and seed == cfg["seed"]
                    and (result["weight_delta_from_v3"] > 1e-5 or result["changed_v4"] != 0)
                ):
                    raise ValueError("Reference failed to reproduce the V3 policy")
    for name, rows in logs.items():
        write_csv(out / (name + ".csv"), rows)
    if guard["blocked"] or any(file_hash(p) != sha for p, sha in source.items()):
        raise ValueError("Offline/provenance check failed")
    dump(
        out / "manifest.json",
        dict(
            config=opt,
            effective_training=cfg["fine_tuning"],
            dqn=cfg["dqn"],
            device=device,
            pytorch=str(torch.__version__),
            wall_seconds=time.monotonic() - start,
            code_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            source_hashes={str(k): v for k, v in source.items()},
            checkpoints={p.name: file_hash(p) for p in sorted((out / "checkpoints").glob("*.pt"))},
            model_requests=0,
            blocked_requests=guard["blocked"],
            train_tasks=len({r["task_id"] for r in train}),
            diagnostic_tasks=len({r["task_id"] for r in diag}),
            training_rows=len(train),
            diagnostic_rows=len(diag),
            archived_v4_steps=len(val),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=CONFIG)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    run(args.config, args.output)
