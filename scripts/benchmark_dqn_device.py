"""Benchmark identical optimizer updates from recorded training transitions without API calls."""

import argparse
import copy
import json
import platform
import statistics
from pathlib import Path

import torch

from src.review_system.dqn import Policy
from src.review_system.environment import entries
from src.review_system.provider import dump


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--updates", type=int, default=50)
    p.add_argument("--transitions", type=int, help="Use only the first N measured transitions")
    args = p.parse_args()
    manifest = json.loads((args.run / "manifest.json").read_text())
    rows = [r for r in entries(args.run / "steps.jsonl") if r["reward"] is not None]
    if args.transitions is not None:
        if args.transitions < 2:
            raise ValueError("Need at least two transitions")
        rows = rows[: args.transitions]
    if args.updates < 1:
        raise ValueError("Need at least one timed update")
    if len(rows) < 2 or manifest["split"] != "train":
        raise ValueError("Need at least two real training transitions")
    bench = {
        "source": str(args.run),
        "sample_count": len(rows),
        "updates": args.updates,
        "platform": platform.platform(),
        "torch": str(torch.__version__),
        "devices": {},
    }
    for device in (
        ["cpu"]
        + (["mps"] if torch.backends.mps.is_available() else [])
        + (["cuda"] if torch.cuda.is_available() else [])
    ):
        cfg = copy.deepcopy(manifest["config"])
        cfg["dqn"].update(device=device, warmup=2, batch=min(len(rows), cfg["dqn"]["batch"]))
        policy = Policy(cfg, manifest)
        # Prime kernels and replay separately; timing includes batch creation, clipping and synchronization.
        for i, row in enumerate(rows):
            policy.observe(row, i + 1)
        times = [
            policy.observe(rows[i % len(rows)], len(rows) + i + 1)["train_seconds"]
            for i in range(args.updates)
        ]
        bench["devices"][device] = {
            "batch": cfg["dqn"]["batch"],
            "median_ms": statistics.median(times) * 1000,
            "elapsed_s": sum(times),
            "updates_per_second": len(times) / sum(times),
        }
    dump(args.run / "device_benchmark.json", bench)


if __name__ == "__main__":
    main()
