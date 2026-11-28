"""Local-only mean-pooled sentence encoders with content-addressed SQLite caching."""

import logging
import os
import sqlite3
from pathlib import Path

import numpy as np

from .common import digest, file_hash


def encode(cfg: dict, texts: dict[str, str]) -> tuple[dict, dict]:
    """Batch only cache misses on one device; each batch is a resumable transaction."""
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    import torch
    from transformers import AutoModel, AutoTokenizer

    folder = Path(cfg["embedding_model"])
    artifacts = sorted(
        p
        for p in folder.iterdir()
        if p.suffix in {".safetensors", ".json", ".txt", ".model"} and p.name != "source.json"
    )
    version = digest(
        [
            [(p.name, file_hash(p)) for p in artifacts],
            cfg["embedding_revision"],
            cfg["embedding_max_tokens"],
            "mean-l2-v1",
        ]
    )
    selected = cfg["embedding_device"]
    if selected == "auto":
        selected = (
            "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        )
    path = Path(cfg["output"]) / cfg["embedding_cache"]
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute(
        "create table if not exists vectors (id text, version text, hash text, vector blob, primary key(id,version,hash))"
    )
    output = {}
    misses = []
    for key, value in sorted(texts.items()):
        h = digest(value)
        row = db.execute(
            "select vector from vectors where id=? and version=? and hash=?", (key, version, h)
        ).fetchone()
        if row:
            output[key] = np.frombuffer(row[0], dtype="<f4")
        else:
            misses.append((key, h))
    if misses:
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        model = AutoModel.from_pretrained(folder, local_files_only=True).eval().to(selected)
        size = cfg["embedding_batch"]
        # Similar lengths reduce padding without changing the returned paper order.
        misses.sort(key=lambda pair: len(texts[pair[0]]))
        with torch.inference_mode():
            for i in range(0, len(misses), size):
                batch = misses[i : i + size]
                inputs = tokenizer(
                    [texts[k] for k, _ in batch],
                    padding=True,
                    truncation=True,
                    max_length=cfg["embedding_max_tokens"],
                    return_tensors="pt",
                ).to(selected)
                hidden = model(**inputs).last_hidden_state
                mask = inputs.attention_mask.unsqueeze(-1)
                pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
                vectors = torch.nn.functional.normalize(pooled, dim=1).cpu().numpy().astype("<f4")
                with db:
                    for (key, h), vec in zip(batch, vectors, strict=True):
                        output[key] = vec
                        db.execute(
                            "insert or ignore into vectors values (?,?,?,?)", (key, version, h, vec.tobytes())
                        )
                if i % (size * 20) == 0:
                    logging.info("encoded %d/%d on %s", i + len(batch), len(misses), selected)
    db.close()
    return output, dict(
        model_version=version, device=selected, encoded=len(misses), cached=len(texts) - len(misses)
    )
