"""Bounded passage-level CPU matching; no worker loads a model or retrieval index."""

import multiprocessing
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import psutil

from .common import digest, save


def score_batch(batch):
    from .classification import hits

    output = []
    for pid, title, text, topic in batch:
        anchor = hits(text, topic)
        for s in topic["subtopics"]:
            output.append((pid, s["id"], anchor, hits(text, s), bool(hits(title, s))))
    return output


def lexical_jobs(topics, recalled, papers):
    jobs = []
    for topic in topics:
        keys = [topic["id"]] + [s["id"] for s in topic["subtopics"]]
        ids = sorted({pid for k in keys for rows in recalled[k].values() for pid, _ in rows})
        jobs.extend(
            (pid, papers[pid]["title"], papers[pid]["title"] + ". " + papers[pid]["abstract"], topic)
            for pid in ids
        )
    return jobs


def score(jobs, workers: int, batch_size: int = 128):
    """Send two waves of small batches at most; keep output order stable."""
    batches = (jobs[i : i + batch_size] for i in range(0, len(jobs), batch_size))
    if workers == 1:
        return [row for b in batches for row in score_batch(b)]
    output = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        from itertools import islice

        while wave := list(islice(batches, workers * 2)):
            for rows in pool.map(score_batch, wave):
                output.extend(rows)
    return output


def cpu_benchmark(cfg: dict, topics: list) -> list:
    """Include process startup, serialization, and worker memory in CPU-stage timings."""
    from .retrieval import load_papers, recall

    r, _ = recall(cfg, topics, 4)
    papers = load_papers(
        Path(cfg["output"]), {p for legs in r.values() for pairs in legs.values() for p, _ in pairs}
    )
    jobs = lexical_jobs(topics, r, papers)
    results = []
    reference = None
    for n in [1, 4, 8] + ([16] if (os.cpu_count() or 1) >= 8 else []):
        proc = psutil.Process()
        peak = [proc.memory_info().rss]
        stop = threading.Event()

        def monitor():
            while not stop.wait(0.03):
                try:
                    peak[0] = max(
                        peak[0],
                        sum(
                            p.memory_info().rss
                            for p in [proc, *proc.children(recursive=True)]
                            if p.is_running()
                        ),
                    )
                except psutil.NoSuchProcess:
                    continue

        import resource

        def cpu():
            r = resource.getrusage(resource.RUSAGE_CHILDREN)
            return time.process_time() + r.ru_utime + r.ru_stime

        thread = threading.Thread(target=monitor)
        thread.start()
        before = cpu()
        start = time.perf_counter()
        try:
            rows = score(jobs, n)
        finally:
            stop.set()
            thread.join()
        elapsed = time.perf_counter() - start
        usage = 100 * (cpu() - before) / elapsed
        ident = digest(rows)
        if reference and reference != ident:
            raise ValueError("lexical output depends on process count")
        reference = ident
        results.append(
            dict(
                workers=n,
                papers=len(papers),
                paper_topic_pairs=len(jobs),
                seconds=elapsed,
                papers_per_second=len(papers) / elapsed,
                cpu_percent=usage,
                peak_rss_mib=peak[0] / 2**20,
                gpu="not used (lexical matching)",
                speedup=results[0]["seconds"] / elapsed if results else 1,
            )
        )
    save(Path(cfg["output"]) / "cpu_benchmark.json", results)
    return results
