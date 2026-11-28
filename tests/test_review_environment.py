"""Exercise transactional boundaries using scripted artifacts only inside unit tests."""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.review_system.board import fixed
from src.review_system.data import configure_task, task_data
from src.review_system.environment import RealEnvironment, entries
from src.review_system.provider import QuotaExceeded, load_config
from src.review_system.state import features


class EnvironmentTests(unittest.TestCase):
    def test_valid_retry_clears_only_its_own_validation_error(self):
        cfg = load_config()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("src.review_system.environment.similarities", return_value=[0.3] * 30),
        ):
            env = RealEnvironment(cfg, folder, "train", "retry", {})
            env.reset(0)
            ids = list(env.board.papers)[: env.board.rules["min_citations"]]
            valid = dict(
                selected_papers=ids,
                ranking=ids,
                selection_reasons=dict.fromkeys(ids, "matches the question"),
                relevance_scores=dict.fromkeys(ids, 0.8),
                coverage_gaps=["check coverage"],
            )
            unrelated = ("summary", (ids[0],))
            env.board.validation_errors[unrelated] = "evidence quote missing"
            action = fixed(env.board, "weak")
            with patch(
                "src.review_system.environment.execute",
                side_effect=[ValueError("invalid selection"), valid],
            ):
                self.assertFalse(env.step(action)["valid"])
                retried = env.step(action)
            self.assertEqual(
                retried["input_context"]["previous_output_validation_error"], "invalid selection"
            )
            self.assertTrue(retried["valid"])
            self.assertNotIn(
                "previous_output_validation_error", env.board.context("retrieval", ["selection"])
            )
            self.assertEqual(env.board.validation_errors, {unrelated: "evidence quote missing"})

    def test_quota_and_terminal_accounting(self):
        c = load_config()
        c["max_steps"] = 1
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("src.review_system.environment.similarities", return_value=[0.3] * 30),
        ):
            env = RealEnvironment(c, folder, "train", "test-episode", {})
            env.reset(0)
            self.assertEqual(env.get_action_mask(), [True, True] + [False] * 6)
            weak = fixed(env.board, "weak")
            with patch(
                "src.review_system.environment.execute", side_effect=QuotaExceeded("insufficient_quota")
            ):
                with self.assertRaises(QuotaExceeded):
                    env.step(weak)
            self.assertTrue(env.active.is_file())
            self.assertFalse((Path(folder) / "steps.jsonl").exists())
            with patch("src.review_system.environment.execute", side_effect=ValueError("invalid result")):
                output = env.step(weak)
            self.assertTrue(output["done"])
            self.assertEqual(output["reward_components"]["terminal_failure_penalty"], -2)
            self.assertFalse(any(output["next_action_mask"]))
            with self.assertRaises(ValueError):
                env.step(weak)
            self.assertEqual(len(entries(Path(folder) / "episodes.jsonl")), 1)
            self.assertEqual(len(entries(Path(folder) / "steps.jsonl")), 1)

    def test_runtime_variant_and_annotation_isolation(self):
        c = load_config()
        task, _ = task_data(Path(c["dataset"]), "train", 0)
        changed = configure_task(task, dict(target_length=1000))
        self.assertIn("1,000 words", changed["instruction"])
        self.assertIn("1,500 words", task["instruction"])
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("src.review_system.environment.similarities", return_value=[0.3] * 30),
        ):
            env = RealEnvironment(c, folder, "train", "fixture", {})
            env.reset(0)
            public = copy.deepcopy(features(env.board, env.memory))
            env.evaluator.annotation.clear()
            self.assertEqual(public, features(env.board, env.memory))
            self.assertNotIn("annotation", env.board.__dict__)
