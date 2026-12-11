"""Level-3.40 retry tests for forecasting.live._fetch_json (mocked urlopen, no network)."""
import json
import unittest
import urllib.error
from unittest import mock

from forecasting import live as live_mod


class _Resp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps({"ok": True}).encode()


def _http_error(code, headers=None):
    return urllib.error.HTTPError("http://example.test/x", code, "error", headers or {}, None)


class TestFetchJsonRetry(unittest.TestCase):
    def test_success_first_try_no_sleep(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen", return_value=_Resp()) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 1)
            sleep.assert_not_called()

    def test_429_retries_then_succeeds(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(429), _http_error(429), _Resp()]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 3)
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1.0, 2.0])

    def test_retry_after_header_honoured(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(503, {"Retry-After": "7"}), _Resp()]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            self.assertEqual(live_mod._fetch_json("http://example.test/x"), {"ok": True})
            self.assertEqual(urlopen.call_count, 2)
            self.assertEqual(sleep.call_args_list[0].args[0], 3.0)  # Retry-After 7 capped at 3s (proxy budget)

    def test_persistent_5xx_raises_after_3_attempts(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(503)] * 3) as urlopen, \
             mock.patch.object(live_mod.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                live_mod._fetch_json("http://example.test/x")
            self.assertEqual(urlopen.call_count, 3)

    def test_non_retryable_4xx_raises_immediately(self):
        with mock.patch.object(live_mod.urllib.request, "urlopen",
                               side_effect=[_http_error(400)]) as urlopen, \
             mock.patch.object(live_mod.time, "sleep") as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                live_mod._fetch_json("http://example.test/x")
            self.assertEqual(urlopen.call_count, 1)
            sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
