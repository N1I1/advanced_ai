import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from src.review_system.board import Blackboard
from src.review_system.collection import CONFIG, choose, frozen_policy
from src.review_system.data import task_data
from src.review_system.provider import QuotaExceeded, RequestGate, load_config, output_limit


class CollectionTests(unittest.TestCase):
    def test_frozen_mask_seed_and_compatibility(self):
        cfg = load_config(CONFIG)
        p = frozen_policy(cfg)
        a, d = choose(p, [0.0] * 80, [True, False] * 4, 0.4, 42, "A", 1)
        self.assertTrue(a % 2 == 0)
        self.assertAlmostEqual(sum(d["action_probabilities"]), 1)
        self.assertEqual((a, d), choose(p, [0.0] * 80, [True, False] * 4, 0.4, 42, "A", 1))
        self.assertFalse(any(x.requires_grad for x in p.online.parameters()))
        self.assertEqual(
            [
                output_limit(cfg["api"], t, r)
                for t, r in [("strong", "writing"), ("weak", "summary"), ("strong", "judge")]
            ],
            [16000, 9000, 16000],
        )

    def test_revision_and_batch_quote_failures(self):
        cfg = load_config(CONFIG)
        b = Blackboard(*task_data(Path(cfg["dataset"]), "train", 0), cfg)
        ids = list(b.papers)[:2]
        b.put("review", dict(review="the model", cited_paper_ids=[]), "writing.weak", [])
        ctx = b.context("writing", ["review"])
        self.assertEqual(ctx["revision_control"]["word_count_difference"], 2 - b.rules["target_words"])
        with self.assertRaises(ValueError) as err:
            b.apply(
                "summary",
                "summary.weak",
                ids,
                {
                    "summaries": [
                        dict(
                            paper_id=i,
                            claims=[dict(claim_id=i, paper_id=i, evidence_quote="impossible string")],
                        )
                        for i in ids
                    ]
                },
            )
        for i in ids:
            self.assertIn(i, str(err.exception))
            self.assertNotIn(i, b.items)
        self.assertNotIn("count_words", cfg["tools"]["writing"])

    def test_quota_stops_queued_request(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            gate = RequestGate(1)

            def fail(*args, **kwargs):
                time.sleep(0.03)
                raise ValueError("insufficient quota")

            def run(_):
                try:
                    gate.send(None, 1, root / "quota.json", root, "credential")
                except (ValueError, QuotaExceeded) as e:
                    return type(e)

            with (
                patch("urllib.request.urlopen", side_effect=fail) as connect,
                ThreadPoolExecutor(2) as workers,
            ):
                errors = list(workers.map(run, range(2)))
                self.assertCountEqual(errors, [QuotaExceeded, ValueError])
                self.assertEqual(connect.call_count, 1)


class FixedProtocolTests(unittest.TestCase):
    def test_four_stages_do_not_rework_failed_verification(self):
        from unittest.mock import patch

        from src.review_system.benchmark import STAGES, fixed_episode

        cfg = load_config(CONFIG)
        task, papers = task_data(Path(cfg["dataset"]), "val", 0)
        ids = list(papers)[:12]

        def fake(client, role, tier, context, board, tags, **kwargs):
            self.assertFalse(kwargs["repair_output"])
            if role == "retrieval":
                return dict(
                    selected_papers=ids,
                    ranking=ids,
                    coverage_gaps=["more evidence"],
                    selection_reasons=dict.fromkeys(ids, "reason"),
                    relevance_scores=dict.fromkeys(ids, 0.8),
                )
            if role == "summary":
                return dict(
                    summaries=[
                        dict(paper_id=i["paper_id"], core_method="example", claims=[])
                        for i in context["assigned"]
                    ]
                )
            if role == "verification":
                return dict(
                    target_id=context["target_id"],
                    target_type="summary",
                    target_version=context["target_version"],
                    passed=False,
                    issues=[dict(severity="major", kind="unsupported_claim", description="check")],
                )
            self.assertTrue(context["verification_feedback"])
            self.assertEqual(len(context["summaries"]), len(ids))
            return dict(review="short draft", cited_paper_ids=[])

        with (
            tempfile.TemporaryDirectory() as temp,
            patch("src.review_system.benchmark.execute", side_effect=fake) as model,
            patch("src.review_system.benchmark.Evaluator.judge", return_value=({}, 0.5)),
        ):
            for tier in ("strong", "weak"):
                root = Path(temp) / tier
                result = fixed_episode(cfg, root, "val", task["task_id"], tier, RequestGate(1))
                stages = json.loads((root / "stages.json").read_text())
                self.assertEqual([s["role"] for s in stages], list(STAGES))
                self.assertEqual([len(s["results"]) for s in stages], [1, 3, 1, 1])
                self.assertEqual((result["reworks"], result["common_draft_compliant"]), (0, False))
                self.assertEqual(model.call_count, 6)
                model.reset_mock()


class V3ArchiveTests(unittest.TestCase):
    def test_reward_mask_and_continuity(self):
        from src.review_system.evaluation import reward
        from src.review_system.finetune import validate_step
        from src.review_system.state import names

        cfg = load_config(CONFIG)
        state = [0.0] * len(names(cfg))
        components = reward(cfg, 0, 0.2, 100, None, False, None, False)
        s = dict(
            state_feature_names=names(cfg),
            state=state,
            next_state=state,
            action=0,
            action_mask=[True] * 8,
            next_action_mask=[True] * 8,
            before=0,
            after=0.2,
            usage={"total_tokens": 100},
            evaluation={"mismatch": None},
            step_id=1,
            done=False,
            termination_reason=None,
            reward=components["total_reward"],
            reward_components=components,
        )
        validate_step(s, None, cfg)
        with self.assertRaises(ValueError):
            validate_step(dict(s, step_id=2, state=[0.1] * 80), s, cfg)
        with self.assertRaises(ValueError):
            validate_step(dict(s, done=True), None, cfg)
        with self.assertRaises(ValueError):
            validate_step(dict(s, reward=18), None, cfg)


class FrozenEvaluationTests(unittest.TestCase):
    def test_parallel_dqn_evaluation_no_learning_or_memory_exchange(self):
        from src.data_processing.common import file_hash, read, records
        from src.review_system.benchmark import benchmark
        from src.review_system.dqn import Policy
        from src.review_system.provider import dump

        cfg = load_config(CONFIG)
        task_ids = [r["task_id"] for r in records(Path(cfg["dataset"]) / "tasks/val_tasks.jsonl")][:2]
        cp = Path(cfg["collection"]["checkpoint"])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cfg["runs"] = str(root)
            memory = {"retrieval.strong": [0.3, 100, 0.2, 3]}
            dump(root / "memory.json", dict(memory=memory))
            dump(root / "config_snapshot.json", dict(checkpoint_hash=file_hash(cp), prompts={}))
            with (
                patch("src.review_system.environment.similarities", return_value=[0.2] * 30),
                patch(
                    "src.review_system.environment.execute",
                    side_effect=ValueError("invalid fixture artifact"),
                ),
                patch.object(Policy, "observe", side_effect=AssertionError("evaluation replay write")),
                patch.object(Policy, "optimize", side_effect=AssertionError("evaluation gradient update")),
            ):
                benchmark(cfg, root / "eval", "val", task_ids, cp, "dqn", 2, 42)
            self.assertEqual(read(root / "memory.json")["memory"], memory)
            for tid in task_ids:
                folder = root / "eval" / tid
                rows = list(records(folder / "steps.jsonl"))
                self.assertEqual(read(folder / "initial_memory.json"), memory)
                self.assertEqual([r["step_id"] for r in rows], [1, 2, 3])
                self.assertTrue(all(r["task_id"] == tid and r["decision"]["epsilon"] == 0 for r in rows))
                self.assertTrue(rows[-1]["done"])
                self.assertFalse((folder / "api_calls.jsonl").exists())
