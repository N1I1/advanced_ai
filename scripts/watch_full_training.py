"""Monitor a live full-split runner; preserve recovery points without submitting API requests."""

import argparse
import fcntl
import json
import math
import os
import statistics
import time
from collections import Counter
from pathlib import Path

import torch

from scripts.full_training_status import read_jsonl, save_handoff, summarize
from src.review_system.provider import dump


def runner_live(root: Path) -> bool:
    """The trainer holds an exclusive run lock for its entire lifetime."""
    with (root / "run.lock").open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def health(root: Path, preserve: bool = False) -> dict:
    manifest = json.loads((root / "manifest.json").read_text())
    live = runner_live(root)
    cfg = manifest["config"]["dqn"]
    cp_path = root / "checkpoint.pt"
    cp = torch.load(cp_path, map_location="cpu", weights_only=True)
    step = cp["steps"]
    last = cp["progress"]["last"]
    reasons = Counter()
    recent_ends = []
    judged = []
    costs = []
    train = []
    for folder in sorted((root / "trajectories").glob("episode-*")):
        n = int(folder.name.split("-")[-1])
        if n < cp["progress"]["episode"]:
            for e in read_jsonl(folder / "episodes.jsonl"):
                reasons[e["termination_reason"]] += 1
                recent_ends.append(e["success"])
                if e["judge"]["api_calls"] and e["final_quality"] is not None:
                    judged.append(e["final_quality"])
                if e["workflow"]["total_tokens"] is not None:
                    costs.append(e["workflow"]["total_tokens"])
        train.extend(
            t
            for t in read_jsonl(folder / "training.jsonl")
            if last and (n, t["step_id"]) <= (last["episode"], last["step"])
        )
    measured = [r["loss"] for r in train if r["loss"] is not None]
    recent_losses = measured[-50:]
    issues = {}
    finite = all(
        torch.isfinite(v).all().item() for state in (cp["online"], cp["target"]) for v in state.values()
    )
    finite_losses = all(math.isfinite(x) for x in measured)
    if not finite or not finite_losses:
        issues["nonfinite"] = "Nonfinite network parameter or optimizer loss."
    if len(train) != step or cp["progress"]["steps"] != step:
        issues["ledger"] = "Optimizer checkpoint and committed training events disagree."
    if step >= cfg["warmup"] and len(cp["replay"]) >= cfg["batch"] and not measured:
        issues["no_updates"] = "Eligible replay and warm-up complete, but no gradient updates."
    if len(recent_ends) >= 5 and not any(recent_ends[-5:]):
        issues["review_failures"] = "Five consecutive terminal episodes without an accepted review."
    if (
        len(measured) >= 100
        and finite_losses
        and statistics.median(recent_losses) > 10 * max(0.01, statistics.median(measured[-100:-50]))
    ):
        issues["loss_shift"] = "Recent median Huber loss exceeds ten times the previous 50-update window."
    if len(judged) >= 20 and statistics.median(judged[-10:]) + 0.2 < statistics.median(judged[-20:-10]):
        issues["quality_shift"] = (
            "Median blind judge quality fell by more than 0.20 across adjacent ten-review windows; inspect task mix and evidence."
        )
    if len(costs) >= 20 and statistics.median(costs[-10:]) > 2 * statistics.median(costs[-20:-10]):
        issues["usage_shift"] = (
            "Median workflow tokens more than doubled across adjacent ten-episode windows."
        )
    last_folder = root / "trajectories" / f"episode-{(last or {}).get('episode', 0):04d}"
    latest_steps = list(read_jsonl(last_folder / "steps.jsonl"))
    recent_actions = [s["agent"] for s in latest_steps[-5:]]
    if len(latest_steps) >= 5 and all(not s["valid"] for s in latest_steps[-5:]):
        issues["invalid_artifacts"] = "Five consecutive invalid agent artifacts in the current episode."
    recent_q = [q for s in latest_steps[-5:] for q in s["decision"].get("q_values") or []]
    if not all(math.isfinite(x) for x in recent_q):
        issues["nonfinite_q"] = "Nonfinite action values."
    for s in latest_steps[-5:]:
        if not s["action_mask"][s["action"]]:
            issues["illegal_action"] = "Recorded an unmasked action outside the legal set."
    if not live and manifest["status"] == "running":
        issues["runner_gone"] = "The runner released its lock while the manifest still says running."
    if manifest["status"] in {"usage_unknown", "evaluation_unknown", "quota_exhausted"}:
        issues[manifest["status"]] = manifest.get("error", manifest["status"])
    snapshots = root / "recovery"
    snapshots.mkdir(exist_ok=True)
    latest = max((int(p.stem.split("-")[1]) for p in snapshots.glob("step-*.pt")), default=-1)
    if (
        preserve
        and finite
        and finite_losses
        and step > 0
        and (latest < 0 or step // 100 > latest // 100 or not live and step != latest)
    ):
        # Pin the inode before inspecting it; the trainer publishes by atomic rename.
        tmp = snapshots / "candidate.pt"
        tmp.unlink(missing_ok=True)
        os.link(cp_path, tmp)
        pinned = torch.load(tmp, map_location="cpu", weights_only=True)
        if pinned["steps"] == step:
            tmp.replace(snapshots / f"step-{step:07d}.pt")
        else:
            tmp.unlink()
    return dict(
        timestamp=time.time(),
        runner_live=live,
        status=manifest["status"],
        step=step,
        terminal_episodes=cp["progress"]["episode"],
        termination_reasons=dict(reasons),
        judged_reviews=len(judged),
        recent_judge_median=statistics.median(judged[-10:]) if judged else None,
        recent_workflow_token_median=statistics.median(costs[-10:]) if costs else None,
        replay_size=len(cp["replay"]),
        updates=len(measured),
        warmup=cfg["warmup"],
        loss_last=measured[-1] if measured and finite_losses else None,
        epsilon=cp["epsilon"],
        recent_actions=recent_actions,
        q_abs_max=max((abs(x) for x in recent_q if math.isfinite(x)), default=None),
        active_issues=issues,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--watch", type=int, default=0, help="Seconds between observations")
    args = parser.parse_args()
    if not args.watch:
        print(json.dumps(health(args.run), ensure_ascii=False))
        return
    monitor_lock = (args.run / "monitor.lock").open("a")
    fcntl.flock(monitor_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    previous = {}
    while True:
        report = health(args.run, preserve=True)
        dump(args.run / "health.json", report)
        held = report["active_issues"]
        changes = {k: v for k, v in held.items() if previous.get(k) != v}
        recovered = sorted(set(previous) - set(held))
        if changes or recovered:
            with (args.run / "health-events.jsonl").open("a") as stream:
                stream.write(
                    json.dumps(
                        dict(
                            time=report["timestamp"], step=report["step"], issues=changes, recovered=recovered
                        ),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        previous = held
        if not report["runner_live"]:
            save_handoff(args.run, summarize(args.run))
        if not report["runner_live"]:
            print(json.dumps(report, ensure_ascii=False))
            break
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
