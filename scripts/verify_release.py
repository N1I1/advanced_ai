"""Replay pilot task sampling and verify independently read Parquet, public catalogs and manifests."""

import argparse
import logging
import tempfile
from pathlib import Path

import pyarrow.parquet as pq

from src.data_processing.common import CONFIG, file_hash, read, records, save
from src.data_processing.registry import registry
from src.data_processing.tasks import create_tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    cfg = read(args.config)
    root = Path(cfg["output"])
    audit = {}
    for mode in ["pilot", "full"]:
        f = root / mode
        q = read(f / "quality.json")
        m = read(f / "dataset_manifest.json")
        assert q["structural_pass"] and m["status"] == "weak_labels_structurally_valid"
        pool = pq.read_table(f / "processed/papers.parquet", columns=["paper_id", "split"]).to_pylist()
        assert {r["paper_id"]: r["split"] for r in pool} == {
            r["paper_id"]: r["split"] for r in records(f / "processed/papers.jsonl")
        }
        classrows = pq.ParquetFile(f / "topics/classification.parquet").metadata.num_rows
        assert classrows == sum(1 for _ in records(f / "classification.jsonl"))
        for sp in cfg["splits"]:
            available = {row["paper_id"] for row in records(f / f"catalog/{sp}_papers.jsonl")}
            assert available == {p["paper_id"] for p in pool if p["split"] == sp}
            for task in records(f / f"tasks/{sp}_tasks.jsonl"):
                assert set(task["candidate_paper_ids"]) <= available
        audit[mode] = dict(
            parquet_papers=len(pool), parquet_classification_pairs=classrows, catalog_membership="pass"
        )
    f = root / "pilot"
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        result = create_tasks(
            cfg,
            [t for t in registry(Path(cfg["taxonomy"])) if t["id"] in cfg["pilot_topics"]],
            list(records(f / "processed/papers.jsonl")),
            list(records(f / "classification.jsonl")),
            out,
            cfg["pilot_tasks"],
        )
        assert result["failures"] == 0
        outputs = sorted([*out.glob("tasks/*.jsonl"), *out.glob("annotations/*.jsonl")])
        for p in outputs:
            assert file_hash(p) == file_hash(f / p.relative_to(out)), p
        audit["pilot"]["byte_identical_replayed_files"] = len(outputs)
    save(Path(cfg["report_directory"]) / "release_checks.json", audit)
    logging.warning("Verified %s", audit)


if __name__ == "__main__":
    main()
