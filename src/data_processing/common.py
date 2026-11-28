"""Small deterministic file and provenance utilities."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

CONFIG = Path("configs/pipeline.json")


def read(path: Path):
    return json.loads(path.read_text())


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_lines(path: Path, rows: Iterable[str]) -> None:
    """Publish a complete file only after its producer finishes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            for row in rows:
                stream.write(row + "\n")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


def save(path: Path, data) -> None:
    write_lines(path, [json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)])


def jsonl(path: Path, rows: Iterable[dict]) -> None:
    write_lines(path, (json.dumps(r, ensure_ascii=False) for r in rows))


def records(path: Path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)
