"""Run isolated experiments and commit environment and policy progress after each step."""

import argparse
import copy
import fcntl
import json
import pickle
import random
import subprocess
from pathlib import Path

from src.data_processing.common import digest, file_hash, records

from .agents import PROMPTS
from .board import fixed
from .environment import RealEnvironment, entries, usage
from .provider import CONFIG, QuotaExceeded, dump, load_config


def split_schedule(tasks, seed):
    """Freeze one seeded pass over distinct task IDs, independent of API completion order."""
    ids = [t["task_id"] for t in tasks]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Empty split or repeated task ID")
    random.Random(seed).shuffle(ids)
    return ids


def run(args):
    cfg = load_config(args.config)
    if cfg["api"].get("offline"):
        raise ValueError("Offline configuration: use src.review_system.offline_training")
    if args.full_split:
        if args.smoke or args.steps is not None or args.index or args.episodes != 1:
            raise ValueError("--full-split determines its own episode and step limits")
        tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
        args.episodes = len(tasks)
        cfg["dqn"]["steps"] = args.episodes * cfg["max_steps"]
    if args.smoke:
        cfg["dqn"].update(cfg["smoke_dqn"])
    if args.steps is not None:
        cfg["dqn"]["steps"] = args.steps
    if args.episodes < 1 or cfg["dqn"]["steps"] < 1 or args.index < 0:
        raise ValueError("Invalid episode count, step limit or starting index")
    root = Path(cfg["runs"]) / args.run
    root.mkdir(parents=True, exist_ok=True)
    with (root / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _run(args, cfg, root)


def same_protocol(previous, requested):
    """A longer sampling horizon can reuse all prior experience and optimizer state."""
    normalized = copy.deepcopy(requested)
    normalized.update(episodes=previous["episodes"], git_commit=previous["git_commit"])
    normalized["config"]["dqn"]["steps"] = previous["config"]["dqn"]["steps"]
    return all(previous[k] == v for k, v in normalized.items())


def _run(args, cfg, root):
    seed = cfg["seed"]
    params = dict(
        config=cfg,
        git_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        dataset_version=file_hash(Path(cfg["dataset"]) / "dataset_manifest.json"),
        prompts={p.name: file_hash(p) for p in PROMPTS.glob("*.txt")},
        scheduler=args.scheduler,
        split=args.split,
        seed=seed,
        initial_task=args.index,
        episodes=args.episodes,
        checkpoint_source=str(args.from_checkpoint) if args.from_checkpoint else None,
    )
    schedule = None
    if args.full_split:
        tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
        schedule = split_schedule(tasks, seed)
        params["task_order_sha256"] = digest(schedule)
    signature = digest({k: v for k, v in params.items() if k != "git_commit"})
    manifest = root / "manifest.json"
    if manifest.exists():
        saved = json.loads(manifest.read_text())
        if saved["signature"] != signature:
            if (
                not same_protocol(saved, params)
                or args.episodes < saved["episodes"]
                or cfg["dqn"]["steps"] < saved["config"]["dqn"]["steps"]
            ):
                raise ValueError("Run protocol changed; select a new run directory")
            saved.setdefault("extensions", []).append(
                dict(
                    previous_steps=saved["config"]["dqn"]["steps"],
                    previous_episodes=saved["episodes"],
                    previous_commit=saved["git_commit"],
                )
            )
            saved.update(params, signature=signature)
        if (
            (schedule is None and saved["status"] in ("usage_unknown", "evaluation_unknown"))
            or saved.get("completed_episodes", 0) >= args.episodes
            or (
                args.scheduler == "dqn"
                and args.split == "train"
                and saved.get("completed_steps", 0) >= cfg["dqn"]["steps"]
            )
        ):
            return
    else:
        saved = dict(params, signature=signature, run_id=root.name, status="initialized")
        dump(root / "config_snapshot.json", params)
        if schedule is not None:
            dump(root / "task_order.json", schedule)
    saved["status"] = "running"
    dump(manifest, saved)
    progress_file = root / "progress.json"
    progress = (
        json.loads(progress_file.read_text())
        if progress_file.exists()
        else {"episode": 0, "steps": 0, "last": None, "memory": {}}
    )
    policy = None
    training = args.scheduler == "dqn" and args.split == "train"
    cp = root / "checkpoint.pt"
    if args.scheduler == "dqn":
        from .dqn import Policy

        # The original checkpoint identity includes its initial horizon. The algorithm
        # and replay remain identical when only the requested number of samples grows.
        initial = json.loads((root / "config_snapshot.json").read_text())
        policy = Policy(initial["config"], params)
        if cp.exists():
            progress = policy.load(cp)
        elif args.from_checkpoint:
            policy.load(args.from_checkpoint, weights_only=True)
        elif not training:
            raise ValueError("Evaluation requires --from-checkpoint")
        if not cp.exists():
            policy.save(cp, progress)
        saved["device"] = str(policy.device)
    previous_commit = saved.get("runtime_git_commit", saved["git_commit"])
    if params["git_commit"] != previous_commit:
        saved.setdefault("code_revisions", []).append(
            dict(
                previous=previous_commit,
                current=params["git_commit"],
                after_committed_steps=progress["steps"],
                after_completed_episodes=progress["episode"],
            )
        )
    saved["runtime_git_commit"] = params["git_commit"]
    dump(manifest, saved)
    tasks = list(records(Path(cfg["dataset"]) / "tasks" / f"{args.split}_tasks.jsonl"))
    try:
        while progress["episode"] < args.episodes:
            n = progress["episode"]
            eid = f"episode-{n:04}"
            index = args.index if not n else random.Random(seed + n).randrange(len(tasks))
            episode_root = root
            if schedule is not None:
                index = schedule[n]
                episode_root = root / "trajectories" / eid
            env = RealEnvironment(cfg, episode_root, args.split, eid, progress["memory"])
            if env.active.exists():
                data = pickle.loads(env.active.read_bytes())
                if (
                    getattr(data[0], "episode_id", None) == eid
                    or (
                        data[0].task["task_id"]
                        == (index if isinstance(index, str) else tasks[index]["task_id"])
                        and (progress["last"] or {}).get("episode") == n
                    )
                    or (data[2] and data[2]["episode_id"] == eid)
                ):
                    env.restore(data)
                else:
                    env.reset(index)
                    env.checkpoint()
            else:
                env.reset(index)
                env.checkpoint()
            while True:
                # If the process stopped after journaling but before trainer commit, consume the durable transition.
                last = progress["last"] or {}
                ready = [
                    s
                    for s in entries(episode_root / "steps.jsonl")
                    if s["episode_id"] == eid
                    and s["step_id"] > (last["step"] if last.get("episode") == n else 0)
                ]
                if ready:
                    e = ready[0]
                    if env.pending:
                        e = env.step(env.pending["action"])
                else:
                    if env.pending:
                        a = env.pending["action"]
                        decision = env.pending["decision"]
                    elif policy:
                        a, decision = policy.choose(env.get_state(), env.get_action_mask(), training)
                    else:
                        a = fixed(env.board, args.scheduler)
                        decision = dict(q_values=None, epsilon=None, selection="fixed")
                    e = env.step(a, decision)
                progress["steps"] += 1
                progress.update(last=dict(episode=n, step=e["step_id"]), memory=env.memory)
                if e["done"]:
                    progress["episode"] += 1
                if policy and training:
                    metric = policy.observe(e, progress["steps"])
                    env.log_once("training", dict(episode_id=eid, step_id=e["step_id"], **metric))
                if policy:
                    policy.save(cp, progress)
                dump(progress_file, progress)
                saved.update(completed_steps=progress["steps"], completed_episodes=progress["episode"])
                dump(manifest, saved)
                # A denied call keeps its unknown billing. After quota recovery its
                # resumed step may remain unscored; Policy.observe excludes it from replay.
                stop_unscored = e["reward"] is None and (schedule is None or "service_error" in e)
                reached_limit = (
                    policy
                    and training
                    and progress["steps"] >= cfg["dqn"]["steps"]
                    and progress["episode"] < args.episodes
                )
                if stop_unscored or reached_limit:
                    if e["usage"]["total_tokens"] is None:
                        saved["status"] = "usage_unknown"
                    elif e["reward"] is None:
                        saved["status"] = "evaluation_unknown"
                    else:
                        saved["status"] = "step_budget"
                    dump(manifest, saved)
                    return
                if e["done"]:
                    maintenance = root / "stop-after-episode"
                    if maintenance.exists() and progress["episode"] < args.episodes:
                        saved["status"] = "maintenance_boundary"
                        dump(manifest, saved)
                        maintenance.rename(root / f"maintenance-after-{progress['episode']:04d}.txt")
                        return
                    break
        saved["status"] = "complete"
        dump(manifest, saved)
    except QuotaExceeded as err:
        saved.update(
            status="quota_exhausted", error=str(err), pending_episode=env.id, pending_step=env.board.step
        )
        dump(manifest, saved)
        interrupted = env.pending or {}
        calls = entries(env.path / "api_calls.jsonl")
        report = dict(
            service_error=str(err),
            task_id=env.board.task["task_id"],
            episode=env.id,
            pending_step=env.board.step,
            pending_action=interrupted.get("agent"),
            pending_stage="judge" if interrupted.get("done") else "agent",
            committed_steps=progress["steps"],
            completed_episodes=progress["episode"],
            model_checkpoint=str(cp) if cp.exists() else None,
            environment_checkpoint=str(env.active),
            usage_scope="interrupted_episode" if schedule is not None else "whole_run",
            approved_workflow_usage=usage([r for r in calls if r.get("stage") == "agent" and r.get("usage")]),
            unknown_usage_calls=sum(r.get("usage") is None for r in calls),
        )
        dump(root / "quota_summary.json", report)
        draft = env.board.items.get("review", {}).get("payload")
        if draft:
            dump(root / "interrupted-draft.json", draft)
        raise SystemExit("Tongji quota exhausted; progress and pending action checkpointed.") from None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=CONFIG)
    p.add_argument("--run", required=True)
    p.add_argument("--scheduler", choices=["weak", "strong", "dqn"], required=True)
    p.add_argument("--split", choices=["train", "val", "test"], default="train")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--episodes", type=int, default=1)
    p.add_argument("--steps", type=int)
    p.add_argument("--from-checkpoint", type=Path)
    p.add_argument("--smoke", action="store_true")
    p.add_argument(
        "--full-split",
        action="store_true",
        help="Visit every task in the split exactly once in seeded order and shard its trace",
    )
    run(p.parse_args())


if __name__ == "__main__":
    main()
