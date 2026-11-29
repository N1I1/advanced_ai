"""Evaluate frozen DQN or a four-stage fixed workflow on an explicit common task list."""

import argparse
import fcntl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import BoundedSemaphore

from src.data_processing.common import file_hash, read

from .agents import execute
from .board import Blackboard
from .collection import CONFIG, episode, frozen_policy, stable
from .data import compliant, task_data
from .environment import entries, usage
from .evaluation import Evaluator
from .provider import Client, Journal, RequestGate, dump, load_config

STAGES = ("retrieval", "summary", "verification", "writing")


def fixed_episode(cfg, path, split, tid, tier, gate):
    """Dispatch four forward-only stages. Each summary group gets one artifact attempt."""
    task, papers = task_data(Path(cfg["dataset"]), split, tid)
    b = Blackboard(task, papers, cfg)
    journal = Journal(path)
    client = Client(cfg, journal, gate)
    evaluator = Evaluator(Path(cfg["dataset"]), split, tid)

    def run(role, ids, batch=0):
        context = b.context(role, ids)
        if role == "writing" and b.summaries():
            # Expose all checked evidence plus explicit verifier cautions for the one draft.
            context.update(
                summaries=b.summaries(), verification_feedback={i: b.feedback(i) for i in b.summaries()}
            )
            context["metadata"] = {
                i: {k: v for k, v in b.papers[i].items() if k != "abstract"} for i in b.summaries()
            }
        tags = dict(stage="agent", episode_id=path.name, step_id=b.step, batch=batch)
        out = execute(client, role, tier, context, b, tags, repair_output=False)
        b.apply(role, f"{role}.{tier}", ids, out)
        if role == "writing":
            b.items["review"]["parent_artifact_ids"] = list(b.summaries())
            b.items["review"]["parent_versions"] = [b.items[i]["version"] for i in b.summaries()]
        return dict(ids=ids, output=out)

    report = []
    for b.step, role in enumerate(STAGES, 1):
        if role == "retrieval":
            groups = [["selection"]]
        elif role == "summary":
            size = b.rules["summary_group_size"]
            groups = [b.selected[i : i + size] for i in range(0, len(b.selected), size)]
        elif role == "verification":
            groups = [list(b.summaries())] if b.summaries() else []
        else:
            groups = [["review"]] if b.summaries() else []
        results = []
        for batch, ids in enumerate(groups):
            try:
                results.append(run(role, ids, batch))
            except ValueError as e:
                results.append(dict(ids=ids, error=str(e)))
        report.append(
            dict(
                step=b.step,
                role=role,
                tier=tier,
                results=results,
                status="executed" if groups else "skipped_missing_input",
            )
        )
        dump(path / "stages.json", report)
    verdict, score = evaluator.judge(client, b, dict(episode_id=path.name, step_id=4))
    checks = b.compliance()
    rows = entries(path / "api_calls.jsonl")
    summary = dict(
        task_id=tid,
        tier=tier,
        protocol="four-stage-v1",
        stages=4,
        dispatched_stages=sum(bool(r["results"]) for r in report),
        artifact_attempts=sum(len(r["results"]) for r in report),
        reworks=0,
        checks=checks,
        common_draft_compliant=bool(checks and compliant(checks)),
        summary_verification=b.checks,
        judge=verdict,
        final_quality=score,
        workflow=usage([r for r in rows if r["stage"] == "agent"]),
        judge_usage=usage([r for r in rows if r["stage"] == "evaluation"]),
    )
    dump(path / "artifacts.json", b.items)
    dump(path / "result.json", summary)
    return summary


def benchmark(cfg, root, split, ids, checkpoint, scheduler, parallel, seed, gate=None, slots=None):
    if split not in ("val", "test") or not ids or len(ids) != len(set(ids)) or parallel < 1:
        raise ValueError("Provide distinct val/test IDs and positive concurrency")
    for tid in ids:
        task_data(Path(cfg["dataset"]), split, tid)
    gate = gate or RequestGate(cfg["api"]["concurrency"])
    slots = slots or BoundedSemaphore(parallel)
    memory = read(Path(cfg["runs"]) / "memory.json")["memory"]
    snapshot = read(Path(cfg["runs"]) / "config_snapshot.json")
    policy = None
    if scheduler == "dqn":
        if file_hash(checkpoint) == snapshot["checkpoint_hash"]:
            policy = frozen_policy(cfg, checkpoint)
        else:
            from .finetune import new_policy

            policy = new_policy(cfg)
            policy.load(checkpoint, weights_only=True)
            policy.online.eval().requires_grad_(False)
    stable(
        root / "protocol.json",
        dict(
            split=split,
            ids=ids,
            seed=seed,
            scheduler=scheduler,
            checkpoint=file_hash(checkpoint) if scheduler == "dqn" else None,
            memory=memory,
            config=cfg,
            prompts=snapshot["prompts"],
            epsilon=0,
            parallel=parallel,
        ),
    )

    def run(tid):
        path = root / tid
        if (path / "result.json").exists():
            return read(path / "result.json")
        if scheduler != "dqn":
            return fixed_episode(cfg, path, split, tid, scheduler.removeprefix("all-"), gate)
        episode(cfg, path, split, tid, memory, gate, policy, 0.0, seed)
        result = entries(path / "episodes.jsonl")[0]
        from .data import check_review, limits

        public, papers = task_data(Path(cfg["dataset"]), split, tid)
        artifacts = read(path / (tid + "-artifacts.json"))
        draft = artifacts.get("review", {}).get("payload")
        allowed = {i for i in papers if i in artifacts and artifacts[i]["status"] == "current"}
        checks = (
            check_review(
                draft["review"], draft["cited_paper_ids"], allowed, limits(public, cfg["word_tolerance"])
            )
            if draft
            else {}
        )
        result.update(checks=checks, common_draft_compliant=bool(checks and compliant(checks)))
        dump(path / "result.json", result)
        return result

    def limited(tid):
        with slots:
            return run(tid)

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        result = list(pool.map(limited, ids))
    dump(root / "results.json", result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--split", choices=["val", "test"], required=True)
    p.add_argument("--task-ids", nargs="+", required=True)
    p.add_argument("--scheduler", nargs="+", choices=["dqn", "all-weak", "all-strong"], required=True)
    p.add_argument("--checkpoint", type=Path)
    p.add_argument("--parallel", type=int, default=4)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    if "dqn" in args.scheduler and args.checkpoint is None:
        p.error("DQN evaluation requires --checkpoint")
    cfg = load_config(CONFIG)
    if len(set(args.scheduler)) != len(args.scheduler) or args.parallel < 1:
        p.error("Use unique schedulers and positive concurrency")
    root = Path(cfg["runs"]) / "evaluation" / args.split
    root.mkdir(parents=True, exist_ok=True)
    gate = RequestGate(cfg["api"]["concurrency"])
    slots = BoundedSemaphore(args.parallel)
    with (Path(cfg["runs"]) / "collection.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=len(args.scheduler)) as pool:
            futures = [
                pool.submit(
                    benchmark,
                    cfg,
                    root / s,
                    args.split,
                    args.task_ids,
                    args.checkpoint,
                    s,
                    args.parallel,
                    args.seed,
                    gate,
                    slots,
                )
                for s in args.scheduler
            ]
            for future in futures:
                future.result()


if __name__ == "__main__":
    main()
