"""Summarize a one-pass DQN run directly from its checkpoint and episode journals."""

import argparse
import json
from collections import Counter
from pathlib import Path

import torch

from src.data_processing.common import digest, records
from src.review_system.provider import dump


def read_jsonl(path: Path):
    """A live append may expose an incomplete trailing line; it has not been committed."""
    if path.exists():
        with path.open("rb") as stream:
            for line in stream:
                if line.endswith(b"\n"):
                    yield json.loads(line)


def summarize(root: Path) -> dict:
    manifest = json.loads((root / "manifest.json").read_text())
    order = json.loads((root / "task_order.json").read_text())
    split = manifest["split"]
    source = Path(manifest["config"]["dataset"]) / "tasks" / f"{split}_tasks.jsonl"
    tasks = {r["task_id"]: r for r in records(source)}
    if (
        digest(order) != manifest["task_order_sha256"]
        or len(order) != len(tasks)
        or set(order) != tasks.keys()
    ):
        raise ValueError("Task order differs from the public dataset or manifest")
    checkpoint = torch.load(root / "checkpoint.pt", weights_only=True, map_location="cpu")
    progress = checkpoint["progress"]
    outcomes = Counter()
    api = {}
    updates = 0
    missing_rewards = 0
    committed = 0
    observed_episodes = 0
    successful = []
    seen = []
    last = progress["last"]
    for folder in sorted((root / "trajectories").glob("episode-*")):
        number = int(folder.name.split("-")[-1])
        terminal = list(read_jsonl(folder / "episodes.jsonl"))
        for row in terminal:
            if row["task_id"] != order[number] or row["dataset_split"] != split:
                raise ValueError(f"Episode {number} does not match scheduled task and split")
        if number < progress["episode"]:
            if len(terminal) != 1:
                raise ValueError(f"Missing or duplicate terminal event for episode {number}")
            observed_episodes += 1
            outcomes[terminal[0]["termination_reason"]] += 1
            if terminal[0]["success"]:
                successful.append(terminal[0]["task_id"])
        for row in read_jsonl(folder / "training.jsonl"):
            if last and (number, row["step_id"]) <= (last["episode"], last["step"]):
                committed += 1
                updates += row["loss"] is not None
        for row in read_jsonl(folder / "rewards.jsonl"):
            if last and (number, row["step_id"]) <= (last["episode"], last["step"]):
                missing_rewards += row["total_reward"] is None
        contacted = False
        for row in read_jsonl(folder / "api_calls.jsonl"):
            stage = row["stage"]
            bucket = api.setdefault(
                stage, dict(requests=0, successful_responses=0, reported_tokens=0, unknown_usage=0)
            )
            bucket["requests"] += 1
            bucket["successful_responses"] += row["status"] == 200
            contacted |= stage == "agent" and row["status"] == 200
            tokens = (row.get("usage") or {}).get("total_tokens")
            if tokens is None:
                bucket["unknown_usage"] += 1
            else:
                bucket["reported_tokens"] += tokens
        if contacted:
            seen.append(order[number])
    if (
        observed_episodes != progress["episode"]
        or committed != checkpoint["steps"]
        or committed != progress["steps"]
    ):
        raise ValueError("Checkpoint does not reconcile with durable episode and training events")
    complete = observed_episodes == len(order) and len(seen) == len(order) and updates > 0
    if manifest["status"] == "complete" and not complete:
        raise ValueError("Missing coverage or optimizer updates in completed run")
    return dict(
        run_id=root.name,
        split=split,
        status=manifest["status"],
        git_commit=manifest["git_commit"],
        scheduled=len(order),
        tasks_with_responses=len(seen),
        terminal_tasks=observed_episodes,
        accepted_reviews=len(successful),
        remaining=len(order) - observed_episodes,
        termination_reasons=dict(outcomes),
        committed_steps=committed,
        gradient_updates=updates,
        replay_size=len(checkpoint["replay"]),
        unscored_steps=missing_rewards,
        unique_candidate_papers=len({i for tid in seen for i in tasks[tid]["candidate_paper_ids"]}),
        device=manifest.get("device"),
        epsilon=checkpoint["epsilon"],
        api=api,
        next_unfinished_task=order[observed_episodes] if observed_episodes < len(order) else None,
        all_tasks_processed=complete,
        quota_interruption=json.loads((root / "quota_summary.json").read_text())
        if (root / "quota_summary.json").exists() and manifest["status"] == "quota_exhausted"
        else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    result = summarize(args.run)
    if args.save:
        dump(args.save, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
