import unittest

from src.review_system.provider import is_quota, load_config


class ProviderTests(unittest.TestCase):
    def test_quota(self):
        self.assertTrue(is_quota(403, "用户积分不足"))
        self.assertTrue(is_quota(429, "insufficient_quota"))
        self.assertFalse(is_quota(429, "rate limit"))

    def test_config(self):
        self.assertEqual(len(load_config()["actions"]), 8)
