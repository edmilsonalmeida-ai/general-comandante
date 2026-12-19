from datetime import date
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import Mock
from urllib.error import HTTPError

from general_executor.executor import Blocked, OUTPUT_LIMIT, Reply, STAGES
from general_executor.providers import ChatAdapter, RATES_REVIEWED


class ProviderTests(TestCase):
    def setUp(self):
        self.adapters = {
            p: ChatAdapter(p, "test-secret-never-sent", checked_on=RATES_REVIEWED)
            for p in ("openai", "deepseek")
        }
        for t in self.adapters.values():
            t.opener = Mock()

    def doc(self, provider):
        return {
            "id": "fixture-provider-receipt", "model": self.adapters[provider].model,
            "choices": [{"finish_reason": "stop", "message": {"content": "texto sintético"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        }

    def test_full_worst_case_fits_initial_global_cap(self):
        maximum = sum(self.adapters[p].reserve_ceiling(OUTPUT_LIMIT) for _, p, _ in STAGES)
        # 3x openai (128k in + 384 out) + 2x deepseek (1M in + 384 out) at peak
        self.assertLess(maximum, 2_000_000)
        self.assertGreater(maximum, 100_000)

    def test_formats_and_bounds_for_both_endpoints_without_network(self):
        for provider, t in self.adapters.items():
            with self.subTest(provider=provider):
                t.opener.open.return_value = BytesIO(json.dumps(self.doc(provider)).encode())
                reply = t.call("sistema", "caso", OUTPUT_LIMIT)
                request = t.opener.open.call_args.args[0]
                payload = json.loads(request.data)
                self.assertEqual(request.full_url, t.price.url)
                self.assertFalse(payload["stream"])
                self.assertNotIn("tools", payload)
                if provider == "openai":
                    self.assertEqual(payload["max_completion_tokens"], OUTPUT_LIMIT)
                    self.assertFalse(payload["store"])
                    self.assertEqual(payload["service_tier"], "default")
                    # 100*0.15 + 10*0.60 = 21
                    self.assertEqual(t.charge(reply, OUTPUT_LIMIT), 21)
                else:
                    self.assertEqual(payload["max_tokens"], OUTPUT_LIMIT)
                    self.assertEqual(payload["thinking"], {"type": "disabled"})
                    # 100*0.30 + 10*1.20 = 42
                    self.assertEqual(t.charge(reply, OUTPUT_LIMIT), 42)

    def test_http_error_is_not_retried_or_printed(self):
        t = self.adapters["deepseek"]
        t.opener.open.side_effect = HTTPError(t.price.url, 403, "do-not-log", {}, None)
        with self.assertRaisesRegex(Blocked, "sem repetição"):
            t.call("sistema", "caso", OUTPUT_LIMIT)
        self.assertEqual(t.opener.open.call_count, 1)

    def test_expired_rates_and_missing_secret_fail_closed(self):
        for key, date_ in (("", RATES_REVIEWED), ("fake", date(2026, 12, 17))):
            with self.assertRaises(Blocked):
                ChatAdapter("openai", key, checked_on=date_)

    def test_missing_usage_and_out_of_bounds_stay_unconfirmed(self):
        t = self.adapters["openai"]
        doc = self.doc("openai")
        del doc["usage"]
        t.opener.open.return_value = BytesIO(json.dumps(doc).encode())
        with self.assertRaises(Blocked):
            t.call("sistema", "caso", OUTPUT_LIMIT)
        with self.assertRaises(Blocked):
            t.charge(Reply("fixture", t.model, "texto", 12, OUTPUT_LIMIT+1), OUTPUT_LIMIT)

    def test_truncated_reply_cannot_be_used_as_evidence(self):
        t = self.adapters["deepseek"]
        doc = self.doc("deepseek")
        doc["choices"][0]["finish_reason"] = "length"
        t.opener.open.return_value = BytesIO(json.dumps(doc).encode())
        with self.assertRaisesRegex(Blocked, "incompleta"):
            t.call("sistema", "caso", OUTPUT_LIMIT)
