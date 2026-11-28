import tempfile
import unittest
from pathlib import Path

import torch

from src.review_system.board import Blackboard
from src.review_system.data import limits, task_data
from src.review_system.dqn import Policy, masked_target
from src.review_system.environment import usage
from src.review_system.evaluation import progress, reward
from src.review_system.provider import load_config
from src.review_system.state import features, names


class RLTests(unittest.TestCase):
    def setUp(self):
        self.c = load_config()
        self.c["dqn"].update(device="cpu", batch=1, warmup=1, sync=1, capacity=2)
        self.id = {"prompts": {}, "dataset_version": "unit"}
        self.p = Policy(self.c, self.id)
        self.b = Blackboard(*task_data(Path(self.c["dataset"]), "train", 0), self.c)
        self.b.sims = [0.3] * 30

    def test_state_and_limits(self):
        f = features(self.b, {})
        self.assertEqual(list(f), names(self.c))
        self.assertEqual(len(f), 80)
        self.assertEqual(f["budget_remaining"], -1)
        self.b.task["requirements"]["target_length"] = 1000
        self.assertEqual(limits(self.b.task, 0.1)["min_words"], 900)

    def test_mask_and_resume(self):
        q = torch.tensor([[8.0, 2.0], [5.0, 6.0]])
        mask = torch.tensor([[False, True], [False, False]])
        self.assertEqual(masked_target(q, mask, torch.tensor([False, True])).tolist(), [2.0, 0.0])
        f = features(self.b, {})
        a, _ = self.p.choose(list(f.values()), [False, True] + [False] * 6, True)
        self.assertEqual(a, 1)
        e = dict(
            state_feature_names=list(f),
            state=list(f.values()),
            action_mask=[True] * 8,
            action=a,
            reward=1.0,
            next_state=list(f.values()),
            next_action_mask=[False] * 8,
            done=True,
            termination_reason="unit",
            episode_id="test",
            step_id=1,
        )
        for step in range(1, 4):
            self.assertTrue(self.p.observe(e, step)["target_sync"])
        self.assertEqual(len(self.p.replay), 2)
        for t, o in zip(self.p.target.parameters(), self.p.online.parameters()):
            self.assertTrue(torch.equal(t, o))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "cp.pt"
            self.p.save(path, {"steps": 3})
            other = Policy(self.c, self.id)
            self.assertEqual(other.load(path), {"steps": 3})
            self.assertEqual(len(other.replay), 2)

    def test_cost_and_progress(self):
        rows = [
            dict(
                usage={
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "reasoning_tokens": 3,
                    "total_tokens": 15,
                },
                latency=1.0,
            )
        ] * 2
        self.assertEqual(usage(rows)["total_tokens"], 30)
        self.assertEqual(usage(rows)["answer_tokens"], 4)
        self.assertIsNone(usage([{"usage": None, "latency": 1}])["total_tokens"])
        v = progress(self.b)
        r = reward(self.c, v, v, 300, None, False, None, False)
        self.assertEqual(r["progress_reward"], 0)
        self.assertEqual(r["terminal_quality_reward"], 0)
        self.assertIsNone(reward(self.c, v, v, 300, None, True, None, True)["total_reward"])
        self.assertEqual(reward(self.c, v, v, 0, None, True, 0.5, True)["terminal_quality_reward"], 1.5)

    def test_extension_only_changes_sampling_horizon(self):
        import copy

        from src.review_system.runner import same_protocol

        previous = dict(config=self.c, episodes=1, git_commit="before", dataset_version="unit")
        requested = copy.deepcopy(previous)
        requested["config"]["dqn"]["steps"] += 10
        requested.update(episodes=3, git_commit="after")
        self.assertTrue(same_protocol(previous, requested))
        requested["config"]["dqn"]["gamma"] = 0.1
        self.assertFalse(same_protocol(previous, requested))

    def test_full_epoch_schedule(self):
        from src.review_system.runner import split_schedule

        tasks = [{"task_id": str(i)} for i in range(280)]
        schedule = split_schedule(tasks, 42)
        self.assertEqual(len(schedule), 280)
        self.assertEqual(set(schedule), {t["task_id"] for t in tasks})
        self.assertEqual(schedule, split_schedule(tasks, 42))
        with self.assertRaises(ValueError):
            split_schedule(tasks + [tasks[0]], 42)

    def test_unscored_quota_recovery_does_not_poison_replay(self):
        event = {"state_feature_names": self.p.names, "action_mask": [True] * 8, "action": 0, "reward": None}
        metric = self.p.observe(event, 1)
        self.assertIsNone(metric["loss"])
        self.assertEqual(metric["replay_size"], 0)
        self.assertEqual(self.p.steps, 1)
