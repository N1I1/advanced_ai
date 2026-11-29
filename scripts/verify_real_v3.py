"""Cross-check saved episode memory, policy logs and source protection without HTTP."""

import argparse
import pickle
from pathlib import Path

import torch

from src.data_processing.common import file_hash, read
from src.review_system.collection import CONFIG, observe
from src.review_system.environment import entries
from src.review_system.finetune import new_policy, validate_step
from src.review_system.offline_guard import no_network
from src.review_system.provider import dump, load_config


def verify(cfg):
    root = Path(cfg["runs"])
    manifest = read(root / "protected-inventory.json")
    changes = [p for p, v in manifest.items() if not Path(p).is_file() or file_hash(Path(p)) != v]
    plan = read(root / "task_selection.json")["tasks"]
    seen = set()
    total = ended = 0
    if changes:
        raise ValueError(f"Original files changed: {changes}")
    for row in plan:
        folder = root / "collection" / ("v3-" + row["task_id"])
        steps = entries(folder / "steps.jsonl")
        if not steps:
            continue
        memory = read(folder / "initial_memory.json")
        for i, s in enumerate(steps):
            validate_step(s, steps[i - 1] if i else None, cfg)
            key = (s["episode_id"], s["step_id"])
            if (
                key in seen
                or s["task_id"] != row["task_id"]
                or s["episode_id"] != folder.name
                or s["step_id"] != i + 1
            ):
                raise ValueError("Episode or step identity collision")
            seen.add(key)
            observe(memory, s, cfg)
        ends = entries(folder / "episodes.jsonl")
        total += len(steps)
        if ends:
            ended += 1
            with (folder / "active.pkl").open("rb") as f:
                b, actual, pending, _ = pickle.load(f)
            if actual != memory or pending or b.step != len(steps) or not steps[-1]["done"] or len(ends) != 1:
                raise ValueError("Ended blackboard differs from journal")
    global_state = read(root / "memory.json")
    memory = read(root / "initial_memory.json")
    prev = None
    for tid, step in global_state["order"]:
        if tid != prev:
            steps = entries(root / "collection" / ("v3-" + tid) / "steps.jsonl")
        observe(memory, steps[step - 1], cfg)
        prev = tid
    if memory != global_state["memory"]:
        raise ValueError("Global memory differs from deterministic merge")
    check = {}
    for ck in sorted((root / "checkpoints").glob("update_*.pt")):
        p = new_policy(cfg)
        progress = p.load(ck, weights_only=True)
        if not all(torch.isfinite(v).all() for v in p.online.parameters()):
            raise ValueError("Invalid checkpoint weights")
        check[ck.name] = dict(update=progress["gradient_updates"], sha256=file_hash(ck))
    if check and (len(check) != len(cfg["fine_tuning"]["checkpoints"]) or ended != len(plan)):
        raise ValueError("Incomplete experiment or checkpoint series")
    return dict(
        protected=len(manifest),
        protected_hash_failures=changes,
        committed_steps=total,
        ended=ended,
        episodes_expected=len(plan),
        memory_observations=len(global_state["order"]),
        checkpoints=check,
        illegal_actions=0,
        discontinuities=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    cfg = load_config(parser.parse_args().config)
    with no_network() as guard:
        result = verify(cfg)
        result["external_requests"] = guard["blocked"]
        dump(Path(cfg["runs"]) / "metrics/integrity.json", result)
        print(result)
