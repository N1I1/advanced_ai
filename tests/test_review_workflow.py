import unittest
from pathlib import Path

from src.review_system.agents import render, tool_call
from src.review_system.board import Blackboard
from src.review_system.data import task_data
from src.review_system.provider import load_config


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.b = Blackboard(*task_data(Path(self.cfg["dataset"]), "train", 0), self.cfg)
        self.ids = list(self.b.papers)[:12]

    def test_permissions(self):
        with self.assertRaises(ValueError):
            tool_call("summary", "get_summaries", {}, self.b, self.cfg)
        self.assertNotIn("positive_paper_ids", str(render("retrieval", self.b.context("retrieval", []), [])))

    def test_version(self):
        b = self.b
        b.selected = self.ids
        b.put("selection", {}, "retrieval", [])
        for i in self.ids:
            b.put(i, {"claims": []}, "summary", ["selection"])
        self.assertEqual(set(b.work()), {"verification", "writing"})
        b.put("review", {"review": "The body", "cited_paper_ids": []}, "writing", self.ids)
        b.put(self.ids[0], {"claims": []}, "summary", ["selection"])
        self.assertEqual(b.items["review"]["status"], "stale")
        revision = b.context("writing", ["review"])
        self.assertEqual(revision["checks"]["words"], 2)
        self.assertEqual(revision["checks"]["words_below_min"], 1348)
        self.assertTrue(revision["previous_status"].startswith("stale"))
        self.assertEqual(b.compliance(), {})
        self.assertFalse(b.passed("review"))

    def test_reordered_action_registry(self):
        from src.review_system.actions import AgentRole, AgentTier, dispatch
        from src.review_system.board import fixed

        self.cfg["actions"].reverse()
        index = fixed(self.b, "weak")
        self.assertEqual(index, 7)
        self.assertEqual(dispatch(self.cfg["actions"][index]), (AgentRole.RETRIEVAL, AgentTier.WEAK))
