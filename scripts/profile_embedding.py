"""Measure one bounded cold encode on real pilot abstracts with an isolated temporary vector cache."""

import random
import tempfile
from pathlib import Path

from src.data_processing.common import CONFIG, read, records, save
from src.data_processing.embedding import encode
from src.data_processing.pipeline import measurement


def main():
    import torch

    cfg = read(CONFIG)
    rows = list(records(Path(cfg["output"]) / "pilot/processed/papers.jsonl"))
    chosen = random.Random(cfg["seed"]).sample(rows, min(256, len(rows)))
    texts = {p["paper_id"]: p["title"] + ". " + p["abstract"] for p in chosen}
    metrics = {}
    with tempfile.TemporaryDirectory() as tmp, measurement(metrics):
        _, model = encode(cfg | dict(output=tmp), texts)
        if model["device"] == "mps":
            torch.mps.synchronize()
            model["mps_driver_allocated_mib_at_return"] = torch.mps.driver_allocated_memory() / 2**20
    save(
        Path(cfg["report_directory"]) / "embedding_profile.json",
        metrics | model | dict(papers=len(texts), papers_per_second=len(texts) / metrics["seconds"]),
    )


if __name__ == "__main__":
    main()
