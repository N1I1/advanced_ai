import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.review_system.agents import REPAIR_EXCERPT_CHARS, execute, render, tool_call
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

    def test_last_response_reserves_artifact(self):
        client = Mock(cfg=self.cfg)
        tool = {"content": '{"tool":"get_selected_papers","arguments":{}}'}
        artifact = {"content": '{"summaries":[]}'}
        client.request.side_effect = [(tool, {}, 1)] * 3 + [(artifact, {}, 1)]
        self.assertEqual(execute(client, "summary", "weak", {}, self.b, {}), {"summaries": []})
        requests = client.request.call_args_list
        self.assertEqual([req.kwargs["allowance"] for req in requests], [4, 3, 2, 1])
        for req in requests[:-1]:
            self.assertTrue(json.loads(req.args[1][1]["content"])["optional_tools"])
        last = requests[-1].args[1]
        self.assertEqual(json.loads(last[1]["content"])["optional_tools"], {})
        self.assertIn("tool_result", json.loads(last[-1]["content"]))
        self.assertEqual(client.journal.log_tool_once.call_count, 3)

    def test_no_tool_after_last_http_attempt(self):
        for limit in [1, 4]:
            with self.subTest(limit=limit):
                self.cfg["api"]["max_calls"] = limit
                client = Mock(cfg=self.cfg)
                client.request.return_value = ({"content": '{"tool":"get_papers","arguments":{}}'}, {}, limit)
                with self.assertRaisesRegex(ValueError, "exhausted"):
                    execute(client, "summary", "weak", {}, self.b, {})
                client.journal.log_tool_once.assert_not_called()
                self.assertEqual(client.request.call_count, 1)
                permissions = json.loads(client.request.call_args.args[1][1]["content"])["optional_tools"]
                self.assertEqual(bool(permissions), limit > 1)

    def test_json_repair_abbreviates_only_a_truncated_response(self):
        partial = '{"summaries":[{"research_problem":"' + "unfinished " * 1000
        tool = {"content": json.dumps({"tool": "get_papers", "arguments": {"paper_ids": self.ids[:1]}})}
        for finish in ("length", "stop"):
            with self.subTest(finish=finish):
                client = Mock(cfg=self.cfg)
                client.request.side_effect = [
                    (tool, {}, 1),
                    ({"content": partial, "finish_reason": finish}, {}, 1),
                    ({"content": '{"summaries":[]}'}, {}, 1),
                ]
                self.assertEqual(execute(client, "summary", "weak", {}, self.b, {}), {"summaries": []})
                last = client.request.call_args.args[1]
                self.assertEqual(json.loads(last[3]["content"])["tool_result"][0]["paper_id"], self.ids[0])
                expected = partial[:REPAIR_EXCERPT_CHARS] if finish == "length" else partial
                self.assertEqual(last[-2]["content"], expected)
                self.assertEqual("output limit" in last[-1]["content"], finish == "length")
                self.assertEqual(client.request.call_count, 3)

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
