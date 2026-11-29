import socket
import unittest
from concurrent.futures import ThreadPoolExecutor

from src.review_system.evaluation import reward
from src.review_system.offline_dataset import CONFIG, receipt_flags, resource_state, task_partition
from src.review_system.offline_guard import check_model_access, no_network
from src.review_system.provider import load_config, output_limit
from src.review_system.state import names, resource_features


class V2Tests(unittest.TestCase):
    def setUp(self):
        self.v1 = load_config()
        self.v2 = load_config(CONFIG)

    def test_raw_resources_and_terminal_reward(self):
        memory = {"writing.strong": [1, 60000, 0, 3]}
        ns = names(self.v1)
        observed = [resource_features(self.v1, memory, 80000).get(n, 0) for n in ns]
        result = resource_state(observed, {n: i for i, n in enumerate(ns)}, memory, 80000, self.v1, self.v2)
        self.assertAlmostEqual(result[ns.index("spent")], 80000 / 280000)
        self.assertAlmostEqual(result[ns.index("writing.strong.tokens")], 60000 / 260000)
        costs = reward(self.v2, 0.5, 0.5, 20000, None, True, 0.8, False)
        self.assertAlmostEqual(costs["total_reward"], -0.72)
        self.assertEqual(costs["mismatch_penalty"], 0)

    def test_split_and_failure_attribution(self):
        diagnostic = task_partition(list(range(10)), self.v2)
        self.assertEqual(diagnostic, {8, 9})
        calls = [dict(stage="agent", finish=f, call_index=i) for i, f in enumerate(["length", "stop"])]
        self.assertTrue(receipt_flags(calls, True, None, [])["recovered_after_truncation"])
        self.assertFalse(
            receipt_flags(calls, False, "Evidence quote differs", [])["failed_due_to_truncation"]
        )
        self.assertTrue(
            receipt_flags(calls[:1], False, "Agent exhausted its request limit", [])[
                "failed_due_to_truncation"
            ]
        )

    def test_network_and_client_fail_before_transport(self):
        with self.assertRaises(RuntimeError):
            check_model_access(self.v2)
        with no_network() as counter:
            with self.assertRaises(RuntimeError):
                socket.getaddrinfo("localhost", 443)
            with self.assertRaises(RuntimeError):
                check_model_access(self.v1)
            with ThreadPoolExecutor(1) as worker, self.assertRaises(RuntimeError):
                worker.submit(socket.getaddrinfo, "localhost", 443).result()
            self.assertEqual(counter["blocked"], 3)

    def test_cap_precedence_and_v1_fallback(self):
        self.assertEqual(output_limit(self.v1["api"], "strong", "writing"), 9000)
        api = dict(self.v2["api"], output_caps={"strong": 14000, "weak": 9000, "judge": 16000})
        self.assertEqual(output_limit(api, "strong", "judge"), 16000)
        self.assertEqual(output_limit(api, "strong", "writing"), 14000)
        self.assertEqual(output_limit(api, "weak", "writing"), 9000)
