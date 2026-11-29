"""Pretrain a fresh masked DQN on the training partition of archived behavior data."""

import argparse
import csv
import random
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from src.data_processing.common import digest, file_hash, jsonl, read

from .dqn import Policy
from .offline_dataset import CONFIG, fingerprints, paths, require
from .offline_guard import no_network
from .provider import dump, load_config


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def tensors(rows, policy):
    fields = [
        ("state", torch.float32),
        ("action", torch.long),
        ("new_reward", torch.float32),
        ("next_state", torch.float32),
        ("next_action_mask", torch.bool),
        ("done", torch.bool),
        ("action_mask", torch.bool),
        ("original_state", torch.float32),
    ]
    return [torch.tensor([r[k] for r in rows], dtype=d, device=policy.device) for k, d in fields]


@torch.no_grad()
def diagnostic(policy, batch, rows, oldnet, group, step):
    predicted, target = policy.td_values(*batch[:6])
    q = policy.online(batch[0])
    mask = batch[6]
    legal = q[mask].cpu().numpy()
    greedy = q.masked_fill(~mask, -torch.inf).argmax(dim=1)
    v1 = oldnet(batch[7]).masked_fill(~mask, -torch.inf).argmax(dim=1)
    td = (target - predicted).abs().cpu().numpy()
    invalid = int((~mask.gather(1, greedy[:, None])).sum().item())
    require(np.isfinite(legal).all() and np.isfinite(td).all() and invalid == 0, "Invalid offline diagnostic")
    metric = dict(
        update=step,
        subset=group,
        states=len(rows),
        huber=F.smooth_l1_loss(predicted, target).item(),
        td_mae=float(td.mean()),
        td_p90=float(np.percentile(td, 90)),
        td_max=float(td.max()),
        q_mean=float(legal.mean()),
        q_min=float(legal.min()),
        q_p90=float(np.percentile(legal, 90)),
        q_max=float(legal.max()),
        invalid_greedy=invalid,
    )
    choices = [
        dict(
            transition_id=r["transition_id"],
            subset=group,
            historical=r["action"],
            v1=int(a),
            v2=int(b),
            legal_mask=r["action_mask"],
            legal_q=[v if on else None for v, on in zip(qs, r["action_mask"])],
        )
        for r, a, b, qs in zip(rows, v1.tolist(), greedy.tolist(), q.tolist(), strict=True)
    ]
    return metric, choices


def run(cfg, guard):
    source, out = paths(cfg)
    opts = cfg["offline_training"]
    folder = out / "dataset"
    dm = read(folder / "dataset_manifest.json")
    identity = read(source / "config_snapshot.json")
    require(
        dm["config_hash"] == digest(cfg)
        and dm["source_checkpoint_sha256"] == file_hash(source / "checkpoint.pt"),
        "Dataset/config identity mismatch",
    )
    for name, sha in dm["artifact_sha256"].items():
        require(file_hash(folder / name) == sha, f"Dataset artifact changed: {name}")
    data = torch.load(folder / "replay_buffer.pt", weights_only=True, map_location="cpu")
    subsets = {g: [r for r in data if r["subset"] == g] for g in ("train", "diagnostic")}
    train = subsets["train"]
    diag = subsets["diagnostic"]
    require(not {r["task_id"] for r in train}.intersection(r["task_id"] for r in diag), "Partition leakage")
    require(0 < cfg["dqn"]["batch"] <= len(train) <= cfg["dqn"]["capacity"], "Batch or capacity mismatch")
    require(
        opts["gradient_updates"] >= 1 and min(opts["diagnostic_interval"], opts["checkpoint_interval"]) > 0,
        "Invalid training intervals",
    )
    cpdir = out / "checkpoints"
    cpdir.mkdir(exist_ok=False)
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    metrics = out / "metrics"
    metrics.mkdir(exist_ok=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    dump(
        out / "config_snapshot.json",
        dict(
            config=cfg,
            git_commit=commit,
            source=identity["git_commit"],
            prompts=identity["prompts"],
            dataset_version=identity["dataset_version"],
            offline_dataset=digest(dm),
        ),
    )
    # Only the frozen reference reads V1 weights. V2 and Adam are initialized afresh.
    policy = Policy(cfg, identity)
    old = Policy(identity["config"], identity)
    old.load(source / "checkpoint.pt", weights_only=True)
    require(policy.schema != old.schema, "V1/V2 schema collision")
    try:
        policy.load(source / "checkpoint.pt", weights_only=True)
    except ValueError:
        pass
    else:
        raise ValueError("V2 accepted V1 weights")
    batches = {k: tensors(rs, policy) for k, rs in subsets.items()}
    sampler = random.Random(cfg["seed"])
    counts = Counter()
    history = []
    diagnostics = []
    final_choices = []
    checkpoints = []
    total = opts["gradient_updates"]
    start = time.monotonic()
    for step in range(total + 1):
        if step:
            indices = sampler.sample(range(len(train)), cfg["dqn"]["batch"])
            counts.update(indices)
            selection = torch.tensor(indices, device=policy.device)
            loss, pred, target, norm = policy.optimize(
                *(x.index_select(0, selection) for x in batches["train"][:6])
            )
            sync = step % cfg["dqn"]["sync"] == 0
            if sync:
                policy.target.load_state_dict(policy.online.state_dict())
            ids = [train[i]["transition_id"] for i in indices]
            history.append(
                dict(
                    update=step,
                    loss=loss.item(),
                    td_mae=(target - pred).abs().mean().item(),
                    td_mean=(target - pred).mean().item(),
                    td_max=(target - pred).abs().max().item(),
                    chosen_q_mean=pred.mean().item(),
                    chosen_q_max=pred.max().item(),
                    gradient_norm=norm.item(),
                    target_sync=sync,
                    sampled_ids=" ".join(ids),
                    checkpoint="",
                )
            )
        save = step % opts["checkpoint_interval"] == 0 or step == total
        if save:
            path = cpdir / f"update_{step:04d}.pt"
            policy.save(
                path,
                dict(
                    kind="offline_pretraining",
                    gradient_updates=step,
                    new_environment_steps=0,
                    data_manifest_sha256=file_hash(folder / "dataset_manifest.json"),
                    sampling_rng=sampler.getstate(),
                ),
            )
            checkpoints.append(dict(update=step, path=str(path.relative_to(out)), sha256=file_hash(path)))
            if step:
                history[-1]["checkpoint"] = str(path.relative_to(out))
        if step % opts["diagnostic_interval"] == 0 or step == total:
            for group, rs in subsets.items():
                stats, choices = diagnostic(policy, batches[group], rs, old.online, group, step)
                diagnostics.append(stats)
                if step == total:
                    final_choices.extend(choices)
    elapsed = time.monotonic() - start
    require(
        all(
            np.isfinite([r[k] for r in history]).all()
            for k in ("loss", "gradient_norm", "chosen_q_mean", "td_mae")
        ),
        "Nonfinite optimization",
    )
    for cp in checkpoints:
        check = torch.load(out / cp["path"], weights_only=True, map_location="cpu")
        require(
            check["progress"]["gradient_updates"] == cp["update"] and check["steps"] == 0, "Invalid counters"
        )
        if cp["update"]:
            require(
                all(int(v["step"]) == cp["update"] for v in check["optimizer"]["state"].values()),
                "Adam counter mismatch",
            )
    initial = torch.load(out / checkpoints[0]["path"], weights_only=True, map_location="cpu")
    delta = max(
        (v.detach().cpu() - initial["online"][k]).abs().max().item()
        for k, v in policy.online.state_dict().items()
    )
    require(delta > 0, "Online network did not change")
    restored = Policy(cfg, identity)
    restored.load(out / checkpoints[-1]["path"], weights_only=True)
    require(
        all(torch.equal(v, restored.online.state_dict()[k]) for k, v in policy.online.state_dict().items()),
        "Weight transfer failed",
    )
    write_csv(metrics / "training_metrics.csv", history)
    write_csv(metrics / "diagnostics.csv", diagnostics)
    sampled = {train[i]["transition_id"]: n for i, n in counts.items()}
    write_csv(
        metrics / "sampling_counts.csv",
        [
            dict(
                transition_id=r["transition_id"],
                subset=r["subset"],
                sampling_count=sampled.get(r["transition_id"], 0),
            )
            for r in data
        ],
    )
    jsonl(logs / "greedy_choices.jsonl", final_choices)
    distribution = []
    for group in subsets:
        rs = [x for x in final_choices if x["subset"] == group]
        for a, name in enumerate(cfg["actions"]):
            distribution.append(
                dict(
                    subset=group,
                    action=name,
                    allowed=sum(x["legal_mask"][a] for x in rs),
                    historical=sum(x["historical"] == a for x in rs),
                    v1=sum(x["v1"] == a for x in rs),
                    v2=sum(x["v2"] == a for x in rs),
                )
            )
    write_csv(metrics / "action_distribution.csv", distribution)
    require(fingerprints(source) == read(out / "source-before.json"), "Original run modified")
    manifest = dict(
        code_commit=commit,
        branch=subprocess.check_output(["git", "branch", "--show-current"], text=True).strip(),
        seed=cfg["seed"],
        source_sha256=dm["source_checkpoint_sha256"],
        dataset_manifest_sha256=file_hash(folder / "dataset_manifest.json"),
        config_snapshot_sha256=file_hash(out / "config_snapshot.json"),
        dataset_version=dm["dataset_version"],
        state_version=cfg["state_version"],
        device=str(policy.device),
        gradient_updates=total,
        new_environment_steps=0,
        new_episodes=0,
        training_steps=len(train),
        diagnostic_steps=len(diag),
        training_tasks=len({x["task_id"] for x in train}),
        diagnostic_tasks=len({x["task_id"] for x in diag}),
        training_seconds=elapsed,
        external_api_requests=0,
        blocked_network_attempts=guard["blocked"],
        source_files_verified=len(read(out / "source-before.json")),
        max_abs_parameter_change=delta,
        checkpoints=checkpoints,
    )
    dump(out / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=CONFIG)
    with no_network() as guard:
        result = run(load_config(p.parse_args().config), guard)
        print(
            f"{result['gradient_updates']} offline updates on {result['device']} in {result['training_seconds']:.2f}s"
        )
