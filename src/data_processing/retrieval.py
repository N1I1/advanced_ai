"""Shared SQLite FTS5 recall and bounded parallel readers. Each worker owns a read-only connection."""

import concurrent.futures as futures
import json
import os
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

import psutil

from .common import digest, file_hash, read, save


def terms(node: dict) -> list[str]:
    return node["keywords"] + node["aliases"]


def phrase_query(words: list[str]) -> str:
    return "(" + " OR ".join('"' + w.replace('"', '""') + '"' for w in words) + ")"


def jobs(topics: list[dict]) -> list[tuple]:
    queries = []
    for t in topics:
        anchor = phrase_query(terms(t))
        queries.append((t["id"], "parent", anchor, t["years"]))
        for s in t["subtopics"]:
            signals = phrase_query(terms(s))
            queries.extend(
                [
                    (s["id"], "bm25", f"{anchor} AND {signals}", s["years"]),
                    (s["id"], "keyword", f"title : {signals}", s["years"]),
                ]
            )
    return queries


def recall(cfg: dict, topics: list[dict], workers: int, cache: bool = True) -> tuple[dict, dict]:
    """Union literal title phrase hits, contextual BM25 and parent-level recall."""
    root = Path(cfg["output"])
    queries = jobs(topics)
    cap = cfg["recall_per_subtopic"]
    weights = cfg["bm25_column_weights"]
    stamp = digest(
        [
            read(root / "ingestion.json")["signature"],
            queries,
            cap,
            cfg.get("recall_expanded_topics"),
            cfg.get("recall_limit_extended"),
            weights,
            file_hash(Path(__file__)),
        ]
    )
    folder = root / "cache" / "recall" / stamp

    def execute(job):
        sid, source, q, years = job
        path = folder / f"{sid}-{source}.json"
        if cache and path.exists():
            return read(path)
        conn = sqlite3.connect(f"file:{root / 'corpus.sqlite'}?mode=ro", uri=True)
        try:
            extra = sorted(cfg.get("classic_exceptions", {}))
            year_sql = "p.year BETWEEN ? AND ?"
            if extra:
                year_sql += " OR p.paper_id IN (" + ",".join("?" for _ in extra) + ")"
            result = conn.execute(
                f"""
                SELECT p.paper_id,-bm25(search,?,?) AS score
                FROM search JOIN papers p ON p.rowid=search.rowid
                WHERE search MATCH ? AND ({year_sql})
                ORDER BY score DESC,p.paper_id LIMIT ?""",
                (
                    *weights,
                    q,
                    *years,
                    *extra,
                    cfg["recall_limit_extended"]
                    if sid.split(".")[0] in cfg.get("recall_expanded_topics", [])
                    else cap,
                ),
            ).fetchall()
        finally:
            conn.close()
        if cache:
            save(path, result)
        return result

    started = time.perf_counter()
    cpu = time.process_time()
    process = psutil.Process()
    memory = [process.memory_info().rss]
    stop = threading.Event()

    def monitor():
        while not stop.wait(0.025):
            memory[0] = max(memory[0], process.memory_info().rss)

    observer = threading.Thread(target=monitor)
    observer.start()
    output = defaultdict(dict)
    try:
        with futures.ThreadPoolExecutor(max_workers=workers) as pool:
            # Each wave is bounded. Result iteration order is independent of completion order.
            for a in range(0, len(queries), workers * 2):
                wave = queries[a : a + workers * 2]
                for job, rows in zip(wave, pool.map(execute, wave)):
                    output[job[0]][job[1]] = rows
    finally:
        stop.set()
        observer.join()
    elapsed = time.perf_counter() - started
    ids = {p for sources in output.values() for rows in sources.values() for p, _ in rows}
    return dict(output), dict(
        workers=workers,
        queries=len(queries),
        papers=len(ids),
        seconds=elapsed,
        papers_per_second=len(ids) / elapsed,
        cpu_percent=100 * (time.process_time() - cpu) / elapsed,
        peak_rss_mib=memory[0] / 2**20,
        gpu="not used (SQLite FTS5)",
    )


def benchmark(cfg: dict, topics: list[dict]) -> list[dict]:
    """Benchmark equivalent uncached queries after warming the filesystem cache."""
    recall(cfg, topics, 1, False)
    results = []
    reference = None
    for n in [1, 4, 8] + ([16] if (os.cpu_count() or 1) >= 8 else []):
        output, r = recall(cfg, topics, n, False)
        checksum = digest(output)
        if reference and checksum != reference:
            raise ValueError("Non-deterministic parallel recall")
        reference = checksum
        r["speedup"] = (results[0]["seconds"] if results else r["seconds"]) / r["seconds"]
        results.append(r)
    save(Path(cfg["output"]) / "benchmark.json", results)
    return results


def load_papers(root: Path, ids) -> dict:
    conn = sqlite3.connect(f"file:{root / 'corpus.sqlite'}?mode=ro", uri=True)
    ordered = sorted(ids)
    result = {}
    try:
        for i in range(0, len(ordered), 500):
            batch = ordered[i : i + 500]
            marks = ",".join("?" for _ in batch)
            for pid, meta in conn.execute(
                f"select paper_id,metadata from papers where paper_id in ({marks})", batch
            ):
                result[pid] = json.loads(meta)
    finally:
        conn.close()
    return result
