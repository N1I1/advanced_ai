"""Verify and compare the expanded offline ablation with the compatible archived controls."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import torch

from scripts.report_offline_ablation import csv_rows, write_csv
from src.data_processing.common import file_hash, read, records
from src.review_system.dqn import network
from src.review_system.provider import dump

POOLS = [128, 256, 512, 768, 982]
INTERVALS = [1, 10, 25, 50, 100, 250, 500]
SEEDS = list(range(42, 47))
METRICS = ("bellman_mae", "bellman_auc", "last50_loss", "q_max", "strong_fraction", "changed_v4")
DEFAULT_OUT = Path("reports/offline-ablation-grid")


def by_run(path):
    rows = defaultdict(list)
    for row in csv_rows(path):
        rows[row["group"], int(row["seed"])].append(row)
    return rows


def verify_sources(old, new):
    """Reject mixing runs that differ in training protocol, software or frozen archives."""
    for field in (
        "source_hashes",
        "effective_training",
        "dqn",
        "device",
        "pytorch",
        "training_rows",
        "diagnostic_rows",
        "archived_v4_steps",
    ):
        if old[field] != new[field]:
            raise ValueError(f"Incompatible manifests: {field}")
    for cfg in [old["config"], new["config"]]:
        if cfg["seeds"] != SEEDS or cfg["diagnostic_interval"] != 25:
            raise ValueError("Seed or diagnostic schedule mismatch")
    if any(file_hash(Path(p)) != sha for p, sha in new["source_hashes"].items()):
        raise ValueError("Historical inputs changed")


def checked_results(root, manifest):
    (history,) = [Path(path) for path in manifest["source_hashes"] if Path(path).name == "transitions.jsonl"]
    terminal = [r for r in records(history) if r["subset"] == "diagnostic" and r["done"]]
    if len(terminal) != 13:
        raise ValueError("Unexpected number of held-out terminal transitions")
    states = torch.tensor([r["state"] for r in terminal], dtype=torch.float32)
    actions = torch.tensor([r["action"] for r in terminal])
    rewards = torch.tensor([r["new_reward"] for r in terminal], dtype=torch.float32)
    data = [by_run(root / (n + ".csv")) for n in ("results", "training", "diagnostics", "archived-decisions")]
    expected = {(g, s) for g in manifest["config"]["groups"] for s in SEEDS}
    if any(set(d) != expected for d in data) or manifest["model_requests"] or manifest["blocked_requests"]:
        raise ValueError("Missing runs or unexpected network activity")
    for name, seed in sorted(expected):
        g = manifest["config"]["groups"][name]
        if g["retention"] != "fifo" and g["sync"] != 100:
            continue  # Original V5 supplemental 256/500 stays in its own report.
        final, train, diag, decisions = (d[name, seed] for d in data)
        (r,) = final
        path = root / "checkpoints" / f"{name}-{seed}.pt"
        if file_hash(path) != manifest["checkpoints"][path.name]:
            raise ValueError(f"Checkpoint digest mismatch: {path}")
        ck = torch.load(path, map_location="cpu", weights_only=True)
        with torch.inference_mode():
            net = network(len(ck["features"]), manifest["dqn"]["hidden"], len(ck["actions"]))
            net.load_state_dict(ck["online"])
            terminal_mae = (net(states).gather(1, actions[:, None]).flatten() - rewards).abs().mean().item()
            if not np.isfinite(terminal_mae):
                raise ValueError("Nonfinite terminal prediction")
        if (
            ck["progress"] != dict(gradient_updates=500, new_environment_steps=0, seed=seed, group=g)
            or any(v["step"].item() != 500 for v in ck["optimizer"]["state"].values())
            or any(not torch.equal(v, ck["target"][k]) for k, v in ck["online"].items())
        ):
            raise ValueError(f"Checkpoint counter/last sync mismatch: {path}")
        sync = g["sync"]
        if (
            [int(x["update"]) for x in train] != list(range(1, 501))
            or [int(x["update"]) for x in train if int(x["sync"])] != list(range(sync, 501, sync))
            or [int(x["update"]) for x in diag] != list(range(0, 501, 25))
            or len(decisions) != 92
            or any(x["legal"] != "1" for x in decisions)
            or int(r["draws"]) != 32000
            or int(r["pool"]) != int(r["distinct_sampled"])
            or not np.isclose(float(r["last50_loss"]), np.mean([float(x["loss"]) for x in train[-50:]]))
            or float(r["bellman_mae"]) != float(diag[-1]["bellman_mae"])
            or not all(np.isfinite(float(r[k])) for k in METRICS)
        ):
            raise ValueError(f"Invalid measurements: {path}")
        pool = min(982, g["capacity"])
        if pool != int(r["pool"]):
            raise ValueError("Effective pool mismatch")
        improved = [
            int(x["update"]) for x in diag if float(x["bellman_mae"]) <= 0.9 * float(diag[0]["bellman_mae"])
        ]
        for d in diag:
            i = int(d["update"])
            d["loss_25"] = np.mean([float(x["loss"]) for x in train[i - 25 : i]]) if i else None
        yield (
            dict(
                archive=root.name,
                checkpoint=str(path),
                pool=pool,
                retention=g["retention"],
                sync=sync,
                seed=seed,
                tasks=int(r["tasks"]),
                v3_rows=int(r["v3"]),
                first_10pct=min(improved, default=None),
                terminal_mae=terminal_mae,
                **{k: float(r[k]) for k in METRICS},
            ),
            diag,
        )


def draw(out, summary, curves):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4), layout="constrained")
    fifo = {(r["pool"], r["sync"]): r for r in summary if r["retention"] == "fifo"}
    for ax, metric, title in zip(
        axes, ("bellman_mae", "q_max"), ("Held-out Bellman MAE", "Maximum legal Q"), strict=True
    ):
        values = np.array([[fifo[n, s][metric] for s in INTERVALS] for n in POOLS])
        im = ax.imshow(values, aspect="auto", cmap="viridis", vmax=np.percentile(values, 95))
        for (i, j), v in np.ndenumerate(values):
            ax.text(
                j,
                i,
                f"{v:.3f}" if metric == "bellman_mae" else f"{v:.2f}",
                ha="center",
                va="center",
                color="black" if im.norm(v) > 0.55 else "white",
            )
        ax.set(
            xticks=range(len(INTERVALS)),
            xticklabels=INTERVALS,
            yticks=range(len(POOLS)),
            yticklabels=POOLS,
            xlabel="Target sync interval (gradient updates)",
            ylabel="Effective FIFO capacity",
            title=title + " (color capped at P95)",
        )
    fig.savefig(out / "grid.png", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), layout="constrained")
    for (ax, loss_ax), groups, title in [
        (axes[:, 0], [(982, s, f"Sync {s}") for s in INTERVALS], "Fixed full replay (982)"),
        (axes[:, 1], [(n, 100, f"Pool {n}") for n in POOLS], "Fixed sync interval (100)"),
    ]:
        for n, s, label in groups:
            pts = [r for r in curves if r["pool"] == n and r["sync"] == s and r["retention"] == "fifo"]
            x = [r["update"] for r in pts]
            mean = np.array([r["bellman_mae"] for r in pts])
            sd = np.array([r["sd"] for r in pts])
            ax.plot(x, mean, label=label)
            ax.fill_between(x, mean - sd, mean + sd, alpha=0.09)
            loss_ax.plot(x[1:], [r["loss_25"] for r in pts[1:]], label=label)
        ax.set(title=title, xlabel="Gradient updates", ylabel="Held-out Bellman MAE")
        ax.legend(fontsize=8, ncol=2)
        ax.grid(alpha=0.2)
        loss_ax.set(xlabel="Gradient updates", ylabel="Training Huber loss (25-update mean)")
        loss_ax.grid(alpha=0.2)
    fig.savefig(out / "curves.png", dpi=170)
    plt.close(fig)


def export(old_root, new_root, out):
    roots = [old_root, new_root]
    manifests = [read(p / "manifest.json") for p in roots]
    verify_sources(*manifests)
    results = []
    curves = defaultdict(list)
    losses = defaultdict(list)
    for root, manifest in zip(roots, manifests, strict=True):
        for r, diag in checked_results(root, manifest):
            results.append(r)
            for d in diag:
                cell = r["retention"], r["pool"], r["sync"], int(d["update"])
                curves[cell].append(float(d["bellman_mae"]))
                if d["loss_25"] is not None:
                    losses[cell].append(d["loss_25"])
    expected = {("fifo", n, s) for n in POOLS for s in INTERVALS}
    expected.update(("source_stratified", n, 100) for n in POOLS[:-1])
    counts = Counter((r["retention"], r["pool"], r["sync"], r["seed"]) for r in results)
    if counts != Counter((*k, s) for k in expected for s in SEEDS):
        raise ValueError("Incomplete or duplicate cells")
    baseline = {r["seed"]: r for r in results if (r["pool"], r["sync"]) == (982, 500)}
    summary = []
    for ret, n, s in sorted(expected):
        rs = [r for r in results if (r["retention"], r["pool"], r["sync"]) == (ret, n, s)]
        delta = [r["bellman_mae"] - baseline[r["seed"]]["bellman_mae"] for r in rs]
        hit = [r["first_10pct"] for r in rs if r["first_10pct"] is not None]
        summary.append(
            dict(
                retention=ret,
                pool=n,
                sync=s,
                seeds=len(rs),
                v3_rows=rs[0]["v3_rows"],
                tasks_mean=np.mean([r["tasks"] for r in rs]),
                **{k: np.mean([r[k] for r in rs]) for k in (*METRICS, "terminal_mae")},
                bellman_sd=np.std([r["bellman_mae"] for r in rs], ddof=1),
                paired_delta_mean=np.mean(delta),
                paired_delta_min=min(delta),
                paired_delta_max=max(delta),
                improved_seeds=sum(v < 0 for v in delta),
                hits_10pct=len(hit),
                median_first_hit=np.median(hit) if hit else None,
            )
        )
    curve_rows = [
        dict(
            retention=ret,
            pool=n,
            sync=s,
            update=i,
            bellman_mae=np.mean(v),
            sd=np.std(v, ddof=1),
            loss_25=np.mean(losses[ret, n, s, i]) if i else None,
        )
        for (ret, n, s, i), v in sorted(curves.items())
    ]
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in [("per-seed", results), ("summary", summary), ("learning-curves", curve_rows)]:
        write_csv(out / (name + ".csv"), rows)
    draw(out, summary, curve_rows)
    dump(
        out / "manifest.json",
        dict(
            archives=[
                dict(
                    run=str(p),
                    manifest_hash=file_hash(p / "manifest.json"),
                    commit=m["code_commit"],
                    runs_in_grid=sum(r["archive"] == p.name for r in results),
                    archive_training_seconds=m["wall_seconds"],
                    metrics_hashes={f.name: file_hash(f) for f in p.glob("*.csv")},
                )
                for p, m in zip(roots, manifests, strict=True)
            ],
            training_rows=982,
            diagnostic_rows=165,
            archived_states=92,
            model_api_calls=0,
            group_seed_runs=len(results),
            device=manifests[1]["device"],
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, default=Path("runs/offline-ablation-v5"))
    parser.add_argument("--new", type=Path, default=Path("runs/offline-ablation-grid"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = parser.parse_args()
    export(a.prior, a.new, a.out)
