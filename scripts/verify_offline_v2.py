"""Audit V2 artifacts against the archived blackboards, optimizer counters and sampling journal."""

import argparse
import csv
import pickle
from collections import Counter
from pathlib import Path

import torch

from src.data_processing.common import file_hash, read, records
from src.review_system.dqn import Policy
from src.review_system.offline_dataset import CONFIG, fingerprints, paths, require
from src.review_system.offline_guard import no_network
from src.review_system.provider import dump, load_config
from src.review_system.state import features


def verify(cfg):
    source, out = paths(cfg)
    manifest = read(out / "manifest.json")
    dm = read(out / "dataset/dataset_manifest.json")
    require(file_hash(source / "checkpoint.pt") == manifest["source_sha256"], "V1 checkpoint changed")
    require(fingerprints(source) == read(out / "source-before.json"), "V1 tree changed")
    data = list(records(out / "dataset/transitions.jsonl"))
    last = {r["episode_id"]: r for r in data}
    # These are trusted local V1 snapshots. No Journal constructor, restore method,
    # external call or write to an archived blackboard is involved.
    for episode, r in last.items():
        with (source / "trajectories" / episode / "active.pkl").open("rb") as f:
            board, memory, pending, _ = pickle.load(f)
        if pending:
            require(pending["step_id"] == r["step_id"] + 1, "Unexpected pending action")
            board.step = r["step_id"]
        board.cfg = cfg
        actual = features(board, memory)
        require(
            list(actual) == dm["feature_names"] and list(actual.values()) == r["next_state"],
            f"Live encoder disagrees with archived state: {episode}",
        )
    train = {r["transition_id"] for r in data if r["subset"] == "train"}
    draws = Counter()
    with (out / "metrics/training_metrics.csv").open() as f:
        for n, row in enumerate(csv.DictReader(f), 1):
            ids = row["sampled_ids"].split()
            require(
                int(row["update"]) == n
                and len(ids) == len(set(ids)) == cfg["dqn"]["batch"]
                and train.issuperset(ids),
                "Invalid minibatch",
            )
            draws.update(ids)
    require(draws.total() == manifest["gradient_updates"] * cfg["dqn"]["batch"], "Draw count mismatch")
    with (out / "metrics/sampling_counts.csv").open() as f:
        require(
            all(draws[r["transition_id"]] == int(r["sampling_count"]) for r in csv.DictReader(f)),
            "Sampling log mismatch",
        )
    identity = read(source / "config_snapshot.json")
    clone = Policy(cfg, identity)
    for c in manifest["checkpoints"]:
        p = out / c["path"]
        require(file_hash(p) == c["sha256"], "Checkpoint changed")
        progress = clone.load(p)
        require(
            progress["gradient_updates"] == c["update"] and clone.steps == 0 and len(clone.replay) == 0,
            "Invalid offline counters",
        )
    future = dict(cfg, api=dict(cfg["api"], offline=False))
    warm_start = Policy(future, identity)
    warm_start.load(out / manifest["checkpoints"][-1]["path"], weights_only=True)
    require(
        all(torch.equal(v, warm_start.online.state_dict()[k]) for k, v in clone.online.state_dict().items()),
        "Future weights-only transfer mismatch",
    )
    result = dict(
        blackboard_endpoints=len(last),
        full_encoder_vectors_exact=True,
        verified_draws=draws.total(),
        training_ids=len(draws),
        diagnostic_draws=0,
        verified_checkpoints=len(manifest["checkpoints"]),
        future_live_policy_weight_import=True,
        source_files=len(read(out / "source-before.json")),
        model_requests=0,
    )
    dump(out / "metrics/verification.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    with no_network():
        print(verify(load_config(parser.parse_args().config)))
