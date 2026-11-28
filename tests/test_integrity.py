"""Exercise publication and deliberate leakage against a real-shaped offline corpus."""

import tempfile
import unittest
from pathlib import Path

from src.data_processing.common import CONFIG, jsonl, read, records
from src.data_processing.registry import registry
from src.data_processing.tasks import create_tasks
from src.data_processing.validation import validate


class IntegrityTest(unittest.TestCase):
    def test_task_build_and_corruption(self):
        import random
        import string

        rng = random.Random(7)
        topics = [registry()[0], registry()[9]]
        for t in topics:
            t["subtopics"] = t["subtopics"][:2]
        papers = []
        rows = []
        for t in topics:
            for s in t["subtopics"]:
                for i in range(45):
                    k = s["id"] + str(i)
                    title = f"{t['en']} with {s['en']} {i}"
                    phrase = s["keywords"][0]
                    words = " ".join("".join(rng.choices(string.ascii_lowercase, k=6)) for _ in range(65))
                    abstract = (
                        f"We propose a deep neural {phrase} method for {t['en']}. We evaluate the method to address a problem and show results. "
                        + words
                    )
                    papers.append(
                        dict(
                            paper_id=k,
                            title=title,
                            abstract=abstract,
                            categories=["cs.AI"],
                            primary_category="cs.AI",
                            year=2023,
                            abstract_word_count=90,
                            doi=None,
                            split="train",
                            duplicate_group=k,
                            is_survey=False,
                            topic_labels=[s["id"]],
                        )
                    )
                    rows.append(
                        dict(
                            paper_id=k,
                            topic_id=t["id"],
                            subtopic_id=s["id"],
                            facet_hits=[phrase],
                            anchor_hits=[t["en"]],
                            confidence="proposed",
                            rank_score=0.8,
                            recall_sources=["bm25"],
                        )
                    )
        cfg = read(CONFIG) | dict(splits={"train": 1}, difficulty_weights=[0, 1, 0])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)
            jsonl(f / "processed/papers.jsonl", papers)
            jsonl(f / "classification.jsonl", rows)
            create_tasks(cfg, topics, papers, rows, f, 4)
            quality = validate(cfg, topics, f, 4)
            self.assertTrue(quality["structural_pass"], quality["errors"])
            tasks = list(records(f / "tasks/train_tasks.jsonl"))
            tasks[0]["requirements"]["relevance_labels"] = {}
            tasks[1]["candidate_paper_ids"][0] = tasks[1]["candidate_paper_ids"][1]
            jsonl(f / "tasks/train_tasks.jsonl", tasks)
            result = validate(cfg, topics, f, 4)
            self.assertFalse(result["structural_pass"])
            self.assertTrue(any("leak" in e for e in result["errors"]))
