"""Join committed V1 interactions to receipts and replay causal costs without executing agents."""

import argparse
import json
import math
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import torch

from src.data_processing.common import digest, file_hash, jsonl, read, records

from .environment import usage
from .evaluation import reward
from .offline_guard import no_network
from .provider import dump, load_config
from .state import names, resource_features, update_memory

CONFIG = Path("configs/offline-dqn-v2.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fingerprints(root):
    """Fingerprint every archived file, including the pending blackboard and recovery copies."""
    return {
        str(p.relative_to(root)): [p.stat().st_size, p.stat().st_mtime_ns, file_hash(p)]
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def paths(cfg):
    options = cfg["offline_training"]
    source, out = (Path(options[k]).resolve() for k in ("source", "output"))
    require(not (source == out or source in out.parents or out in source.parents), "Overlapping run roots")
    require(cfg["api"].get("offline") and options["enabled"], "Expected offline configuration")
    return source, out


def task_partition(ids, cfg):
    """Sample whole Train task IDs once; membership never depends on outcomes."""
    ordered = list(ids)
    require(len(set(ordered)) == len(ordered), "Repeated task in chronological split")
    n = round(len(ordered) * cfg["offline_training"]["diagnostic_fraction"])
    require(0 < n < len(ordered), "Empty partition")
    return set(ordered[-n:])


def resource_state(vector, indices, memory, spent, old, new):
    """Only rewrite features with raw sufficient statistics; verify the archival encoder first."""
    result = list(vector)
    previous = resource_features(old, memory, spent)
    for key, value in resource_features(new, memory, spent).items():
        i = indices[key]
        require(math.isclose(vector[i], previous[key], abs_tol=1e-12), f"Historical memory mismatch: {key}")
        result[i] = value
    return result


def receipt_flags(calls, valid, error, tools):
    """Distinguish final output-limit failure from earlier truncation followed by another failure."""
    agent = [r for r in calls if r["stage"] == "agent"]
    judge = [r for r in calls if r["stage"] == "evaluation"]
    clipped = [i for i, r in enumerate(agent) if r.get("finish") == "length"]
    last_clipped = bool(clipped and clipped[-1] == len(agent) - 1)
    exhausted = "exhausted its request limit" in (error or "")
    return dict(
        agent_truncated=bool(clipped),
        truncation_count=len(clipped),
        judge_truncated=any(r.get("finish") == "length" for r in judge),
        judge_truncation_count=sum(r.get("finish") == "length" for r in judge),
        retry_count=sum(
            not any(t["call_index"] == r["call_index"] and t["stage"] == "agent" for t in tools)
            for r in agent[:-1]
        ),
        agent_followup_requests=max(0, len(agent) - 1),
        judge_followup_requests=max(0, len(judge) - 1),
        recovered_after_truncation=bool(clipped and valid and not last_clipped),
        failed_due_to_truncation=bool(not valid and last_clipped and exhausted),
        tokens_in_requests_after_first_truncation=sum(
            (r.get("usage") or {}).get("total_tokens", 0) for r in agent[clipped[0] + 1 :]
        )
        if clipped
        else 0,
    )


def check_record(s, replay, order, step):
    if replay is not None:
        require(all(s[k] == v for k, v in replay.items()), "Checkpoint and event disagree")
    require(isinstance(s["action"], int) and 0 <= s["action"] < 8, "Unknown action ID")
    require(s["step_id"] == step and s["state_feature_names"] == order, "Unexpected step or feature order")
    for prefix in ("", "next_"):
        vector, mask = s[prefix + "state"], s[prefix + "action_mask"]
        require(len(vector) == len(order) and all(map(math.isfinite, vector)), "Invalid state")
        require(len(mask) == 8 and all(type(x) is bool for x in mask), "Invalid mask")
    require(s["action_mask"][s["action"]] and any(s["next_action_mask"]) != s["done"], "Illegal transition")


def build(cfg):
    source, out = paths(cfg)
    out.mkdir(parents=True, exist_ok=True)
    before = out / "source-before.json"
    hashes = fingerprints(source)
    if before.exists():
        require(hashes == read(before), "Historical run changed since initial fingerprint")
    else:
        dump(before, hashes)
    dest = out / "dataset"
    if dest.exists():
        raise FileExistsError(dest)
    snap = read(source / "config_snapshot.json")
    old = snap["config"]
    manifest = read(source / "manifest.json")
    tasks = read(source / "task_order.json")
    root = Path(cfg["dataset"])
    train = {r["task_id"]: r for r in records(root / "tasks/train_tasks.jsonl")}
    heldout = {
        r["task_id"] for split in ("val", "test") for r in records(root / f"tasks/{split}_tasks.jsonl")
    }
    require(
        snap["split"] == "train"
        and set(tasks) == train.keys()
        and len(tasks) == len(train)
        and not heldout.intersection(tasks),
        "Non-Train or duplicate task",
    )
    require(file_hash(root / "dataset_manifest.json") == snap["dataset_version"], "Dataset release changed")
    require(
        old["actions"] == cfg["actions"] and names(old) == names(cfg) and old["ema"] == cfg["ema"],
        "Changed action, feature ordering or memory",
    )
    require(
        cfg["state_normalization"]["input_reference"] == old["reward"]["token_reference"],
        "Archived input features need original scale",
    )
    require(cfg["reward"]["progress"] == old["reward"]["progress"], "Progress definition mismatch")
    cp = torch.load(source / "checkpoint.pt", weights_only=True, map_location="cpu")
    archive = cp["replay"]
    require(
        cp["steps"] <= old["dqn"]["capacity"]
        and cp["actions"] == cfg["actions"]
        and cp["features"] == names(cfg),
        "Incomplete replay or schema mismatch",
    )
    shards = sorted((source / "trajectories").glob("episode-*"))
    diagnostics = task_partition([tasks[int(p.name.split("-")[-1])] for p in shards], cfg)
    indices = {k: i for i, k in enumerate(names(cfg))}
    memory = {}
    data = []
    excluded = []
    episodes = []
    seen = set()
    extra = []
    pos = 0
    scored = 0
    revisions = {r["after_committed_steps"]: r["current"] for r in manifest["code_revisions"]}
    version = manifest["git_commit"]
    for shard in shards:
        eid = shard.name
        task = tasks[int(eid.split("-")[-1])]
        require(train[task]["token_budget"] is None, "Unexpected historical budget")
        steps = list(records(shard / "steps.jsonl"))
        calls = defaultdict(list)
        tools = defaultdict(list)
        for r in records(shard / "api_calls.jsonl"):
            require(r["episode_id"] == eid, "HTTP episode mismatch")
            calls[r["step_id"]].append(r)
        if (shard / "tool_calls.jsonl").exists():
            for r in records(shard / "tool_calls.jsonl"):
                tools[r["step_id"]].append(r)
        endings = list(records(shard / "episodes.jsonl")) if (shard / "episodes.jsonl").exists() else []
        require(
            len(endings) == sum(s["done"] for s in steps) and len(endings) <= 1, "Terminal count mismatch"
        )
        if endings:
            e = endings[0]
            require(
                steps[-1]["done"]
                and e["dataset_split"] == "train"
                and e["task_id"] == task
                and e["final_quality"] == steps[-1].get("quality"),
                "Terminal identity mismatch",
            )
            episodes.append(e)
        spent = 0
        complete_cost_history = True
        previous = None
        for i, s in enumerate(steps, 1):
            version = revisions.get(pos, version)
            original = None
            if s["reward"] is not None:
                original = archive[scored]
                scored += 1
            check_record(s, original, list(indices), i)
            require(
                s["episode_id"] == eid and cfg["actions"][s["action"]] == s["agent"],
                "Action identity mismatch",
            )
            tid = f"{eid}/{i}"
            require(tid not in seen, "Duplicate experience")
            seen.add(tid)
            pos += 1
            if previous:
                require(
                    previous["next_state"] == s["state"] and previous["next_action_mask"] == s["action_mask"],
                    "Broken historical sequence",
                )
            previous = s
            step_calls = calls.pop(i)
            denied = any(r["status"] == 429 for r in step_calls)
            actual = usage([r for r in step_calls if r["stage"] == "agent"])["total_tokens"]
            require(actual == s["usage"]["total_tokens"], "Receipt cost mismatch")
            pre = None
            if complete_cost_history and actual is not None:
                pre = resource_state(s["state"], indices, memory, spent, old, cfg)
                spent += actual
            else:
                # The observed EMA skips missing bills. Raw cumulative cost is unknowable
                # until the next episode resets it, so no dependent states are emitted.
                complete_cost_history = False
            if "service_error" not in s:
                issues = not s["valid"] or any(s["verification_feedback"].get(k) for k in s["subtask"])
                update_memory(memory, s["agent"], s["valid"], actual, issues, cfg["ema"])
            mismatch = s["evaluation"]["mismatch"]
            quality = s.get("quality")
            require(mismatch is None or type(mismatch) is bool, "Invalid mismatch flag")
            args = (
                s["before"],
                s["after"],
                actual,
                mismatch,
                s["done"],
                quality,
                s["termination_reason"] == "completed",
            )
            orig = reward(old, *args)
            new = reward(cfg, *args)
            require(
                orig == s["reward_components"] and orig["total_reward"] == s["reward"],
                "Historical reward mismatch",
            )
            if denied or not complete_cost_history or new["total_reward"] is None:
                if denied:
                    why = "quota denial"
                elif not complete_cost_history:
                    why = "missing current or earlier episode cost"
                else:
                    why = "unknown required terminal quality"
                excluded.append(dict(id=tid, runtime_version=version, reason=why))
                continue
            require(all(math.isfinite(v) for v in new.values()), "Nonfinite reward")
            post = resource_state(s["next_state"], indices, memory, spent, old, cfg)
            flags = receipt_flags(step_calls, s["valid"], s.get("error"), tools[i])
            data.append(
                dict(
                    transition_id=tid,
                    episode_id=eid,
                    task_id=task,
                    step_id=i,
                    runtime_version=version,
                    data_source=source.name,
                    trajectory_reference=f"trajectories/{eid}/steps.jsonl:{i}",
                    dataset_version=cfg["offline_training"]["dataset_version"],
                    original_state_version=old["state_version"],
                    state_version=cfg["state_version"],
                    subset="diagnostic" if task in diagnostics else "train",
                    original_state=s["state"],
                    original_next_state=s["next_state"],
                    state=pre,
                    next_state=post,
                    action=s["action"],
                    action_mask=s["action_mask"],
                    next_action_mask=s["next_action_mask"],
                    done=s["done"],
                    original_reward=s["reward"],
                    new_reward=new["total_reward"],
                    reward_difference=new["total_reward"] - s["reward"],
                    original_reward_components=orig,
                    new_reward_components=new,
                    progress_before=s["before"],
                    progress_after=s["after"],
                    actual_tokens=actual,
                    spent_before=spent - actual,
                    spent_after=spent,
                    mismatch=mismatch,
                    final_quality=quality,
                    failed=s["done"] and not args[-1],
                    termination_reason=s["termination_reason"],
                    **flags,
                    weight_a=1.0,
                    weight_b=cfg["offline_training"]["truncation_failure_weight_b"]
                    if flags["failed_due_to_truncation"]
                    else 1.0,
                )
            )
        extra.extend(
            dict(episode=eid, step=step, statuses=[a["status"] for a in rs]) for step, rs in calls.items()
        )
    require(
        pos == cp["steps"] and scored == len(archive) and memory == cp["progress"]["memory"],
        "History incomplete or memory drift",
    )
    for a, b in zip(data, data[1:]):
        if a["episode_id"] == b["episode_id"] and a["step_id"] + 1 == b["step_id"]:
            require(a["next_state"] == b["state"], "V2 state discontinuity")
    counts = dict(
        original=pos,
        retained=len(data),
        excluded=len(excluded),
        terminal=sum(r["done"] for r in data),
        success=sum(e["success"] for e in episodes),
        failed=sum(not e["success"] for e in episodes),
        versions=Counter(r["runtime_version"] for r in data),
        actions=Counter(cfg["actions"][r["action"]] for r in data),
        agent_truncated_steps=sum(r["agent_truncated"] for r in data),
        agent_truncated_requests=sum(r["truncation_count"] for r in data),
        judge_truncated_steps=sum(r["judge_truncated"] for r in data),
        judge_truncated_requests=sum(r["judge_truncation_count"] for r in data),
        recovered=sum(r["recovered_after_truncation"] for r in data),
        direct_truncation_failures=sum(r["failed_due_to_truncation"] for r in data),
        mismatch=Counter(str(r["mismatch"]) for r in data),
        subsets=Counter(r["subset"] for r in data),
        uncommitted_requests=extra,
        checks="replay identity, full sequence, masks, versions, raw receipts, original rewards, terminal counts, per-step causal memory and final memory verified",
    )
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp) / "dataset"
        stage.mkdir()
        jsonl(stage / "transitions.jsonl", data)
        jsonl(stage / "excluded_transitions.jsonl", excluded)
        torch.save(data, stage / "replay_buffer.pt")
        dump(stage / "data_quality_report.json", counts)
        dump(
            stage / "dataset_manifest.json",
            dict(
                source=str(source),
                source_checkpoint_sha256=hashes["checkpoint.pt"][2],
                source_tree_sha256=digest(hashes),
                dataset_version=cfg["offline_training"]["dataset_version"],
                feature_names=list(indices),
                actions=cfg["actions"],
                git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                config_hash=digest(cfg),
                revisions=manifest["code_revisions"],
                seed=cfg["seed"],
                diagnostic_task_ids=sorted(diagnostics),
                artifact_sha256={p.name: file_hash(p) for p in stage.iterdir()},
            ),
        )
        stage.rename(dest)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    with no_network():
        print(json.dumps(build(load_config(parser.parse_args().config)), indent=2))
