"""Audit the complete scratch grid and export paired estimates and learning curves."""

import argparse
import shutil
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import torch

from scripts.report_offline_ablation import csv_rows, write_csv
from src.data_processing.common import file_hash, read, records
from src.review_system.dqn import Policy
from src.review_system.offline_guard import no_network
from src.review_system.offline_training import tensors
from src.review_system.scratch_ablation import (
    archives,
    fresh_settings,
    measure,
    run_name,
    select_pool,
    settings_grid,
    weight_hash,
)


def audit(root, manifest):
    opt = manifest["config"]
    first, second, history, data, diag, hashes = archives(opt)
    assert hashes == manifest["source_hashes"]
    identity = read(Path(first["offline_training"]["output"]) / "config_snapshot.json")
    initials = {}
    draws = defaultdict(set)
    seeds = []
    curves = defaultdict(list)
    expected = settings_grid(opt)
    assert len(set(manifest["runs"])) == len(expected)
    val_steps = []
    if opt.get("source_stratified"):
        v4 = Path("runs/validation-v4")
        source_hashes = read(Path("runs/offline-ablation-grid/manifest.json"))["source_hashes"]
        for t in read(v4 / "task_selection.json")["tasks"]:
            path = v4 / "dqn" / t["task_id"] / "steps.jsonl"
            assert file_hash(path) == source_hashes[str(path)]
            val_steps.extend(records(path))
        assert len(val_steps) == 92 and not {r["task_id"] for r in val_steps} & {
            r["task_id"] for r in data + diag
        }
    for retention, cap, sync, seed in expected:
        path = root / run_name(retention, cap, sync, seed)
        assert path.name in manifest["runs"]
        r = read(path / "result.json")
        assert (r["capacity"], r["sync"], r["seed"]) == (cap, sync, seed) and r["blocked_requests"] == r[
            "model_api_calls"
        ] == 0
        assert r.get("retention", "fifo") == retention
        p = Policy(fresh_settings(first, seed, cap, sync, "cpu"), identity)
        h = weight_hash(p.online)
        assert h == r["initial_weights"] and initials.setdefault(seed, h) == h
        d = tensors(diag, p)
        log = csv_rows(path / "training.csv")
        checks = csv_rows(path / "diagnostics.csv")
        assert [int(x["update"]) for x in log] == list(range(1, 2501))
        assert [int(x["update"]) for x in checks] == list(range(0, 2501, 25))
        assert [int(x["update"]) for x in log if int(x["sync"])] == list(range(sync, 2501, sync))
        for k, v in measure(p, d).items():
            assert np.isclose(v, float(checks[0][k]))
        for src, end, info in zip((history, data), (2000, 2500), r["stages"], strict=True):
            ck = torch.load(path / f"update-{end}.pt", weights_only=True, map_location="cpu")
            stage_steps = 2000 if end == 2000 else 500
            assert ck["progress"]["gradient_updates"] == end and ck["steps"] == 0 and ck["replay"] == []
            assert ck["features"] == p.names and ck["actions"] == p.actions
            adam = ck["optimizer"]
            assert all(v["step"].item() == stage_steps for v in adam["state"].values())
            assert adam["param_groups"][0]["lr"] == (0.0005 if end == 2000 else 0.0002)
            assert all(torch.equal(v, ck["target"][k]) for k, v in ck["online"].items())
            p.online.load_state_dict(ck["online"])
            p.target.load_state_dict(ck["target"])
            assert h != weight_hash(p.online) == info["weights"]
            assert info["distinct_sampled"] == info["pool"] == min(len(src), cap)
            pool = select_pool(src, retention, cap, seed)
            assert info["new_rows"] == sum(row["data_source"] == "real-collection-v3" for row in pool)
            assert info["tasks"] == len({row["task_id"] for row in pool})
            draws[cap, seed, end].add(info["draw_hash"])
            for k, v in measure(p, d).items():
                assert np.isclose(v, float(checks[end // 25][k]))
        assert np.isfinite([[float(x["loss"]), float(x["grad_norm"])] for x in log]).all()
        for i, row in enumerate(checks):
            loss = np.mean([float(x["loss"]) for x in log[25 * (i - 1) : 25 * i]]) if i else None
            curves[retention, cap, sync, 25 * i].append((float(row["bellman_mae"]), loss))
        vals = [float(x["bellman_mae"]) for x in checks]
        extra = {}
        if val_steps:
            with torch.inference_mode():
                states = torch.tensor([row["state"] for row in val_steps], dtype=torch.float32)
                masks = torch.tensor([row["action_mask"] for row in val_steps], dtype=torch.bool)
                greedy = p.online(states).masked_fill(~masks, -torch.inf).argmax(1)
                assert masks.gather(1, greedy[:, None]).all()
                extra["changed_v4"] = sum(
                    a != row["action"] for a, row in zip(greedy.tolist(), val_steps, strict=True)
                ) / len(val_steps)
        seeds.append(
            dict(
                retention=retention,
                capacity=cap,
                stage1_tasks=r["stages"][0]["tasks"],
                stage2_tasks=r["stages"][1]["tasks"],
                stage2_new_rows=r["stages"][1]["new_rows"],
                **extra,
                sync=sync,
                seed=seed,
                stage1_mae=vals[80],
                final_mae=vals[-1],
                time_average=np.trapezoid(vals, dx=25) / 2500,
                terminal_mae=float(checks[-1]["terminal_mae"]),
                q_max=float(checks[-1]["q_max"]),
                strong_fraction=float(checks[-1]["strong_fraction"]),
                last50_loss=np.mean([float(x["loss"]) for x in log[-50:]]),
                init_hash=h,
                final_checkpoint_sha256=file_hash(path / "update-2500.pt"),
            )
        )
    assert len(set(initials.values())) == 5 and all(len(v) == 1 for v in draws.values())
    return seeds, curves


def draw(out, rows, best):
    def series(cap, sync, retention="fifo"):
        return [r for r in rows if r["capacity"] == cap and r["sync"] == sync and r["retention"] == retention]

    caps = sorted({r["capacity"] for r in rows})
    syncs = sorted({r["sync"] for r in rows})
    fig, axes = plt.subplots(
        2, len(caps), figsize=(4 * len(caps), 7), sharex=True, sharey="row", layout="constrained"
    )
    for col, cap in enumerate(caps):
        axes[0, col].set_title(f"FIFO {cap}" if cap < 10000 else "Full replay (784 → 982)")
        for sync in syncs:
            ss = series(cap, sync)
            for ax, key, sd in [
                (axes[0, col], "bellman_mae", "bellman_sd"),
                (axes[1, col], "loss", "loss_sd"),
            ]:
                rs = [r for r in ss if r[key] is not None]
                x = [r["update"] for r in rs]
                y = np.array([r[key] for r in rs])
                err = np.array([r[sd] for r in rs])
                ax.plot(x, y, label=f"Sync {sync}", lw=1.6)
                ax.fill_between(x, np.maximum(y - err, y * 0.01), y + err, alpha=0.09)
                if len(caps) > 3:
                    ax.set_yscale("log")
        for ax in axes[:, col]:
            ax.axvline(2000, color="grey", ls="--", lw=1)
            ax.grid(alpha=0.2)
        axes[1, col].set_xlabel("Gradient updates")
    axes[0, 0].legend(fontsize=8)
    axes[0, 0].set_ylabel("Held-out Bellman MAE")
    axes[1, 0].set_ylabel("Training Huber loss (25-update mean)")
    fig.savefig(out / "learning-curves.png", dpi=170)
    plt.close(fig)
    ss = series(best["capacity"], best["sync"], best["retention"])[1:]
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    ax.plot([r["update"] for r in ss], [r["loss"] for r in ss], lw=2, color="#20619a")
    ax.set(
        title=f"Training loss from scratch · {best['retention']} {best['capacity']} / sync {best['sync']}",
        xlabel="Gradient updates",
        ylabel="Huber loss (25-update mean, five seeds)",
    )
    ax.grid(alpha=0.2)
    fig.savefig(out / "single-loss.png", dpi=175)
    plt.close(fig)


def report(root, out):
    m = read(root / "manifest.json")
    seeds, curves = audit(root, m)
    rows = [
        dict(
            retention=ret,
            capacity=c,
            sync=s,
            update=i,
            bellman_mae=np.mean([x[0] for x in vs]),
            bellman_sd=np.std([x[0] for x in vs], ddof=1),
            loss=np.mean([x[1] for x in vs]) if i else None,
            loss_sd=np.std([x[1] for x in vs], ddof=1) if i else None,
        )
        for (ret, c, s, i), vs in sorted(curves.items())
    ]
    groups = []
    baseline = {r["seed"]: r["final_mae"] for r in seeds if r["capacity"] == 10000 and r["sync"] == 500}
    for ret, c, s in sorted({(r["retention"], r["capacity"], r["sync"]) for r in seeds}):
        rs = [r for r in seeds if (r["retention"], r["capacity"], r["sync"]) == (ret, c, s)]
        delta = [r["final_mae"] - baseline[r["seed"]] for r in rs]
        groups.append(
            dict(
                retention=ret,
                capacity=c,
                **{
                    k: np.mean([r[k] for r in rs])
                    for k in ("stage1_tasks", "stage2_tasks", "stage2_new_rows", "changed_v4")
                    if k in rs[0]
                },
                sync=s,
                **{
                    k: np.mean([r[k] for r in rs])
                    for k in [
                        "stage1_mae",
                        "final_mae",
                        "time_average",
                        "terminal_mae",
                        "q_max",
                        "strong_fraction",
                        "last50_loss",
                    ]
                },
                final_sd=np.std([r["final_mae"] for r in rs], ddof=1),
                paired_delta=np.mean(delta),
                min_delta=min(delta),
                max_delta=max(delta),
                lower_than_reference=sum(v < 0 for v in delta),
            )
        )
    out.mkdir(exist_ok=True, parents=True)
    for name, data in [("per-seed", seeds), ("summary", groups), ("curves", rows)]:
        write_csv(out / (name + ".csv"), data)
    shutil.copyfile(root / "manifest.json", out / "manifest.json")
    if m["config"].get("source_stratified"):
        historical = csv_rows(Path("reports/offline-ablation-grid/summary.csv"))
        warm = {(r["retention"], int(r["pool"]), int(r["sync"])): r for r in historical}
        assert len(warm) == len(groups) == 39
        comparison = []
        for g in groups:
            cap = min(g["capacity"], 982)
            ref = warm[g["retention"], cap, g["sync"]]
            comparison.append(
                dict(
                    retention=g["retention"],
                    pool=cap,
                    sync=g["sync"],
                    scratch_final_mae=g["final_mae"],
                    warm_final_mae=ref["bellman_mae"],
                    scratch_full_curve_mae=g["time_average"],
                    warm_last_500_curve_mae=ref["bellman_auc"],
                )
            )
        write_csv(out / "protocol-comparison.csv", comparison)
        caps = m["config"]["capacities"]
        intervals = m["config"]["sync_intervals"]
        cells = {(g["capacity"], g["sync"]): g for g in groups if g["retention"] == "fifo"}
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), layout="constrained")
        for ax, key, title in zip(
            axes,
            ["final_mae", "time_average"],
            ["Final held-out Bellman MAE", "Time-average held-out Bellman MAE"],
            strict=True,
        ):
            values = np.array([[cells[c, s][key] for s in intervals] for c in caps])
            im = ax.imshow(values, cmap="viridis_r", aspect="auto")
            for (i, j), v in np.ndenumerate(values):
                ax.text(
                    j,
                    i,
                    f"{v:.3f}",
                    ha="center",
                    va="center",
                    color="white" if im.norm(v) > 0.45 else "black",
                )
            ax.set(
                title=title,
                xticks=range(len(intervals)),
                xticklabels=intervals,
                yticks=range(len(caps)),
                yticklabels=[str(c) if c < 10000 else "Full" for c in caps],
                xlabel="Target sync interval",
                ylabel="FIFO capacity",
            )
        fig.savefig(out / "grid.png", dpi=170)
        plt.close(fig)
    draw(out, rows, min(groups, key=lambda r: r["final_mae"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=Path("runs/from-scratch-ablation"))
    parser.add_argument("--out", type=Path, default=Path("reports/from-scratch-ablation"))
    args = parser.parse_args()
    torch.set_num_threads(1)
    with no_network():
        report(args.run, args.out)
