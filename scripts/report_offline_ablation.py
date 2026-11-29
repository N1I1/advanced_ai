"""Render portable summaries of a completed ablation; reads local CSVs only."""

import argparse
import csv
import shutil
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.data_processing.common import read

GROUPS = {
    "reference": "Full / 500",
    "small": "FIFO 256 / 500",
    "fast": "Full / 100",
    "small_fast": "FIFO 256 / 100",
    "small_mixed": "Mixed 256 / 500",
}


def csv_rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export(root, out):
    manifest = read(root / "manifest.json")
    seeds = manifest["config"]["seeds"]
    out.mkdir(parents=True, exist_ok=True)
    results = csv_rows(root / "results.csv")
    if {(r["group"], int(r["seed"])) for r in results} != {(g, s) for g in GROUPS for s in seeds}:
        raise ValueError("Incomplete group/seed results")

    def keyed(rows):
        return {
            (g, s): [r for r in rows if (r["group"], int(r["seed"])) == (g, s)] for g in GROUPS for s in seeds
        }

    diagnostics = keyed(csv_rows(root / "diagnostics.csv"))
    training = keyed(csv_rows(root / "training.csv"))
    choices = keyed(csv_rows(root / "archived-decisions.csv"))
    per_seed = {}
    for r in results:
        key = r["group"], int(r["seed"])
        c = choices[key]
        same = [x for x in c if x["recorded"] == x["greedy"]]
        counts = Counter(x["recorded_mismatch"] for x in same)
        baseline = choices["reference", key[1]]
        if [(x["task_id"], x["step"]) for x in c] != [(x["task_id"], x["step"]) for x in baseline]:
            raise ValueError("Reference and treatment are not paired on the same states")
        if any(x["legal"] != "1" for x in c) or len(c) != manifest["archived_v4_steps"]:
            raise ValueError("Invalid policy decision audit")
        ds = diagnostics[key]
        initial = float(ds[0]["bellman_mae"])
        improved = [int(x["update"]) for x in ds if float(x["bellman_mae"]) <= 0.9 * initial]
        per_seed[key] = dict(
            **r,
            same_action=len(same),
            same_known_mismatch=counts["True"],
            same_known_non_mismatch=counts["False"],
            same_unknown=counts[""],
            changed_vs_paired_reference=sum(
                x["greedy"] != y["greedy"] for x, y in zip(c, baseline, strict=True)
            )
            / len(c),
            first_10pct_improvement=min(improved, default=None),
        )
    write_csv(out / "per-seed.csv", list(per_seed.values()))
    pairs = []
    metrics = ["bellman_mae", "bellman_auc", "last50_loss", "strong_fraction", "changed_v4", "q_max"]
    for label, a, b in [
        ("FIFO capacity at sync 500", "small", "reference"),
        ("FIFO capacity at sync 100", "small_fast", "fast"),
        ("sync interval with full pool", "fast", "reference"),
        ("sync interval with FIFO 256", "small_fast", "small"),
        ("source-matched capacity at sync 500", "small_mixed", "reference"),
        ("FIFO vs mixed at 256", "small", "small_mixed"),
        ("factor interaction", "small_fast", "small"),
    ]:
        for k in metrics:
            delta = np.array([float(per_seed[a, s][k]) - float(per_seed[b, s][k]) for s in seeds])
            if label == "factor interaction":
                delta -= [float(per_seed["fast", s][k]) - float(per_seed["reference", s][k]) for s in seeds]
            pairs.append(
                dict(
                    contrast=label,
                    metric=k,
                    mean=delta.mean(),
                    sd=delta.std(ddof=1),
                    min=delta.min(),
                    max=delta.max(),
                    positive_n=int((delta > 0).sum()),
                    seeds=len(seeds),
                )
            )
    write_csv(out / "paired-effects.csv", pairs)
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.6), constrained_layout=True)
    panels = [
        (training, "loss", "Mini-batch Huber loss (25-update mean)"),
        (diagnostics, "bellman_mae", "Held-out Bellman MAE (online bootstrap)"),
        (diagnostics, "td_mae", "Held-out TD MAE (training target)"),
        (diagnostics, "q_max", "Maximum legal Q on held-out states"),
    ]
    for ax, (data, field, title) in zip(axes.flat, panels, strict=True):
        for group, label in GROUPS.items():
            series = np.array([[float(r[field]) for r in data[group, s]] for s in seeds])
            x = [int(r["update"]) for r in data[group, seeds[0]]]
            if field == "loss":
                series = series.reshape(len(seeds), -1, 25).mean(axis=2)
                x = x[24::25]
            mean, sd = series.mean(axis=0), series.std(axis=0, ddof=1)
            ax.plot(x, mean, label=label)
            ax.fill_between(x, mean - sd, mean + sd, alpha=0.08)
        ax.set(title=title, xlabel="Gradient updates")
        ax.grid(alpha=0.22)
    axes[0, 0].legend(fontsize=8)
    fig.savefig(out / "learning-curves.png", dpi=160)
    plt.close(fig)
    for name in ["training.csv", "diagnostics.csv", "archived-decisions.csv"]:
        with (root / name).open() as source, (out / name).open("w") as dest:
            shutil.copyfileobj(source, dest)
    shutil.copyfile(root / "manifest.json", out / "manifest.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, default=Path("runs/offline-ablation-v5"))
    p.add_argument("--out", type=Path, default=Path("reports/offline-ablation-v5"))
    args = p.parse_args()
    export(args.run, args.out)
