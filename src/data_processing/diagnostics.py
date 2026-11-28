"""Held-out diagnostics for shortcuts in public metadata and candidate position."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from scipy.stats import rankdata

from .common import records


def shortcut_auc(folder: Path, papers: dict, splits: dict) -> dict:
    """Fit topic/category priors on train only and measure within-task AUC elsewhere."""
    seen = defaultdict(Counter)
    scores = defaultdict(list)
    for split in sorted(splits, key=lambda x: x != "train"):
        tasks = records(folder / f"tasks/{split}_tasks.jsonl")
        annotations = {a["task_id"]: a for a in records(folder / f"annotations/{split}.jsonl")}
        for task in tasks:
            ann = annotations.get(task["task_id"], {})
            labels = ann.get("relevance_labels", {})
            ids = task["candidate_paper_ids"]
            if any(p not in labels or p not in papers for p in ids):
                continue
            truth = [labels[p] >= 2 for p in ids]
            keys = [(task["topic_id"], papers[p]["primary_category"]) for p in ids]
            if split == "train":
                for k, y in zip(keys, truth):
                    seen[k][y] += 1
            else:
                n = sum(truth)
                if 0 < n < len(ids):
                    ranks = rankdata([(seen[k][True] + 2) / (sum(seen[k].values()) + 3) for k in keys])
                    scores[split].append(
                        (sum(r for r, y in zip(ranks, truth) if y) - n * (n + 1) / 2) / (n * (len(ids) - n))
                    )
    return {k: float(mean(v)) for k, v in scores.items()}
