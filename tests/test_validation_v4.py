"""Fixed protocol must retain imperfect evidence and finish one draft under local fixtures."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from src.data_processing.common import read
from src.review_system.data import task_data
from src.review_system.fixed_validation import decode_fixed, fixed_episode
from src.review_system.provider import RequestGate, load_config
from src.review_system.validation_v4 import CONFIG, prepare


class FixedRetention(unittest.TestCase):
    def test_partial_json_and_readable_short_draft(self):
        row = {"paper_id": "a", "core_method": "unverified"}
        self.assertEqual(
            decode_fixed("summary", ["a"], '{"summaries":[' + json.dumps(row) + ', {"paper'),
            {"summaries": [row]},
        )
        self.assertIsNone(decode_fixed("summary", ["b"], '{"summaries":[' + json.dumps(row) + ","))
        self.assertEqual(decode_fixed("writing", [], '{"review":"short"}')["review"], "short")

    def test_all_batches_and_nonblocking_verification(self):
        cfg = load_config(CONFIG)
        task, papers = task_data(Path(cfg["dataset"]), "val", 0)
        selected = list(papers)[:12]
        for failure in (True, False):
            calls = []

            def agent(client, role, tier, context, board, tags, **kw):
                calls.append(role)
                if role == "retrieval":
                    return dict(selected_papers=selected, coverage_gaps=["missing evidence"])
                if role == "summary":
                    if tags["batch"] == 1:
                        raise ValueError("unparseable")
                    return {
                        "summaries": [
                            dict(
                                paper_id=p["paper_id"],
                                claims=[dict(claim_id="c", evidence_quote="bad quote")],
                            )
                            for p in context["assigned"]
                        ]
                    }
                if role == "verification":
                    self.assertEqual(len(context["all_summary_records"]), 7)
                    if failure:
                        raise RuntimeError("timeout")
                    return dict(
                        target_id=context["target_id"],
                        target_type="summary",
                        target_version=1,
                        passed=False,
                        issues=[dict(severity="major", description="wrong claim")],
                    )
                self.assertEqual(len(context["summaries"]), 7)
                self.assertEqual(len(context["missing_summaries"]), 5)
                self.assertEqual(len(context["source_papers"]), 12)
                self.assertTrue(context["deterministic_findings"])
                self.assertTrue(
                    context["verification_error"] if failure else context["verification_feedback"]["issues"]
                )
                self.assertFalse(context["verified_ids"])
                return dict(review="short English draft", cited_paper_ids=[])

            with (
                tempfile.TemporaryDirectory() as temp,
                patch("src.review_system.fixed_validation.execute", side_effect=agent),
                patch("src.review_system.fixed_validation.Evaluator.judge", return_value=({}, None)),
                patch(
                    "src.review_system.board.Blackboard.work",
                    side_effect=AssertionError("Dynamic queue called"),
                ),
            ):
                r = fixed_episode(cfg, Path(temp), task["task_id"], "weak", RequestGate(3))
                self.assertEqual(
                    calls, ["retrieval", "summary", "summary", "summary", "verification", "writing"]
                )
                self.assertTrue(r["checks"]["generated"])
                self.assertFalse(r["checks"]["compliant"])
                self.assertEqual(len(read(Path(temp) / "artifacts.json")["review"]["parent_artifact_ids"]), 7)

    def test_frozen_parameters_and_global_gate(self):
        import threading
        import time

        cfg = load_config(CONFIG)
        _, _, policy = prepare(cfg)
        self.assertFalse(hasattr(policy, "optimizer") or hasattr(policy, "replay"))
        self.assertFalse(any(p.requires_grad for p in policy.online.parameters()))
        gate = RequestGate(cfg["api"]["concurrency"])
        lock = threading.Lock()
        active = peak = 0

        def fake_http(_):
            nonlocal active, peak
            with gate.limit:
                with lock:
                    active += 1
                    peak = max(peak, active)
                time.sleep(0.015)
                with lock:
                    active -= 1

        with ThreadPoolExecutor(9) as pool:
            list(pool.map(fake_http, range(9)))
        self.assertEqual(peak, 3)
