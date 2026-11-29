import unittest

from src.review_system.provider import is_quota, load_config


class ProviderTests(unittest.TestCase):
    def test_quota(self):
        self.assertTrue(is_quota(403, "用户积分不足"))
        self.assertTrue(is_quota(429, "insufficient_quota"))
        self.assertFalse(is_quota(429, "rate limit"))

    def test_config(self):
        self.assertEqual(len(load_config()["actions"]), 8)


class ReceiptTests(unittest.TestCase):
    def test_paid_response_recovered_across_client_restart(self):
        import io
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from src.review_system.provider import Client, Journal

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict("os.environ", {"TONGJI_AGI_API_KEY": "fixture-only"}),
        ):
            cfg = load_config()
            cfg["runs"] = folder
            log = Journal(Path(folder) / "example")
            reply = dict(
                choices=[
                    {
                        "message": {"role": "assistant", "content": "{}", "reasoning": "private"},
                        "finish_reason": "stop",
                    }
                ],
                usage={"total_tokens": 10},
            )
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(reply).encode())) as call:
                for _ in range(2):
                    client = Client(cfg, log)
                    msg, usage, n = client.request(
                        "strong", [{"role": "user", "content": "fixture"}], {"step_id": 3, "call_index": 0}
                    )
                    self.assertEqual((msg["content"], usage["total_tokens"], n), ("{}", 10, 1))
                    self.assertEqual(msg["finish_reason"], "stop")
                self.assertEqual(call.call_count, 1)
                recorded = (log.root / "api_calls.jsonl").read_text()
                self.assertNotIn("fixture-only", recorded)
                self.assertNotIn("private", recorded)

    def test_quota_stops_new_requests(self):
        import io
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from urllib.error import HTTPError

        from src.review_system.provider import Client, Journal, QuotaExceeded

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict("os.environ", {"TONGJI_AGI_API_KEY": "fixture-only"}),
        ):
            cfg = load_config()
            cfg["runs"] = folder
            error = HTTPError("https://example.invalid", 403, "denied", {}, io.BytesIO("积分不足".encode()))
            with patch("urllib.request.urlopen", side_effect=error) as call:
                for name in ("first", "second"):
                    with self.assertRaises(QuotaExceeded):
                        Client(cfg, Journal(Path(folder) / name)).request("weak", [], {})
                self.assertEqual(call.call_count, 1)
                self.assertTrue((Path(folder) / "tongji-quota.json").is_file())

    def test_tail_recovery_preserves_complete_events(self):
        import tempfile
        from pathlib import Path

        from src.review_system.provider import Journal

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            path = base / "steps.jsonl"
            path.write_bytes(b'{"step":1}\n{"st')
            Journal(base)
            self.assertEqual(path.read_bytes(), b'{"step":1}\n')
            self.assertEqual(next(base.glob("*.partial")).read_bytes(), b'{"st')
            path.write_bytes(b'{"step":1}')
            Journal(base)
            self.assertEqual(path.read_bytes(), b'{"step":1}\n')
