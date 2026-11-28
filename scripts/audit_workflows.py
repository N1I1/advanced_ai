"""Reconcile raw provider events, observations, rewards and checkpoints, then plot measured updates."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch

from src.review_system.environment import entries, usage
from src.review_system.evaluation import reward
from src.review_system.provider import dump

PRIVATE = {
    "retrieval_difficulty",
    "positive_paper_ids",
    "relevance_labels",
    "hard_negative_ids",
    "easy_negative_ids",
    "reference_key_points",
    "evaluation_rubric",
}


def keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from keys(v)
    if isinstance(value, list):
        for v in value:
            yield from keys(v)


def audit(root):
    manifest = json.loads((root / "manifest.json").read_text())
    cfg = manifest["config"]
    steps = entries(root / "steps.jsonl")
    episodes = entries(root / "episodes.jsonl")
    calls = entries(root / "api_calls.jsonl")
    tools = entries(root / "tool_calls.jsonl")
    train = entries(root / "training.jsonl")
    all_actors = Counter()
    checked = set()
    for s in steps:
        tag = s["episode_id"], s["step_id"]
        assert tag not in checked, ("duplicate step", tag)
        checked.add(tag)
        relevant = [
            r for r in calls if (r.get("episode_id"), r.get("step_id")) == tag and r["stage"] == "agent"
        ]
        assert s["usage"] == usage(relevant), tag
        assert s["action_mask"][s["action"]] and s["done"] != any(s["next_action_mask"]), tag
        assert len(s["state"]) == len(s["next_state"]) == len(s["state_feature_names"]), tag
        assert not PRIVATE.intersection(keys(s["input_context"])), tag
        assert s["agent"] == cfg["actions"][s["action"]], tag
        assert s["reward_components"] == reward(
            cfg,
            s["before"],
            s["after"],
            s["usage"]["total_tokens"],
            s["evaluation"]["mismatch"],
            s["done"],
            s.get("quality"),
            s["termination_reason"] == "completed",
        ), tag
        assert s["tool_calls"] == sum(
            (r["episode_id"], r["step_id"]) == tag and r["stage"] == "agent" for r in tools
        ), tag
        all_actors[s["agent"]] += 1
    for e in episodes:
        ss = [s for s in steps if s["episode_id"] == e["episode_id"]]
        assert [s["step_id"] for s in ss] == list(range(1, e["total_steps"] + 1))
        assert sum(s["done"] for s in ss) == 1 and ss[-1]["done"]
        assert all(
            s["next_state"] == t["state"] and s["next_action_mask"] == t["action_mask"]
            for s, t in zip(ss, ss[1:])
        )
        if e["workflow"]["total_tokens"] is not None:
            assert sum(s["usage"]["total_tokens"] for s in ss) == e["workflow"]["total_tokens"]
        if e["total_reward"] is not None:
            assert math.isclose(sum(s["reward"] for s in ss), e["total_reward"])
        assert (
            usage([r for r in calls if r["stage"] == "evaluation" and r["episode_id"] == e["episode_id"]])
            == e["judge"]
        )
    for r in calls:
        assert not {"Authorization", "reasoning", "reasoning_content"}.intersection(
            (r.get("output") or {}).keys()
        )
    result = dict(
        status=manifest["status"],
        split=manifest["split"],
        git_commit=manifest["git_commit"],
        steps=len(steps),
        actions=dict(all_actors),
        workflow=usage([r for r in calls if r["stage"] == "agent"]),
        judge=usage([r for r in calls if r["stage"] == "evaluation"]),
        episodes=episodes,
        tool_calls=len(tools),
        training_updates=sum(row["loss"] is not None for row in train),
        target_syncs=sum(row["target_sync"] for row in train),
        train_seconds=sum(row["train_seconds"] for row in train),
        audit="pass",
        mismatch_evaluated=sum(s["evaluation"]["mismatch"] is not None for s in steps),
    )
    if (root / "checkpoint.pt").exists():
        cp = torch.load(root / "checkpoint.pt", map_location="cpu", weights_only=True)
        result["checkpoint"] = dict(
            steps=cp["steps"],
            replay=len(cp["replay"]),
            features=len(cp["features"]),
            actions=len(cp["actions"]),
            device=manifest.get("device"),
        )
        if manifest["split"] != "train":
            assert not train and not cp["replay"] and not cp["steps"]
            assert all(s["decision"]["epsilon"] == 0 for s in steps)
    if (root / "device_benchmark.json").exists():
        result["device_benchmark"] = json.loads((root / "device_benchmark.json").read_text())
    return result


def plot_training(run, out):
    rows = entries(run / "training.jsonl")
    steps = entries(run / "steps.jsonl")
    fig, axes = plt.subplots(3, 1, figsize=(8, 7), sharex=True, layout="constrained")
    x = range(1, len(steps) + 1)
    axes[0].plot(x, [r["reward"] for r in steps], "o-", label="Observed reward")
    axes[1].plot(
        range(1, len(rows) + 1), [r["loss"] for r in rows], "o-", color="tab:orange", label="Huber loss"
    )
    axes[2].plot(
        x,
        [r["decision"]["q_values"][r["action"]] for r in steps],
        "o-",
        color="tab:green",
        label="Selected action Q",
    )
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.25)
    axes[-1].set_xlabel("Real environment step")
    fig.suptitle("DQN pilot on formal training tasks")
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--output", type=Path, default=Path("reports/workflow"))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = {}
    for run in args.runs:
        results[run.name] = audit(run)
        if entries(run / "training.jsonl"):
            plot_training(run, args.output / (run.name + ".png"))
    dump(args.output / "audit.json", results)


if __name__ == "__main__":
    main()
