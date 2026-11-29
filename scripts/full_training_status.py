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
    scored = []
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
                if row["total_reward"] is None:
                    missing_rewards += 1
                else:
                    scored.append((row["episode_id"], row["step_id"]))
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
    replay = [(row["episode_id"], row["step_id"]) for row in checkpoint["replay"]]
    capacity = manifest["config"]["dqn"]["capacity"]
    if replay != scored[-capacity:]:
        raise ValueError("Replay identities differ from the scored training transitions")
    contributing_tasks = len({eid for eid, _ in scored})
    complete = (
        observed_episodes == len(order) and len(seen) == contributing_tasks == len(order) and updates > 0
    )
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
        tasks_contributing_transitions=contributing_tasks,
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


def save_handoff(root: Path, result: dict) -> None:
    """Persist the audited end state, including a partial checkpoint after a service stop."""
    import datetime

    from src.data_processing.common import file_hash, write_lines

    dump(root / "status.json", result)
    heading = "全量 Train 训练完成" if result["all_tasks_processed"] else "Train 训练中断记录"
    api = result["api"]
    lines = [
        f"# {heading}",
        "",
        f"核对时间 {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}。",
        f"状态为 `{result['status']}`。覆盖 {result['terminal_tasks']}／{result['scheduled']} 个已终止任务，验收通过 {result['accepted_reviews']} 个，剩余 {result['remaining']} 个。",
        f"已提交 {result['committed_steps']} 个调度步，回放含 {result['replay_size']} 条经验，实际梯度更新 {result['gradient_updates']} 次。未取得数值奖励的步骤有 {result['unscored_steps']} 个。",
        "",
        "|调用类型|请求数|服务端已报告 Token|用量未知请求|",
        "|---|---:|---:|---:|",
    ]
    for stage, row in api.items():
        lines.append(f"|{stage}|{row['requests']}|{row['reported_tokens']:,}|{row['unknown_usage']}|")
    lines.extend(
        ["", f"模型 checkpoint 为 `{root}/checkpoint.pt`，SHA-256 为 `{file_hash(root / 'checkpoint.pt')}`。"]
    )
    if result["quota_interruption"]:
        q = result["quota_interruption"]
        lines.extend(
            [
                "",
                f"同济返回积分不足。当前任务为 `{q['task_id']}`，中断在 {q['episode']} 的第 {q['pending_step']} 步，执行者为 `{q['pending_action']}`，阶段为 `{q['pending_stage']}`。",
                f"黑板和待执行动作保存在 `{q['environment_checkpoint']}`。服务端的额度说明保存在 `{root}/quota_summary.json`。",
            ]
        )
    if not result["all_tasks_processed"]:
        if result["gradient_updates"] == 0:
            lines.append("当前网络尚未发生梯度更新。已收集的真实经验保留在回放中，可用于接续预热。")
        lines.extend(
            [
                "",
                "确认服务恢复后，使用原运行目录和原配置接续。积分停止标记在确认额度恢复后归档。",
                "",
                "```sh",
                f"uv run --locked python -m src.review_system.runner --scheduler dqn --split train --full-split --run {root.name}",
                "```",
            ]
        )
    write_lines(root / "training-handoff.md", lines)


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
