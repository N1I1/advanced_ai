"""Unified uv CLI for the staged, resumable arXiv data build."""

import argparse
import contextlib
import fcntl
import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .common import CONFIG, digest, file_hash, read, records, save
from .registry import registry

STAGES = ("classify", "pool", "tasks", "validate", "report")
SOURCE = Path(__file__).parent


def utc():
    return datetime.now(timezone.utc).isoformat()


def prepare_model(cfg: dict) -> None:
    """Fetch the pinned compact encoder on explicit request, validating each file atomically."""
    import shutil
    from urllib.request import urlopen

    spec = read(Path("configs/model.json"))
    if cfg["embedding_revision"] != spec["revision"]:
        raise ValueError("Provide the configured replacement encoder locally")
    directory = Path(cfg["embedding_model"])
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in spec["files"].items():
        dest = directory / name
        if dest.exists() and file_hash(dest) == expected:
            continue
        tmp = dest.with_suffix(".part")
        for attempt in range(3):
            try:
                with (
                    urlopen(
                        f"https://huggingface.co/{spec['repository']}/resolve/{spec['revision']}/{name}",
                        timeout=60,
                    ) as src,
                    tmp.open("wb") as out,
                ):
                    shutil.copyfileobj(src, out)
                if file_hash(tmp) != expected:
                    raise ValueError(f"Checksum mismatch for {name}")
                os.replace(tmp, dest)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)


@contextlib.contextmanager
def measurement(target: dict):
    import psutil

    process = psutil.Process()
    start = time.perf_counter()
    cpu = time.process_time()
    peak = [process.memory_info().rss]
    target["started_utc"] = utc()
    stop = threading.Event()

    def watch():
        while not stop.wait(0.08):
            try:
                peak[0] = max(
                    peak[0], sum(p.memory_info().rss for p in [process, *process.children(recursive=True)])
                )
            except psutil.NoSuchProcess:
                continue

    thread = threading.Thread(target=watch)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        target.update(
            seconds=time.perf_counter() - start,
            driver_cpu_seconds=time.process_time() - cpu,
            peak_tree_rss_mib=peak[0] / 2**20,
            finished_utc=utc(),
        )


def hashes(paths) -> dict:
    return {str(p): file_hash(p) for p in sorted(paths)}


def manifest(cfg: dict, cp: Path, f: Path, report_dir: Path) -> dict:
    root = Path(cfg["output"])
    initial = read(root / "ingestion.json")
    qual = read(f / "quality.json")
    class_stats = read(f / "classification_stats.json")
    paths = [
        p
        for parent in [f, report_dir]
        for p in parent.rglob("*")
        if p.is_file()
        and p.name != "dataset_manifest.json"
        and "history" not in p.parts
        and ".stages" not in p.parts
    ]
    common = [
        root / "corpus.sqlite",
        root / "ingestion.json",
        root / "temporal_holdout/papers.jsonl",
        root / "logs/ingestion_errors.jsonl",
        root / "benchmark.json",
        root / "cpu_benchmark.json",
    ]
    result = dict(
        created_utc=utc(),
        mode=f.name,
        status="weak_labels_structurally_valid" if qual["structural_pass"] else "incomplete",
        raw_file=cfg["raw"],
        raw_sha256=initial["raw_sha256"],
        source_snapshot_date=cfg["snapshot_date"],
        snapshot_date_source=cfg["snapshot_date_source"],
        seed=cfg["seed"],
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        code_hashes=hashes(SOURCE.glob("*.py")),
        config_hashes=hashes(
            {cp, *Path("configs").glob("*.json"), Path("uv.lock"), *Path("schemas").glob("*.json")}
        ),
        filter_rules={
            k: cfg[k]
            for k in [
                "categories",
                "years",
                "temporal_year",
                "min_words",
                "classic_exceptions",
                "near_duplicate_jaccard",
                "year_weights",
            ]
        },
        taxonomy_version=read(Path(cfg.get("taxonomy", "configs/topics.json")))["version"],
        embedding=dict(
            path=cfg["embedding_model"], revision=cfg["embedding_revision"], **class_stats["embedding"]
        ),
        annotation=dict(
            source="automatic_abstract_rule",
            rule_version=cfg["relevance_rule_version"],
            model=None,
            prompt_version=None,
            spot_check="reports/pilot_review.json",
            status="provisional",
        ),
        split_method="Pre-task strata by representative facet, shuffled distinct DOI/title/5-shingle groups; configured seed",
        stages={p.stem: read(p)["metrics"] for p in (f / ".stages").glob("*.json")},
        counts=dict(
            ingestion=initial["counts"],
            recalled=class_stats["recall"]["papers"],
            pairs=class_stats["classified_pairs"],
            experiment_pool=qual["pool_size"],
            tasks=qual["distributions"]["split"],
        ),
        output_sha256=hashes(set(paths + [p for p in common if p.is_file()])),
    )
    return result


def run(cfg: dict, cp: Path, mode: str, request: str, workers: int | None) -> bool:
    from .classification import classify
    from .pool import make_pool
    from .reporting import exports, make_report
    from .retrieval import load_papers
    from .tasks import create_tasks
    from .validation import validate

    root = Path(cfg["output"])
    f = root / mode
    topics = registry(Path(cfg.get("taxonomy", "configs/topics.json")))
    if mode == "pilot":
        topics = [t for t in topics if t["id"] in cfg["pilot_topics"]]
    else:
        pilot_file = root / "pilot/dataset_manifest.json"
        pilot = read(pilot_file) if pilot_file.is_file() else {}
        compatible = (
            pilot.get("status") == "weak_labels_structurally_valid"
            and all(
                Path(k).is_file() and file_hash(Path(k)) == h
                for k, h in (pilot.get("config_hashes", {}) | pilot.get("code_hashes", {})).items()
            )
            and pilot.get("output_sha256", {}).get(str(root / "pilot/quality.json"))
            == (
                file_hash(root / "pilot/quality.json")
                if (root / "pilot/quality.json").exists()
                else "missing"
            )
        )
        if not compatible:
            if request != "build" or not run(cfg, cp, "pilot", "build", workers):
                raise ValueError("A current passing pilot is required before the full build")
    count = cfg["pilot_tasks"] if mode == "pilot" else cfg["tasks"]
    size = cfg["pilot_pool_size"] if mode == "pilot" else cfg["pool_size"]
    report_dir = Path(cfg.get("report_directory", "reports")) / mode
    classfile = f / "classification.jsonl"
    poolfile = f / "processed/papers.jsonl"
    taskfiles = [
        f / f"{kind}/{split}{suffix}.jsonl"
        for split in cfg["splits"]
        for kind, suffix in [("tasks", "_tasks"), ("annotations", "")]
    ]
    quality = f / "quality.json"
    rawstats = read(root / "ingestion.json")
    from .ingestion import ingest

    if not ingest(cfg, limit=1).get("complete") or not rawstats.get("complete"):
        raise ValueError("Ingestion must finish before classification")
    signatures = {}
    # Invalidate descendants when actual input contents or relevant code/config change.
    model_dir = Path(cfg["embedding_model"])
    model_files = [p for p in model_dir.glob("*") if p.is_file() and p.name != "source.json"]
    signatures["classify"] = digest(
        [
            rawstats["raw_sha256"],
            rawstats["signature"],
            topics,
            cfg["rank_weights"],
            {k: v for k, v in cfg.items() if k.startswith(("embedding", "bm25", "recall"))},
            hashes(model_files),
            hashes([SOURCE / (n + ".py") for n in ("retrieval", "embedding", "classification", "parallel")]),
        ]
    )
    signatures["pool"] = digest(
        [
            signatures["classify"],
            cfg["near_duplicate_jaccard"],
            cfg["year_weights"],
            cfg["splits"],
            size,
            cfg["seed"],
            cfg["survey_fraction"],
            hashes(
                [
                    SOURCE / "pool.py",
                    SOURCE / "relevance.py",
                    Path("configs/evidence.json"),
                    Path("configs/instructions.json"),
                ]
            ),
        ]
    )
    signatures["tasks"] = digest([signatures["pool"], count, cfg, file_hash(SOURCE / "tasks.py")])
    signatures["validate"] = digest(
        [
            signatures["tasks"],
            file_hash(SOURCE / "validation.py"),
            file_hash(SOURCE / "diagnostics.py"),
            hashes(Path("schemas").glob("*.json")),
        ]
    )
    signatures["report"] = digest([signatures["validate"], file_hash(SOURCE / "reporting.py")])

    def checkpoint(stage):
        return f / ".stages" / (stage + ".json")

    def current(stage):
        path = checkpoint(stage)
        if not path.exists():
            return False
        state = read(path)
        return state["signature"] == signatures[stage] and all(
            Path(k).is_file() and file_hash(Path(k)) == v for k, v in state["outputs"].items()
        )

    for i, stage in enumerate(STAGES):
        if request not in ("build", stage):
            continue
        if i and request != "build" and not all(current(s) for s in STAGES[:i]):
            raise ValueError(
                f"Missing or stale upstream stage for {stage}. Run build or its dependencies first."
            )
        if current(stage):
            logging.info("verified %s/%s, reusing output", mode, stage)
            continue
        logging.info("running %s/%s", mode, stage)
        for mark in (
            [f / "dataset_manifest.json", root / "dataset_manifest.json"]
            if mode == "full"
            else [f / "dataset_manifest.json"]
        ):
            if mark.exists():
                save(mark, dict(status="rebuilding", stage=stage, started_utc=utc()))
        metrics = {}
        with measurement(metrics):
            if stage == "classify":
                classify(cfg, topics, f, workers or cfg.get("recall_workers", cfg["workers"]))
                products = [classfile, f / "classification_stats.json"]
            elif stage == "pool":
                rows = list(records(classfile))
                papers = load_papers(root, {r["paper_id"] for r in rows})
                make_pool(cfg, papers, rows, f, size)
                products = [poolfile, f / "duplicate_groups.jsonl"]
            elif stage == "tasks":
                create_tasks(cfg, topics, list(records(poolfile)), list(records(classfile)), f, count)
                products = [*taskfiles, f / "sampling_failures.json"]
            elif stage == "validate":
                validate(cfg, topics, f, count)
                products = [
                    quality,
                    f / "review/relevance_sample.jsonl",
                    f / "review/classification_sample.jsonl",
                ]
            else:
                products = exports(f, cfg) + make_report(cfg, topics, f, report_dir)
        save(checkpoint(stage), dict(signature=signatures[stage], outputs=hashes(products), metrics=metrics))
        # A prior interruption or a repaired file can leave downstream checkpoints intact.
        for downstream in STAGES[i + 1 :]:
            checkpoint(downstream).unlink(missing_ok=True)
    if request in ("build", "report"):
        m = manifest(cfg, cp, f, report_dir)
        save(f / "dataset_manifest.json", m)
        if mode == "full":
            save(root / "dataset_manifest.json", m)
    return read(quality)["structural_pass"] if request in ("build", "validate", "report") else True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("ingest", "benchmark", "prepare-model", "build", "verify", *STAGES))
    parser.add_argument("--mode", choices=("pilot", "full"), default="pilot")
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--limit", type=int, help="Stop ingestion after this cumulative number of raw lines")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    cfg = read(args.config)
    if args.workers:
        cfg = cfg | dict(workers=args.workers)
    if (
        cfg["workers"] < 1
        or args.workers == 0
        or (args.limit is not None and (args.stage != "ingest" or args.limit < 1))
    ):
        parser.error("Use positive workers and a positive ingestion-only limit")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = Path(cfg["output"])
    if args.dry_run:
        logging.info(
            "stage=%s mode=%s raw=%s output=%s processes=%d threads=%d",
            args.stage,
            args.mode,
            cfg["raw"],
            root,
            cfg["workers"],
            args.workers or cfg.get("recall_workers", cfg["workers"]),
        )
        return
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.stage == "prepare-model":
            prepare_model(cfg)
        elif args.stage == "verify":
            m = read(root / args.mode / "dataset_manifest.json")
            if m.get("status") != "weak_labels_structurally_valid":
                raise SystemExit("Manifest does not describe a structurally valid build")
            for p, h in {
                m["raw_file"]: m["raw_sha256"],
                **m["config_hashes"],
                **m["code_hashes"],
                **m["output_sha256"],
            }.items():
                if file_hash(Path(p)) != h:
                    raise SystemExit(f"Hash mismatch: {p}")
            logging.info(
                "Raw snapshot, code, configs and %d artifact hashes verified", len(m["output_sha256"])
            )
        elif args.stage == "ingest":
            from .ingestion import ingest

            ingest(cfg, limit=args.limit)
        elif args.stage == "benchmark":
            from .parallel import cpu_benchmark
            from .retrieval import benchmark

            ts = [
                t
                for t in registry(Path(cfg.get("taxonomy", "configs/topics.json")))
                if t["id"] in cfg["pilot_topics"]
            ]
            benchmark(cfg, ts)
            cpu_benchmark(cfg, ts)
        else:
            if not run(cfg, args.config, args.mode, args.stage, args.workers):
                raise SystemExit("Quality checks failed. Inspect quality.json and sampling_failures.json.")


if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[key] = "1"
    main()
