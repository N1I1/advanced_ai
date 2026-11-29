"""Frozen-policy real collection. Workers own their episode, the coordinator owns batch state."""

import argparse
import copy
import fcntl
import hashlib
import math
import pickle
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import torch

from src.data_processing.common import file_hash, read, records

from .agents import templates
from .dqn import Policy
from .environment import RealEnvironment, entries
from .provider import Journal, QuotaExceeded, RequestGate, dump, load_config
from .state import names, update_memory

CONFIG = Path("configs/real-collection-v3.json")
RESET_LOCK = Lock()


def historical_tasks(root):
    """Count completed and active real tasks; ignore copied recovery snapshots."""
    touched = set()
    for p in Path("runs").glob("*/**/episodes.jsonl"):
        if root not in p.parents and "recovery" not in p.parts:
            touched.update(r["task_id"] for r in records(p))
    for p in Path("runs").glob("*/**/active.pkl"):
        if root not in p.parents and "recovery" not in p.parts and (p.parent / "api_calls.jsonl").exists():
            with p.open("rb") as stream:
                board, *_ = pickle.load(stream)
            touched.add(board.task["task_id"])
    return touched


def select(cfg, root):
    data = Path(cfg["dataset"])
    touched = historical_tasks(root)
    annotations = {a["task_id"]: a["retrieval_difficulty"] for a in records(data / "annotations/train.jsonl")}
    counts = cfg["collection"]["difficulty_counts"]
    tasks = [
        dict(
            task_id=t["task_id"],
            topic=t["topic_id"],
            subtopic=t["subtopic_id"],
            instruction=t["instruction_type"],
            difficulty=annotations[t["task_id"]],
            input_estimate=t["candidate_input_token_estimate"],
        )
        for t in records(data / "tasks/train_tasks.jsonl")
        if t["task_id"] not in touched
    ]
    rng = random.Random(cfg["collection"]["seed"])
    rng.shuffle(tasks)
    levels = [k for k, v in counts.items() for _ in range(v)]
    rng.shuffle(levels)
    selected = []
    for difficulty in levels:

        def score(t):
            return tuple(
                sum(t[k] == r[k] for r in selected) for k in ("topic", "instruction", "subtopic")
            ) + (sum(t["input_estimate"] // 1000 == r["input_estimate"] // 1000 for r in selected),)

        t = min((t for t in tasks if t["difficulty"] == difficulty), key=score)
        selected.append(t)
        tasks.remove(t)
    return dict(
        seed=cfg["collection"]["seed"],
        split="train",
        historical_ids=sorted(touched),
        overlap=sorted(touched & {t["task_id"] for t in selected}),
        tasks=selected,
    )


def observe(memory, s, cfg):
    if "service_error" not in s:
        update_memory(
            memory,
            s["agent"],
            s["valid"],
            s["usage"]["total_tokens"],
            not s["valid"] or any(s["verification_feedback"].values()),
            cfg["ema"],
        )


def initial_memory(cfg):
    source = Path(cfg["offline_training"]["source"])
    memory = {}
    for row in records(Path(cfg["offline_training"]["output"]) / "dataset/transitions.jsonl"):
        if row["subset"] != "train":
            continue
        eid = row["episode_id"]
        if row["step_id"] == 1:
            steps = entries(source / "trajectories" / eid / "steps.jsonl")
        observe(memory, steps[row["step_id"] - 1], cfg)
    return memory


def frozen_policy(cfg, checkpoint=None):
    old = read(Path(cfg["offline_training"]["output"]) / "config_snapshot.json")
    for key in (
        "state_version",
        "reward",
        "state_normalization",
        "actions",
        "weights",
        "models",
        "max_steps",
        "max_rework",
    ):
        if cfg[key] != old["config"][key]:
            raise ValueError(f"Incompatible V2 {key}")
    policy = Policy(old["config"], old)
    policy.load(Path(checkpoint or cfg["collection"]["checkpoint"]), weights_only=True)
    policy.online.eval().requires_grad_(False)
    return policy


@torch.inference_mode()
def choose(policy, state, mask, epsilon, seed, task, step):
    legal = [i for i, v in enumerate(mask) if v]
    q = policy.online(torch.tensor(state, dtype=torch.float32, device=policy.device)).tolist()
    if not legal or not all(map(math.isfinite, q)):
        raise ValueError("Invalid decision input")
    greedy = max(legal, key=q.__getitem__)
    rng = random.Random(f"{seed}:{task}:{step}")
    explore = rng.random() < epsilon
    action = rng.choice(legal) if explore else greedy
    probs = [
        epsilon / len(legal) * int(i in legal) + (1 - epsilon) * int(i == greedy) for i in range(len(mask))
    ]
    return action, dict(
        q_values=q,
        epsilon=epsilon,
        selection="exploration" if explore else "exploitation",
        greedy_action=greedy,
        valid_actions=legal,
        behavior_action_probability=probs[action],
        action_probabilities=probs,
        seed=seed,
    )


def episode(cfg, path, split, task, memory, gate, policy, epsilon, seed):
    if (Path(cfg["runs"]) / "tongji-quota.json").exists():
        raise QuotaExceeded("Account quota stop is active")
    env = RealEnvironment(cfg, path, split, path.name, copy.deepcopy(memory), gate)
    if env.active.exists():
        with env.active.open("rb") as f:
            env.restore(pickle.load(f))
        if env.board.task["task_id"] != task or env.board.cfg != cfg:
            raise ValueError("Pending episode identity changed")
    else:
        dump(path / "initial_memory.json", memory)
        with RESET_LOCK:
            env.reset(task)
        env.checkpoint()
    while env.pending or not env.board.reason:
        if env.pending:
            a, d = env.pending["action"], env.pending["decision"]
        else:
            a, d = choose(
                policy, env.get_state(), env.get_action_mask(), epsilon, seed, task, env.board.step + 1
            )
        e = env.step(a, d)
        if ("service_error" in e or e["reward"] is None) and not (split == "val" and "validation" in cfg):
            raise RuntimeError(f"Unscored or service error at {path}/{e['step_id']}")
    return entries(path / "steps.jsonl")


def stable(path, value):
    if path.exists():
        if read(path) != value:
            raise ValueError(f"Snapshot mismatch: {path}")
    else:
        dump(path, value)


def bundle(cfg, root):
    selection = root / "task_selection.json"
    if not selection.exists():
        dump(selection, select(cfg, root))
    tasks = read(selection)["tasks"]
    if len(set(t["task_id"] for t in tasks)) != sum(cfg["collection"]["difficulty_counts"].values()):
        raise ValueError("Invalid task selection")
    snapshot = dict(
        config=cfg,
        features=names(cfg),
        checkpoint_hash=file_hash(Path(cfg["collection"]["checkpoint"])),
        prompts={
            r: hashlib.sha256(templates(r, cfg["prompt_overrides"]).encode()).hexdigest()
            for r in [*cfg["tools"], "judge"]
        },
        selection_hash=file_hash(selection),
    )
    stable(root / "config_snapshot.json", snapshot)
    return tasks


def active_gate(cfg):
    """Honor a measured provider account cap independently of the frozen MDP configuration."""
    limit = cfg["api"]["concurrency"]
    path = Path(cfg["runs"]) / "transport_limits.json"
    if path.exists():
        effective = read(path)["max_concurrent_http_requests"]
        if type(effective) is not int or not 1 <= effective <= limit:
            raise ValueError("Invalid operational HTTP concurrency cap")
        limit = effective
    return RequestGate(limit)


def collect(cfg, mode):
    root = Path(cfg["runs"])
    tasks = bundle(cfg, root)
    pilot = cfg["collection"]["pilot_size"]
    batch_size = cfg["collection"]["episodes_parallel"]
    batches = [tasks[:pilot]]
    if mode == "remaining":
        if not read(root / "pilot-audit.json")["approved"]:
            raise ValueError("Pilot audit is required")
        batches += [tasks[i : i + batch_size] for i in range(pilot, len(tasks), batch_size)]
    Journal(root / "logs").log(
        "launches",
        mode=mode,
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        snapshot_sha256=file_hash(root / "config_snapshot.json"),
        checkpoint_sha256=file_hash(Path(cfg["collection"]["checkpoint"])),
        transport_override=read(root / "transport_limits.json")
        if (root / "transport_limits.json").exists()
        else None,
    )
    path = root / "collection"
    initial = root / "initial_memory.json"
    if not initial.exists():
        dump(initial, initial_memory(cfg))
    memory = read(initial)
    gate = active_gate(cfg)
    policy = frozen_policy(cfg)
    trace = []
    for n, batch in enumerate(batches):
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            futures = {
                t["task_id"]: pool.submit(
                    episode,
                    cfg,
                    path / ("v3-" + t["task_id"]),
                    "train",
                    t["task_id"],
                    memory,
                    gate,
                    policy,
                    cfg["collection"]["epsilon"],
                    cfg["collection"]["seed"],
                )
                for t in batch
            }
            results = {tid: future.result() for tid, future in futures.items()}
        for tid, steps in sorted(results.items()):
            for s in steps:
                observe(memory, s, cfg)
                trace.append([tid, s["step_id"]])
        dump(root / "memory.json", dict(memory=memory, order=trace, batch=n))
        print(f"Committed batch {n + 1}, {len(results)} tasks, {len(trace)} total steps", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "pilot", "remaining"])
    args = parser.parse_args()
    cfg = load_config(CONFIG)
    root = Path(cfg["runs"])
    root.mkdir(parents=True, exist_ok=True)
    with (root / "collection.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.mode == "prepare":
            bundle(cfg, root)
        else:
            try:
                collect(cfg, args.mode)
            except QuotaExceeded as e:
                dump(
                    root / "pause.json",
                    dict(
                        reason="quota_exhausted",
                        message=str(e),
                        pending=[
                            str(p)
                            for p in (root / "collection").glob("*/active.pkl")
                            if not (p.parent / "episodes.jsonl").exists()
                        ],
                    ),
                )
                raise SystemExit("Paused for quota")


if __name__ == "__main__":
    main()
