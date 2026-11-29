"""Merge auditable train-only experience and adapt frozen V2 weights on the local device."""

import argparse
import copy
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from src.data_processing.common import digest, file_hash, jsonl, read, records

from .collection import CONFIG, frozen_policy
from .dqn import Policy
from .environment import entries
from .evaluation import reward
from .offline_guard import no_network
from .offline_training import tensors, write_csv
from .provider import dump, load_config
from .state import names


def new_policy(cfg):
    cfg = copy.deepcopy(cfg)
    cfg["dqn"]["learning_rate"] = cfg["fine_tuning"]["learning_rate"]
    snapshot = read(Path(cfg["runs"]) / "config_snapshot.json")
    identity = read(Path(cfg["offline_training"]["output"]) / "config_snapshot.json")
    identity["prompts"] = snapshot["prompts"]
    return Policy(cfg, identity)


def validate_step(s, prev, cfg):
    if (
        s["state_feature_names"] != names(cfg)
        or not s["action_mask"][s["action"]]
        or not (s["done"] == bool(s["termination_reason"]) == (not any(s["next_action_mask"])))
        or not all(len(s[k]) == len(cfg["actions"]) for k in ("action_mask", "next_action_mask"))
        or not all(len(s[k]) == len(names(cfg)) and np.isfinite(s[k]).all() for k in ("state", "next_state"))
    ):
        raise ValueError("Incompatible transition")
    if prev and (
        prev["done"]
        or prev["step_id"] + 1 != s["step_id"]
        or prev["next_state"] != s["state"]
        or prev["next_action_mask"] != s["action_mask"]
    ):
        raise ValueError("Discontinuous real episode")
    args = (
        s["before"],
        s["after"],
        s["usage"]["total_tokens"],
        s["evaluation"]["mismatch"],
        s["done"],
        s.get("quality"),
        s["termination_reason"] == "completed",
    )
    if reward(cfg, *args) != s["reward_components"] or s["reward"] != s["reward_components"]["total_reward"]:
        raise ValueError("Cannot reproduce reward")


def merge(cfg):
    root = Path(cfg["runs"])
    old = Path(cfg["offline_training"]["output"]) / "dataset"
    old_manifest = read(old / "dataset_manifest.json")
    if file_hash(old / "transitions.jsonl") != old_manifest["artifact_sha256"]["transitions.jsonl"]:
        raise ValueError("Historical archive has changed")
    historical = list(records(old / "transitions.jsonl"))
    train = [r for r in historical if r["subset"] == "train"]
    diag = [r for r in historical if r["subset"] == "diagnostic"]
    if (len(train), len(diag)) != (784, 165) or {r["task_id"] for r in train} & {r["task_id"] for r in diag}:
        raise ValueError("Historical train/diagnostic partition changed")
    allowed = {t["task_id"] for t in records(Path(cfg["dataset"]) / "tasks/train_tasks.jsonl")}
    planned = {t["task_id"] for t in read(root / "task_selection.json")["tasks"]}
    if not planned <= allowed or planned & {r["task_id"] for r in historical}:
        raise ValueError("Task leakage")
    snapshot = read(root / "config_snapshot.json")
    receipts = {}

    def profile(call):
        return {
            k: call["request"][k]
            for k in (
                "model",
                "thinking",
                "reasoning_effort",
                "temperature",
                "chat_template_kwargs",
                "max_tokens",
            )
            if k in call["request"]
        }

    for eid in {r["episode_id"] for r in historical}:
        source = Path(cfg["offline_training"]["source"]) / "trajectories" / eid / "api_calls.jsonl"
        for call in records(source):
            if call["stage"] == "agent":
                receipts[(eid, call["step_id"])] = (call["prompt_version"], profile(call))
    for r in historical:
        prompt, model = receipts[r["episode_id"], r["step_id"]]
        r.update(
            environment_version=r["runtime_version"],
            prompt_version=prompt,
            model_config_version=digest(model),
            model_config=model,
        )
    new = []
    excluded = []
    for tid in sorted(planned):
        ep = root / "collection" / ("v3-" + tid)
        steps = entries(ep / "steps.jsonl")
        profiles = {
            c["step_id"]: profile(c) for c in entries(ep / "api_calls.jsonl") if c["stage"] == "agent"
        }
        prev = None
        missing_cost_step = None
        for s in steps:
            validate_step(s, prev, cfg)
            if (
                s["step_id"] != (1 if prev is None else prev["step_id"] + 1)
                or s["task_id"] != tid
                or s["episode_id"] != ep.name
            ):
                raise ValueError("Invalid step identity")
            prev = s
            if missing_cost_step is not None:
                excluded.append(
                    [ep.name, s["step_id"], f"cumulative usage unknown after step {missing_cost_step}"]
                )
                continue
            if s["usage"]["total_tokens"] is None:
                missing_cost_step = s["step_id"]
            if s["reward"] is None or s.get("service_error") or s["usage"]["total_tokens"] is None:
                excluded.append([ep.name, s["step_id"], "missing reward, usage or provider failure"])
                continue
            if (
                s["runtime_version"] != cfg["version"]
                or s["prompt_version"] != snapshot["prompts"][s["role"]]
            ):
                raise ValueError("Runtime identity mismatch")
            row = {
                k: s[k]
                for k in (
                    "episode_id",
                    "step_id",
                    "task_id",
                    "action",
                    "state",
                    "action_mask",
                    "next_state",
                    "next_action_mask",
                    "done",
                    "termination_reason",
                    "runtime_version",
                    "prompt_version",
                    "truncation_count",
                    "judge_truncated",
                    "retry_count",
                    "failed_due_to_truncation",
                )
            }
            row.update(
                transition_id=f"{ep.name}:{s['step_id']}",
                subset="train",
                environment_version=s["runtime_version"],
                model_config_version=digest(profiles[s["step_id"]]),
                model_config=profiles[s["step_id"]],
                state_version=cfg["state_version"],
                data_source="real-collection-v3",
                actual_tokens=s["usage"]["total_tokens"],
                new_reward=s["reward"],
                new_reward_components=s["reward_components"],
                progress_before=s["before"],
                progress_after=s["after"],
                final_quality=s.get("quality"),
                behavior_action_probability=s["decision"]["behavior_action_probability"],
                trajectory_reference=f"collection/{ep.name}/steps.jsonl:{s['step_id']}",
            )
            new.append(row)
    combined = train + new
    if (
        len(set(r["transition_id"] for r in combined)) != len(combined)
        or not {r["task_id"] for r in combined} <= allowed
    ):
        raise ValueError("Duplicate or non-training transition")
    folder = root / "dataset"
    jsonl(folder / "new_transitions.jsonl", new)
    jsonl(folder / "combined_transitions.jsonl", combined)
    dump(
        folder / "dataset_manifest.json",
        dict(
            historical=len(train),
            diagnostic_excluded=len(diag),
            new=len(new),
            excluded=excluded,
            source_hash=file_hash(old / "transitions.jsonl"),
            sha256=file_hash(folder / "combined_transitions.jsonl"),
        ),
    )
    return train, new, diag


def train_local(cfg):
    root = Path(cfg["runs"])
    planned = read(root / "task_selection.json")["tasks"]
    if any(not entries(root / "collection" / ("v3-" + t["task_id"]) / "episodes.jsonl") for t in planned):
        raise ValueError("Collection is incomplete")
    historical, new, diag = merge(cfg)
    if not new or {r["task_id"] for r in new} != {t["task_id"] for t in planned}:
        raise ValueError("Incomplete V3 experience")
    combined = historical + new
    for r in new:
        r["original_state"] = r["state"]
    opt = cfg["fine_tuning"]
    policy = new_policy(cfg)
    frozen = frozen_policy(cfg)
    for module in (policy.online, policy.target):
        module.load_state_dict(frozen.online.state_dict())
    x = tensors(combined, policy)
    d = tensors(diag, policy)
    sampler = random.Random(cfg["seed"])
    directory = root / "checkpoints"
    directory.mkdir(exist_ok=False)
    metrics = root / "metrics"
    metrics.mkdir(exist_ok=True)
    ref = policy.td_values(*d[:6])[1].detach()
    training = []
    checks = []
    action_counts = Counter()
    source_counts = Counter()
    start = time.monotonic()
    for step in range(opt["updates"] + 1):
        if step:
            idx = sampler.sample(range(len(combined)), policy.cfg["batch"])
            sel = torch.tensor(idx, device=policy.device)
            loss, pred, tar, norm = policy.optimize(*(z[sel] for z in x[:6]))
            src = [combined[i]["data_source"] for i in idx]
            action_counts.update(combined[i]["action"] for i in idx)
            source_counts.update(src)
            errors = (tar - pred).abs().tolist()
            sync = step % policy.cfg["sync"] == 0
            if sync:
                policy.target.load_state_dict(policy.online.state_dict())
            if not np.isfinite([loss.item(), norm.item(), *errors]).all():
                raise ValueError("Nonfinite training diagnostic")
            training.append(
                dict(
                    update=step,
                    loss=loss.item(),
                    gradient_norm=norm.item(),
                    td_mae=np.mean(errors),
                    historical_td_mae=np.mean([e for s, e in zip(src, errors) if s != "real-collection-v3"]),
                    v3_td_mae=np.mean([e for s, e in zip(src, errors) if s == "real-collection-v3"])
                    if "real-collection-v3" in src
                    else None,
                    target_sync=sync,
                )
            )
        if step in opt["checkpoints"] or step % 25 == 0:
            with torch.inference_mode():
                pred, target = policy.td_values(*d[:6])
                q = policy.online(d[0])
                legal = q[d[6]]
                greedy = q.masked_fill(~d[6], -torch.inf).argmax(1)
                errors = (pred - target).abs().tolist()
                if (
                    not torch.isfinite(legal).all()
                    or legal.abs().max() > 100
                    or not torch.isfinite(target).all()
                ):
                    raise ValueError("Value divergence; retain previous checkpoint")
                if not d[6].gather(1, greedy[:, None]).all():
                    raise ValueError("Illegal greedy action")
                bounds = torch.tensor(
                    [
                        cfg["reward"]["final_quality"]
                        + cfg["reward"]["alpha"] * (1 - r["progress_before"])
                        - cfg["reward"]["step"]
                        for r in diag
                    ],
                    device=policy.device,
                )
                counts = Counter(greedy.tolist())
                checks.append(
                    dict(
                        update=step,
                        td_mae=np.mean(errors),
                        td_p90=np.percentile(errors, 90),
                        fixed_target_mae=(pred - ref).abs().mean().item(),
                        q_mean=legal.mean().item(),
                        q_max=legal.max().item(),
                        over_bound=int(((q > bounds[:, None]) & d[6]).sum().item()),
                        legal_entries=len(legal),
                        strong_fraction=sum(v for k, v in counts.items() if k % 2) / len(diag),
                        invalid=0,
                        **{f"action_{i}": counts[i] for i in range(len(cfg["actions"]))},
                    )
                )
        if step in opt["checkpoints"]:
            policy.save(
                directory / f"update_{step:04d}.pt",
                dict(
                    gradient_updates=step,
                    new_environment_steps=0,
                    dataset=file_hash(root / "dataset/combined_transitions.jsonl"),
                    seed=cfg["seed"],
                ),
            )
            if training:
                write_csv(metrics / "fine-tuning.csv", training)
            write_csv(metrics / "diagnostics.csv", checks)
    dump(
        metrics / "fine-tuning.json",
        dict(
            updates=step,
            wall_seconds=time.monotonic() - start,
            device=str(policy.device),
            sample_counts=source_counts,
            action_counts=action_counts,
            new_optimizer=True,
            new_api_requests=0,
        ),
    )
    restored = new_policy(cfg)
    restored.load(directory / f"update_{step:04d}.pt", weights_only=True)
    if not all(
        torch.equal(v, restored.online.state_dict()[k]) for k, v in policy.online.state_dict().items()
    ):
        raise ValueError("Checkpoint read-back mismatch")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["merge", "train"])
    args = p.parse_args()
    cfg = load_config(CONFIG)
    with no_network():
        if args.mode == "merge":
            merge(cfg)
        else:
            train_local(cfg)


if __name__ == "__main__":
    main()
