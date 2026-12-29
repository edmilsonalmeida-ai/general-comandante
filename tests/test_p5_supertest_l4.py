"""Offline unit tests for P5 SUPERTEST L4 (GPT x DeepSeek).

Zero network calls, zero live credentials, zero spend. Covers:
- full mocked 4-call GPT x DeepSeek run and receipt math;
- cap enforcement (projected reservation cap, post-call actual cap, aggregate cap);
- historical US$0.21 hold preservation (never decremented or drawn from);
- authorization expiry (2026-12-31T04:59:00Z);
- attempt != 1 and context guard refusal;
- missing / malformed secrets and zero secret leakage;
- uncertain POST outcome freezing further grants with no retry;
- official tariff pins (models, endpoints, rates, sources, verified date);
- no change to policy.CANARY_LIMIT_MICRO or general_executor/lab_dispatch_authority.py;
- static verification of .github/workflows/general26-p5-supertest-l4-lab.yml pins & guards.
"""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CAND_DIR = ROOT / "experimentos/general26/p5_supertest_l4_candidate"
WORKFLOW_PATH = ROOT / ".github/workflows/general26-p5-supertest-l4-lab.yml"


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


auth = _load_module("p5_authority", CAND_DIR / "p5_authority.py")
runner = _load_module("p5_runner", CAND_DIR / "p5_runner.py")
policy = _load_module(
    "e26_prospective_policy_check",
    ROOT / "experimentos/general26/prospective_hold_candidate/policy.py",
)

from general_executor.lab_dispatch_authority import (
    Denied,
    Intent,
    LabAuthority,
    PAID,
)


def _valid_env():
    return {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "edmilsonalmeida-ai/general-comandante",
        "GITHUB_REPOSITORY_ID": "1389293938",
        "GITHUB_REPOSITORY_OWNER": "edmilsonalmeida-ai",
        "GITHUB_ACTOR": "edmilsonalmeida-ai",
        "GITHUB_ACTOR_ID": "334182461",
        "GITHUB_TRIGGERING_ACTOR": "edmilsonalmeida-ai",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_RUN_ID": "52599999999",
        "GITHUB_SHA": "5800e913883ecef337e61ad041106f69136b0c1c",
        "GITHUB_WORKFLOW_SHA": "5800e913883ecef337e61ad041106f69136b0c1c",
        "GITHUB_WORKFLOW_REF": runner.WORKFLOW_REF,
        "RUNNER_ENVIRONMENT": "github-hosted",
        "RUNNER_OS": "Linux",
        "RUNNER_ARCH": "X64",
        "P5_OWNER_GATE_SHA256": "a" * 64,
        "GENERAL_LAB_P5_OPENAI_API_KEY": "sk-test-openai-exclusive-key-123456",
        "GENERAL_LAB_P5_DEEPSEEK_API_KEY": "sk-test-deepseek-exclusive-key-789012",
    }


def _mock_response(provider, resp_id, content_obj, prompt_tokens=500, completion_tokens=200):
    payload = {
        "id": resp_id,
        "model": auth.TARIFFS[provider]["model"],
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": json.dumps(content_obj, ensure_ascii=True, separators=(",", ":")),
                },
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
    return json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")


class P5SupertestL4Tests(unittest.TestCase):
    def test_tariff_pins_and_budget_invariants(self):
        self.assertEqual(auth.RATIFICATION_COMMENT_ID, "8190600513")
        self.assertEqual(auth.RATIFICATION_CORRECTION_COMMENT_ID, "8190901683")
        self.assertEqual(auth.SCOPE, "LAB_ONLY")
        self.assertFalse(auth.OPERATIONAL_GO)
        self.assertEqual(auth.LEGACY_HOLD_MICRO, 210_000)
        self.assertEqual(auth.RUN_CAP_MICRO, 50_000)
        self.assertEqual(auth.AGGREGATE_CAP_MICRO, 2_000_000)
        self.assertLessEqual(
            auth.LEGACY_HOLD_MICRO + auth.RUN_CAP_MICRO, auth.AGGREGATE_CAP_MICRO
        )

        oai = auth.TARIFFS["openai"]
        self.assertEqual(oai["model"], "gpt-6-luna")
        self.assertEqual(oai["base_url"], "https://api.openai.com/v1")
        self.assertEqual(oai["endpoint"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(oai["source_url"], "https://developers.openai.com/api/docs/models/gpt-6-luna")
        self.assertEqual(oai["verified_date"], "2026-12-29")
        # 1M input = 100_000 micro-USD ($0.10); 1M output = 500_000 micro-USD ($0.50).
        self.assertEqual(auth.charge_micro_usd("openai", 1_000_000, 100_000), 150_000)

        ds = auth.TARIFFS["deepseek"]
        self.assertEqual(ds["model"], "deepseek-flash")
        self.assertEqual(ds["base_url"], "https://api.deepseek.com")
        self.assertEqual(ds["endpoint"], "https://api.deepseek.com/chat/completions")
        self.assertEqual(ds["source_url"], "https://api-docs.deepseek.com/quick_start/pricing/")
        self.assertEqual(ds["verified_date"], "2026-12-29")
        # Conservative PEAK rates: $0.30/1M input, $1.20/1M output.
        self.assertEqual(auth.charge_micro_usd("deepseek", 1_000_000, 100_000), 420_000)

    def test_full_mocked_gpt_x_deepseek_run_and_hold_untouched(self):
        env = _valid_env()
        valid_time = datetime(2026, 12, 29, 16, 0, 0, tzinfo=timezone.utc)
        emitted = []
        seen_calls = []

        def fake_post(provider, body):
            idx = len(seen_calls)
            parsed = json.loads(body.decode("utf-8"))
            seen_calls.append((provider, parsed))
            if idx == 0:
                self.assertEqual(provider, "openai")
                self.assertEqual(parsed["model"], "gpt-6-luna")
                self.assertEqual(parsed["reasoning_effort"], "none")
                self.assertEqual(parsed["max_completion_tokens"], auth.OUTPUT_MAX_TOKENS)
                return _mock_response(
                    "openai",
                    "chatcmpl-oai-solve-1",
                    {
                        "case_id": "R01",
                        "stage": "P5_SOLVE",
                        "answer": {"ordem_m": ["A", "B"], "fim_total": 8, "fim_inverso": 10},
                        "evidence": ["F1", "F2"],
                        "rationale": "Order A then B finishes E at t=8 vs t=10.",
                    },
                    prompt_tokens=600,
                    completion_tokens=180,
                )
            if idx == 1:
                self.assertEqual(provider, "deepseek")
                self.assertEqual(parsed["model"], "deepseek-flash")
                self.assertEqual(parsed["thinking"], {"type": "disabled"})
                self.assertEqual(parsed["max_tokens"], auth.OUTPUT_MAX_TOKENS)
                return _mock_response(
                    "deepseek",
                    "ds-solve-2",
                    {
                        "case_id": "R01",
                        "stage": "P5_SOLVE",
                        "answer": {"ordem_m": ["A", "B"], "fim_total": 8, "fim_inverso": 10},
                        "evidence": ["F1", "F2"],
                        "rationale": "A first allows D at t=3 and E at t=8.",
                    },
                    prompt_tokens=610,
                    completion_tokens=190,
                )
            if idx == 2:
                self.assertEqual(provider, "openai")
                return _mock_response(
                    "openai",
                    "chatcmpl-oai-audit-3",
                    {
                        "case_id": "R01",
                        "stage": "P5_AUDIT",
                        "verdict": "AGREE",
                        "discrepancy_count": 0,
                        "evidence": ["F1", "F2"],
                        "rationale": "Peer schedule matches earliest start times.",
                    },
                    prompt_tokens=700,
                    completion_tokens=140,
                )
            self.assertEqual(provider, "deepseek")
            return _mock_response(
                "deepseek",
                "ds-audit-4",
                {
                    "case_id": "R01",
                    "stage": "P5_AUDIT",
                    "verdict": "AGREE",
                    "discrepancy_count": 0,
                    "evidence": ["F1", "F2"],
                    "rationale": "Peer schedule verified against F1 and F2.",
                },
                prompt_tokens=710,
                completion_tokens=150,
            )

        with tempfile.TemporaryDirectory() as tmp:
            receipt = runner.run(
                env,
                now_fn=lambda: valid_time,
                post_fn=fake_post,
                report_fn=lambda m, o: emitted.append((m, o)),
                receipt_dir=tmp,
            )
            receipt_file = Path(tmp) / "p5_supertest_l4_receipt.json"
            self.assertTrue(receipt_file.is_file())
            raw_receipt = receipt_file.read_text(encoding="utf-8")

        # Secrets were popped and never leaked into output or receipt.
        self.assertNotIn("GENERAL_LAB_P5_OPENAI_API_KEY", env)
        self.assertNotIn("GENERAL_LAB_P5_DEEPSEEK_API_KEY", env)
        combined = raw_receipt + json.dumps(emitted)
        self.assertNotIn("sk-test-openai", combined)
        self.assertNotIn("sk-test-deepseek", combined)
        self.assertNotIn("rationale", combined)

        # Exact math & hold preservation.
        self.assertEqual(len(seen_calls), 4)
        self.assertEqual(receipt["verdict"], "PASS")
        self.assertEqual(receipt["calls_completed"], 4)
        self.assertEqual(receipt["pending_uncertain_calls"], 0)
        self.assertEqual(receipt["legacy_hold_micro_usd"], 210_000)
        self.assertTrue(receipt["legacy_hold_untouched"])
        self.assertEqual(receipt["hold_funding_source"], "NONE")
        self.assertEqual(receipt["run_budget_source"], "RESIDUAL_WITHIN_AGGREGATE_CAP")
        self.assertEqual(receipt["ratification_correction_comment_id"], "8190901683")
        self.assertEqual(
            receipt["aggregate_exposure_with_hold_micro_usd"],
            210_000 + receipt["actual_run_cost_micro_usd"],
        )
        self.assertLessEqual(receipt["actual_run_cost_micro_usd"], 50_000)
        self.assertFalse(receipt["operational_go"])
        self.assertEqual(receipt["scope"], "LAB_ONLY")
        self.assertEqual(receipt["authority_kind"], "ISOLATED_PROSPECTIVE")
        self.assertFalse(receipt["legacy_routes_touched"])
        self.assertFalse(receipt["legacy_cache_read"])
        self.assertTrue(receipt["inventory_unresolved"])
        self.assertFalse(receipt["per_receipt_legacy_attribution_claimed"])
        self.assertFalse(receipt["global_inventory_claimed"])
        self.assertTrue(receipt["daily_aggregate_reconciliation_only"])

    def test_expiry_refusal_and_exact_boundary(self):
        # Exact boundary 2026-12-31T04:59:00Z is accepted.
        auth.check_expiry(datetime(2026, 12, 31, 4, 59, 0, tzinfo=timezone.utc))
        # One second past expiry is refused.
        expired = datetime(2026, 12, 31, 4, 59, 1, tzinfo=timezone.utc)
        with self.assertRaises(auth.Stop) as ctx:
            runner.run(_valid_env(), now_fn=lambda: expired, post_fn=lambda p, b: b"")
        self.assertEqual(ctx.exception.args[0], "AUTHORIZATION_EXPIRED")

    def test_attempt_not_one_and_context_refusal(self):
        env = _valid_env()
        env["GITHUB_RUN_ATTEMPT"] = "2"
        with self.assertRaises(auth.Stop) as ctx:
            runner.run(env, now_fn=lambda: datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc))
        self.assertEqual(ctx.exception.args[0], "CONTEXT_REFUSED")
        # Secrets must still be scrubbed even on early refusal.
        self.assertNotIn("GENERAL_LAB_P5_OPENAI_API_KEY", env)
        self.assertNotIn("GENERAL_LAB_P5_DEEPSEEK_API_KEY", env)

    def test_missing_and_malformed_secrets_refused(self):
        now = lambda: datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)
        env_missing = _valid_env()
        del env_missing["GENERAL_LAB_P5_DEEPSEEK_API_KEY"]
        with self.assertRaises(auth.Stop) as ctx:
            runner.run(env_missing, now_fn=now)
        self.assertEqual(ctx.exception.args[0], "SECRET_MISSING")

        env_bad = _valid_env()
        env_bad["GENERAL_LAB_P5_OPENAI_API_KEY"] = "sk-test-openai-exclusive-key-123456\n"
        with self.assertRaises(auth.Stop) as ctx2:
            runner.run(env_bad, now_fn=now)
        self.assertEqual(ctx2.exception.args[0], "SECRET_SHAPE")

    def test_cap_enforcement_stops_run_when_actual_exceeds_cap(self):
        now = datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            a = auth.RunAuthority(
                Path(tmp) / "cap.sqlite3",
                run_id="52599999999",
                source_sha="5800e913883ecef337e61ad041106f69136b0c1c",
                owner_gate_sha256="b" * 64,
            )
            try:
                a.initialize_once()
                a.reserve(0, "openai_solve", "openai", auth.build_solve_body("openai"), now)
                # 600,000 input + 100,000 output on OpenAI => 60_000 + 50_000 = 110_000 micro-USD > 50_000 cap.
                huge_raw = _mock_response(
                    "openai",
                    "chatcmpl-huge",
                    {
                        "case_id": "R01",
                        "stage": "P5_SOLVE",
                        "answer": {"ordem_m": ["A", "B"], "fim_total": 8, "fim_inverso": 10},
                        "evidence": ["F1"],
                        "rationale": "Synthetic excessive token test case.",
                    },
                    prompt_tokens=600_000,
                    completion_tokens=100_000,
                )
                with self.assertRaises(auth.Stop) as ctx:
                    a.settle(0, "openai", huge_raw)
                self.assertEqual(ctx.exception.args[0], "CAP_EXCEEDED")
                # Hold remains 210_000 untouched, and step 0 stays pending -> freezes next call.
                count, settled, pending, hold = a.verify()
                self.assertEqual((count, settled, pending, hold), (1, 0, 1, 210_000))
                with self.assertRaises(auth.Stop) as ctx2:
                    a.reserve(1, "deepseek_solve", "deepseek", auth.build_solve_body("deepseek"), now)
                self.assertEqual(ctx2.exception.args[0], "UNCERTAIN_OUTCOME_FROZEN")
            finally:
                a.close()

    def test_uncertain_transport_error_freezes_without_retry(self):
        now = lambda: datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)
        calls = 0

        def failing_post(provider, body):
            nonlocal calls
            calls += 1
            raise auth.Stop("TRANSPORT_ERROR")

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(_valid_env(), now_fn=now, post_fn=failing_post, receipt_dir=tmp)
            self.assertEqual(ctx.exception.args[0], "TRANSPORT_ERROR")
        self.assertEqual(calls, 1)

    def test_legacy_gates_and_policy_constants_unchanged(self):
        # policy.py global constants must remain unmodified.
        self.assertEqual(policy.CAP_MICRO, 2_000_000)
        self.assertEqual(policy.LEGACY_HOLD_MICRO, 210_000)
        self.assertEqual(policy.CANARY_LIMIT_MICRO, 10_000)

        # general_executor/lab_dispatch_authority.py MUST still refuse paid grants when legacy_held != 0.
        lab = LabAuthority(
            settled_micro_usd=957,
            legacy_held_micro_usd=210_000,
            quota_turns=1,
            fixture_tariff="deepseek-flash-peak-20261229-0.30-1.20",
        )
        try:
            payload = b"synthetic-fixture"
            intent = Intent(
                request_id="req-p5-legacy-check",
                owner="edmilsonalmeida-ai",
                mode=PAID,
                payload_sha256=hashlib.sha256(payload).hexdigest(),
                max_micro_usd=50_000,
                tariff_revision="deepseek-flash-peak-20261229-0.30-1.20",
            )
            expires = int(datetime.now(timezone.utc).timestamp()) + 600
            lab.approve_fixture(intent, intent.digest(), expires)
            with self.assertRaises(Denied):
                lab.reserve_before_transport_fixture(intent, "edmilsonalmeida-ai", payload)
        finally:
            lab.close()

    def test_prospective_isolation_no_legacy_paths_or_credentials(self):
        for fname in ("p5_authority.py", "p5_runner.py"):
            src = (CAND_DIR / fname).read_text(encoding="utf-8")
            for forbidden in (
                "e26_pilot_credit",
                "pilot8_history",
                "pilot8_windows_store",
                "DPAPI",
                "LOCALAPPDATA",
                "GENERAL_DEEPSEEK_API_KEY",
            ):
                self.assertNotIn(forbidden, src)

    def test_workflow_guards_and_exact_source_pins(self):
        raw = WORKFLOW_PATH.read_text(encoding="utf-8")
        for needle in (
            "workflow_dispatch:",
            "owner_gate_sha256:",
            "contents: read",
            "cancel-in-progress: false",
            "github.ref == 'refs/heads/main'",
            "github.repository_id == '1389293938'",
            "github.actor_id == '334182461'",
            "github.actor == github.repository_owner",
            "github.triggering_actor == github.actor",
            "github.run_attempt == '1'",
            "environment: lab",
            "runs-on: ubuntu-24.04",
            "timeout-minutes: 10",
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0",
            "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
            "secrets.GENERAL_LAB_P5_OPENAI_API_KEY",
            "secrets.GENERAL_LAB_P5_DEEPSEEK_API_KEY",
            "shell: python -I -B -S {0}",
        ):
            self.assertIn(needle, raw)

        auth_sha = hashlib.sha256((CAND_DIR / "p5_authority.py").read_bytes()).hexdigest()
        runner_sha = hashlib.sha256((CAND_DIR / "p5_runner.py").read_bytes()).hexdigest()
        self.assertIn(auth_sha, raw)
        self.assertIn(runner_sha, raw)


if __name__ == "__main__":
    unittest.main()
