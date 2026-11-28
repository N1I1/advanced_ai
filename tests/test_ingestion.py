import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.data_processing.common import CONFIG, read
from src.data_processing.ingestion import ingest, preprocess


class IngestionTest(unittest.TestCase):
    def setUp(self):
        self.cfg = read(CONFIG)
        self.row = dict(
            id="1234.1234",
            categories="cs.DS cs.IR",
            title="An algorithm",
            abstract="long " * 52,
            versions=[
                dict(version="v2", created="Sun, 1 Jan 2023 12:00:00 GMT"),
                dict(version="v1", created="Sat, 1 Jan 2022 12:00:00 GMT"),
            ],
        )

    def test_dates_and_secondary(self):
        kind, p = preprocess(self.row, self.cfg, 42)
        self.assertEqual(
            (kind, p["year"], p["primary_category"], p["latest_version_date"]),
            ("regular", 2022, "cs.DS", "2023-01-01"),
        )
        self.assertEqual(
            preprocess(self.row | {"comments": "This paper has been withdrawn."}, self.cfg, 0)[0], "withdrawn"
        )

    def test_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "raw"
            raw.write_text(json.dumps(self.row) + "\n{\n" + json.dumps(self.row) + "\n")
            cfg = self.cfg | dict(raw=str(raw), output=str(root), batch_size=1)
            ingest(cfg, limit=1)
            result = ingest(cfg)
            self.assertEqual(result["counts"], dict(lines=3, regular=1, malformed=1, duplicate_id=1))
            self.assertEqual(ingest(cfg)["counts"], result["counts"])
            with sqlite3.connect(root / "corpus.sqlite") as db:
                self.assertEqual(
                    db.execute("select count(*) from search where search match 'algorithm'").fetchone()[0], 1
                )
