"""Score overlapping topic pairs; keep automatic evidence and uncertain matches explicit."""

import itertools
import re
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from .common import jsonl, save
from .embedding import encode
from .retrieval import load_papers, recall, terms


@lru_cache(maxsize=2048)
def pattern(term: str):
    words = re.findall(r"[a-z0-9]+", term.lower())
    return re.compile(r"\b" + r"[\s\-/]+".join(map(re.escape, words)) + r"(?:s|es|ing)?\b", re.I)


def hits(text: str, node: dict) -> list[str]:
    return [term for term in terms(node) if pattern(term).search(text)]


def definition(node: dict) -> str:
    return node["en"] + ". " + node["description"] + " " + ", ".join(terms(node))


def classify(cfg: dict, topics: list[dict], folder: Path, workers: int) -> tuple[dict, list[dict]]:
    """Compute cosine scores for candidate paper/query matrices; never interpret a score as a grade."""
    root = Path(cfg["output"])
    started = time.monotonic()
    recalled, perf = recall(cfg, topics, workers)
    ids = {p for legs in recalled.values() for entries in legs.values() for p, _ in entries}
    papers = load_papers(root, ids)
    nodes = [n for topic in topics for n in [topic, *topic["subtopics"]]]
    texts = {k: p["title"] + ". " + p["abstract"] for k, p in papers.items()}
    texts.update({"query:" + n["id"]: definition(n) for n in nodes})
    vectors, model = encode(cfg, texts)
    keys = sorted(papers)
    cosine = np.stack([vectors[k] for k in keys]) @ np.stack([vectors["query:" + n["id"]] for n in nodes]).T
    columns = {n["id"]: i for i, n in enumerate(nodes)}
    positions = {k: i for i, k in enumerate(keys)}
    from .parallel import lexical_jobs, score

    lexical = {
        (pid, sid): (a, f, h)
        for pid, sid, a, f, h in score(lexical_jobs(topics, recalled, papers), cfg["workers"])
    }
    weights = cfg["rank_weights"]
    results = []
    for t in topics:
        tid = t["id"]
        parent = dict(recalled[tid]["parent"])
        contextual = {}
        population = set(parent)
        for s in t["subtopics"]:
            sid = s["id"]
            contextual[sid] = {leg: dict(rows) for leg, rows in recalled[sid].items()}
            population.update(itertools.chain.from_iterable(contextual[sid].values()))
        for pid in sorted(population):
            p = papers[pid]
            if not t["years"][0] <= p["year"] <= t["years"][1] and not p["classic_exception_reason"]:
                continue
            for s in t["subtopics"]:
                sid = s["id"]
                if not s["years"][0] <= p["year"] <= s["years"][1] and not p["classic_exception_reason"]:
                    continue
                legs = contextual[sid]
                sources = [leg for leg, entries in legs.items() if pid in entries]
                anchors, evidence, title_hit = lexical[pid, sid]
                if not sources and not evidence and pid not in parent:
                    continue
                sub_cos = float(cosine[positions[pid], columns[sid]])
                top_cos = float(cosine[positions[pid], columns[tid]])
                lex = min(3, len(evidence)) + int(title_hit) + int(bool(anchors))
                bm = legs["bm25"].get(pid, 0.0)
                status = "proposed" if anchors and evidence else "uncertain"
                results.append(
                    dict(
                        paper_id=pid,
                        topic_id=tid,
                        subtopic_id=sid,
                        keyword_score=lex,
                        bm25_score=bm,
                        embedding_score=round(sub_cos, 6),
                        topic_embedding_score=round(top_cos, 6),
                        rank_score=round(
                            weights["facet_cosine"] * sub_cos
                            + weights["topic_cosine"] * top_cos
                            + weights["keyword"] * min(1, lex / 4)
                            + weights["bm25"] * bm / (10 + bm),
                            6,
                        ),
                        confidence=status,
                        classification_method="phrase+fts5-bm25+cosine",
                        model_version=model["model_version"],
                        anchor_hits=anchors,
                        facet_hits=evidence,
                        recall_sources=sources + (["parent"] if pid in parent else []),
                    )
                )
    results.sort(key=lambda r: (r["subtopic_id"], -r["rank_score"], r["paper_id"]))
    jsonl(folder / "classification.jsonl", results)
    save(
        folder / "classification_stats.json",
        dict(
            recall=perf,
            embedding=model,
            classified_pairs=len(results),
            proposed=sum(r["confidence"] == "proposed" for r in results),
            seconds=time.monotonic() - started,
        ),
    )
    return papers, results
