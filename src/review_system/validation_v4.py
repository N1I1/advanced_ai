"""Paired real validation with a frozen V3 policy and a single global HTTP gate."""

import argparse
import fcntl
import hashlib
import json
import math
import random
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import torch

from src.data_processing.common import digest, file_hash, read, records

from .agents import templates
from .collection import episode, historical_tasks, stable
from .data import limits, task_data
from .dqn import network, resolve_device
from .environment import entries, usage
from .fixed_validation import external_checks, fixed_episode
from .provider import QuotaExceeded, RequestGate, dump, load_config, output_limit
from .state import names

CONFIG = Path("configs/validation-v4.json")
GROUPS = ("all_weak", "all_strong", "dqn")


def selection(cfg):
    opt = cfg["validation"]
    path = Path(cfg["dataset"])
    used = historical_tasks(Path(cfg["runs"]))
    annotations = {a["task_id"]: a["retrieval_difficulty"] for a in records(path / "annotations/val.jsonl")}
    rows = [
        dict(
            task_id=t["task_id"],
            topic=t["topic_id"],
            instruction=t["instruction_type"],
            difficulty=annotations[t["task_id"]],
        )
        for t in records(path / "tasks/val_tasks.jsonl")
        if t["task_id"] not in used
    ]
    rng = random.Random(opt["seed"])
    rng.shuffle(rows)
    levels = [k for k, v in opt["difficulty_counts"].items() for _ in range(v)]
    rng.shuffle(levels)
    chosen = []
    for level in levels:
        r = min(
            (x for x in rows if x["difficulty"] == level),
            key=lambda x: tuple(sum(x[k] == y[k] for y in chosen) for k in ("topic", "instruction")),
        )
        chosen.append(r)
        rows.remove(r)
    return dict(
        seed=opt["seed"],
        split="val",
        tasks=chosen,
        excluded_used=sorted(used & annotations.keys()),
        method="seeded shuffled difficulty strata; prefer least represented topic and instruction type",
    )


def prepare(cfg):
    root = Path(cfg["runs"])
    source = Path(cfg["validation"]["source"])
    snap = read(source / "config_snapshot.json")
    ck = source / cfg["validation"]["checkpoint"]
    sha = file_hash(ck)
    if sha != read(source / "metrics/integrity.json")["checkpoints"][ck.name]["sha256"]:
        raise ValueError("V3 checkpoint hash mismatch")
    for k, v in snap["config"].items():
        if k == "runs":
            continue
        if k == "api":
            v = dict(v, concurrency=3)
        if cfg[k] != v:
            raise ValueError("V3 protocol drift: " + k)
    prompts = {
        r: hashlib.sha256(templates(r, cfg["prompt_overrides"]).encode()).hexdigest()
        for r in (*cfg["tools"], "judge")
    }
    if prompts != snap["prompts"]:
        raise ValueError("V3 prompt drift")
    sel = root / "task_selection.json"
    if not sel.exists():
        dump(sel, selection(cfg))
    chosen = read(sel)["tasks"]
    if (
        Counter(r["difficulty"] for r in chosen) != cfg["validation"]["difficulty_counts"]
        or len({r["task_id"] for r in chosen}) != 10
    ):
        raise ValueError("Invalid pairing")
    memory = read(source / "memory.json")["memory"]
    stable(root / "initial_memory.json", memory)
    stable(
        root / "config_snapshot.json",
        dict(
            config=cfg,
            prompts=prompts,
            checkpoint=str(ck),
            checkpoint_sha256=sha,
            memory=digest(memory),
            selection=file_hash(sel),
            dataset_sha256=file_hash(Path(cfg["dataset"]) / "dataset_manifest.json"),
            external_structure="at least two 25-word paragraphs or two Markdown headings; V3 body-only rule also applies",
        ),
    )
    weights = torch.load(ck, weights_only=True, map_location="cpu")
    if (
        weights["actions"] != cfg["actions"]
        or weights["features"] != names(cfg)
        or weights["progress"]["gradient_updates"] != 500
    ):
        raise ValueError("Checkpoint registry mismatch")
    with torch.device("meta"):
        net = network(len(weights["features"]), cfg["dqn"]["hidden"], len(weights["actions"]))
    net.load_state_dict(weights["online"], assign=True)
    device = resolve_device(cfg["dqn"]["device"])
    return chosen, memory, SimpleNamespace(online=net.to(device).eval().requires_grad_(False), device=device)


def one(cfg, tid, group, memory, policy, gate):
    root = Path(cfg["runs"])
    path = root / group / tid
    if (path / "result.json").exists():
        return read(path / "result.json")
    if (root / "tongji-quota.json").exists():
        raise QuotaExceeded("Account quota stop")
    if not (path / "start.json").exists():
        dump(
            path / "start.json",
            dict(
                start=time.time(),
                task_id=tid,
                group=group,
                split="val",
                seed=cfg["validation"]["seed"],
                config_reference="../../config_snapshot.json",
                initial_memory=digest(memory),
            ),
        )
    if group != "dqn":
        return fixed_episode(cfg, path, tid, group.split("_")[1], gate)
    steps = episode(cfg, path, "val", tid, memory, gate, policy, 0.0, cfg["validation"]["seed"])
    result = entries(path / "episodes.jsonl")[0]
    public, papers = task_data(Path(cfg["dataset"]), "val", tid)
    draft = read(path / (tid + "-artifacts.json")).get("review", {}).get("payload")
    last = steps[-1]
    result.update(
        judge_usage=result["judge"],
        judge=last.get("judgment"),
        internal_status=result["termination_reason"],
        checks=external_checks(draft, papers, limits(public, cfg["word_tolerance"])),
    )
    if not result["judge"]:
        result["final_quality"] = None
    dump(path / "result.json", result)
    return result


def audit(cfg, tid):
    root = Path(cfg["runs"])
    public, papers = task_data(Path(cfg["dataset"]), "val", tid)
    rules = limits(public, cfg["word_tolerance"])
    snapshot = read(root / "config_snapshot.json")
    for group in GROUPS:
        p = root / group / tid
        result = read(p / "result.json")
        if result["task_id"] != tid:
            raise ValueError("Task pairing mismatch")
        calls = entries(p / "api_calls.jsonl")
        successes = set()
        for call in calls:
            role, tier, req = call["role"], call["tier"], call["request"]
            if (
                call["episode_id"] != tid
                or call["prompt_version"] != snapshot["prompts"][role]
                or any(req.get(k) != v for k, v in cfg["models"][tier].items())
                or req["max_tokens"] != output_limit(cfg["api"], tier, role)
                or (role == "judge" and tier != cfg["judge"])
                or (group != "dqn" and role != "judge" and tier != group.split("_")[1])
            ):
                raise ValueError("Receipt differs from frozen protocol")
            if call["status"] == 200:
                if call["request_id"] in successes:
                    raise ValueError("Duplicate successful receipt")
                successes.add(call["request_id"])
            if role == "judge":
                ctx = json.loads(req["messages"][1]["content"])["task"]
                if {r["paper_id"] for r in ctx["papers"]} != papers.keys() or ctx["instruction"] != public[
                    "instruction"
                ]:
                    raise ValueError("Judge evidence or assignment mismatch")
        for kind, label in (("agent", "workflow"), ("evaluation", "judge_usage")):
            if usage([r for r in calls if r["stage"] == kind]) != result[label]:
                raise ValueError("Usage disagrees with receipts")
        if result["judge"] and not math.isclose(
            sum(result["judge"][k] * v for k, v in cfg["weights"].items()), result["final_quality"]
        ):
            raise ValueError("Judge aggregation mismatch")
        artifacts = read(p / (tid + "-artifacts.json" if group == "dqn" else "artifacts.json"))
        if external_checks(artifacts.get("review", {}).get("payload"), papers, rules) != result["checks"]:
            raise ValueError("External review checks differ")
        if group == "dqn":
            if read(p / "initial_memory.json") != read(root / "initial_memory.json"):
                raise ValueError("Evaluation history initialization changed")
            previous = None
            for s in entries(p / "steps.jsonl"):
                if len(s["state"]) != 80 or (
                    previous
                    and (
                        previous["next_state"] != s["state"]
                        or previous["next_action_mask"] != s["action_mask"]
                    )
                ):
                    raise ValueError("Discontinuous DQN trajectory")
                previous = s
                d = s["decision"]
                if (
                    d["epsilon"] != 0
                    or s["action"] != max(d["valid_actions"], key=d["q_values"].__getitem__)
                    or not s["action_mask"][s["action"]]
                ):
                    raise ValueError("Non-greedy validation action")
        else:
            stages = read(p / "stages.json")
            selection = (
                read(p / "artifacts.json").get("selection", {}).get("payload", {}).get("selected_papers", [])
            )
            if (
                [r["role"] for r in stages] != ["retrieval", "summary", "verification", "writing"]
                or len(stages[-1]["results"]) != 1
                or [i for r in stages[1]["results"] for i in r["ids"]]
                != list(dict.fromkeys(i for i in selection if i in papers))
            ):
                raise ValueError("Fixed-stage protocol mismatch")
            writing = read(p / "stage-4-batch-0.json")["context"]
            if set(writing["summaries"]) != set(writing["all_summary_records"]):
                raise ValueError("Writing lost a summary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "pilot", "remaining"])
    args = parser.parse_args()
    cfg = load_config(CONFIG)
    root = Path(cfg["runs"])
    root.mkdir(parents=True, exist_ok=True)
    with (root / "validation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tasks, memory, policy = prepare(cfg)
        if args.mode == "prepare":
            return
        if args.mode == "remaining" and not read(root / "pilot-audit.json")["approved"]:
            raise ValueError("Pilot review required")
        chosen = tasks[:1] if args.mode == "pilot" else tasks[1:]
        gate = RequestGate(cfg["api"]["concurrency"])
        try:
            with ThreadPoolExecutor(max_workers=cfg["validation"]["parallel"]) as pool:
                futures = [
                    pool.submit(one, cfg, t["task_id"], g, memory, policy, gate)
                    for t in chosen
                    for g in GROUPS
                ]
                for f in futures:
                    f.result()
        except QuotaExceeded:
            dump(
                root / "recovery" / "quota.json",
                dict(
                    time=time.time(),
                    reason=read(root / "tongji-quota.json"),
                    completed={g: [p.parent.name for p in (root / g).glob("*/result.json")] for g in GROUPS},
                ),
            )
            raise SystemExit("Paused for exhausted quota")
        for t in chosen:
            audit(cfg, t["task_id"])
        if args.mode == "pilot":
            dump(
                root / "pilot-audit.json",
                dict(approved=True, task_id=chosen[0]["task_id"], protocol_audited=True),
            )


if __name__ == "__main__":
    main()
