"""Group near duplicates, select a balanced experiment pool, then split before task generation."""

import math
import random
import re
import zlib
from collections import defaultdict
from pathlib import Path

from .common import jsonl
from .relevance import evidence


def year_bin(year: int) -> str:
    return "early" if year < 2020 else "2020-22" if year <= 2022 else "2023-24" if year <= 2024 else "2025"


def groups(papers: dict, threshold: float) -> dict:
    """Exact prefix-filter Jaccard join on hashed word 5-shingles, plus DOI and canonical title."""
    parents = {k: k for k in papers}

    def root(k):
        while parents[k] != k:
            parents[k] = parents[parents[k]]
            k = parents[k]
        return k

    def join(a, b):
        a, b = sorted([root(a), root(b)])
        parents[b] = a

    identifiers = {}
    signatures = {}
    postings = defaultdict(list)
    for pid in sorted(papers):
        p = papers[pid]
        title = " ".join(re.findall(r"\w+", p["title"].casefold()))
        doi = re.sub(r"^(?:https?://(?:dx\.)?doi.org/|doi:\s*)", "", (p["doi"] or "").casefold().strip())
        for key in [("doi", doi), ("title", title)]:
            if key[1]:
                join(pid, identifiers.setdefault(key, pid))
        words = re.findall(r"\w+", p["abstract"].casefold())
        shingles = {zlib.crc32(" ".join(words[i : i + 5]).encode()) for i in range(max(1, len(words) - 4))}
        prefix = sorted(shingles)[: len(shingles) - math.ceil(threshold * len(shingles)) + 1]
        for other in {other for s in prefix for other in postings[s]}:
            prev = signatures[other]
            if min(len(prev), len(shingles)) >= threshold * max(len(prev), len(shingles)):
                overlap = len(prev & shingles)
                if overlap >= threshold * (len(prev) + len(shingles) - overlap):
                    join(pid, other)
        for s in prefix:
            postings[s].append(pid)
        signatures[pid] = shingles
    return {pid: root(pid) for pid in papers}


def apportioned(n: int, weights: dict) -> dict:
    total = sum(weights.values())
    shares = {k: n * v / total for k, v in weights.items()}
    counts = {k: math.floor(x) for k, x in shares.items()}
    for k in sorted(shares, key=lambda k: -(shares[k] - counts[k]))[: n - sum(counts.values())]:
        counts[k] += 1
    return counts


def make_pool(cfg: dict, papers: dict, rows: list, folder: Path, size: int) -> list:
    """Round-robin across facets, balancing year deficits and capping surveys. One paper per group."""
    group = groups(papers, cfg["near_duplicate_jaccard"])
    jsonl(folder / "duplicate_groups.jsonl", (dict(paper_id=k, group_id=v) for k, v in sorted(group.items())))
    buckets = defaultdict(lambda: defaultdict(list))
    labels = defaultdict(list)
    evidence_kinds = defaultdict(set)
    for r in rows:
        p = papers[r["paper_id"]]
        if r["confidence"] == "proposed":
            labels[p["paper_id"]].append(r["subtopic_id"])
        kinds = evidence(p, r)
        if kinds:
            evidence_kinds[p["paper_id"]].update((r["subtopic_id"], k) for k in kinds)
            buckets[r["subtopic_id"]][year_bin(p["year"])].append(p["paper_id"])
    # Each queue retains fused ranking, with high-ranked papers at the end.
    for bins in buckets.values():
        for ids in bins.values():
            ids.reverse()
    chosen = {}
    seen = set()
    years = defaultdict(int)
    by_facet = defaultdict(list)
    surveys = 0
    while len(chosen) < size:
        before = len(chosen)
        for sid, bins in sorted(buckets.items()):
            order = sorted(bins, key=lambda y: years[y] - cfg["year_weights"][y] * (len(chosen) + 1))
            added = False
            for y in order:
                while bins[y]:
                    pid = bins[y].pop()
                    p = papers[pid]
                    if group[pid] in seen or (p["is_survey"] and surveys + 1 > cfg["survey_fraction"] * size):
                        continue
                    chosen[pid] = p | dict(
                        duplicate_group=group[pid],
                        sampling_subtopic=sid,
                        topic_labels=sorted(set(labels[pid])),
                    )
                    by_facet[sid].append(pid)
                    years[y] += 1
                    surveys += int(p["is_survey"])
                    seen.add(group[pid])
                    added = True
                    break
                if added:
                    break
            if len(chosen) == size:
                break
        if len(chosen) == before:
            break
    rng = random.Random(cfg["seed"])
    # Keep enough evidence for at least one task for rare facets. The partition is
    # frozen before instructions are selected. Common facets retain random order.
    from collections import Counter

    support = Counter(key for pid in chosen if not chosen[pid]["is_survey"] for key in evidence_kinds[pid])
    minimum = min(v[0] for v in cfg["difficulty"].values())
    scarce = {key for key, n in support.items() if minimum <= n <= 2 * minimum}
    for sid, ids in sorted(by_facet.items()):
        rng.shuffle(ids)
        if "train" in cfg["splits"]:
            ids.sort(
                key=lambda pid: (
                    -sum(
                        1 / support[key]
                        for key in sorted(evidence_kinds[pid] & scarce)
                        if not chosen[pid]["is_survey"]
                    )
                )
            )
        offsets = 0
        for split, n in sorted(
            apportioned(len(ids), cfg["splits"]).items(), key=lambda pair: pair[0] != "train"
        ):
            for pid in ids[offsets : offsets + n]:
                chosen[pid]["split"] = split
            offsets += n
    selected = [chosen[k] for k in sorted(chosen)]
    jsonl(folder / "processed/papers.jsonl", selected)
    return selected
