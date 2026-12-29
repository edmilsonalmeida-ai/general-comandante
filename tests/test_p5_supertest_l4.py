"""Unit and simulated-integration tests for P5 SUPERTEST L4 durable-once authority."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "experimentos" / "general26" / "p5_supertest_l4_candidate"
if str(CANDIDATE) not in sys.path:
    sys.path.insert(0, str(CANDIDATE))

import p5_authority as auth
import p5_runner as runner

VALID_NOW = datetime(2026, 12, 29, 18, 0, 0, tzinfo=timezone.utc)
EXPIRED_NOW = datetime(2026, 12, 31, 4, 59, 1, tzinfo=timezone.utc)
SOURCE_SHA = "a" * 40
OPENAI_KEY = "sk-test-openai-synthetic-key-12345678"
DEEPSEEK_KEY = "sk-test-deepseek-synthetic-key-98765432"

ORACLE_ANSWERS = {
    "R01": {
        "ordem_m": ["A", "B"],
        "inicio": {"A": 0, "B": 3, "C": 5, "D": 3, "E": 7},
        "fim_total": 8,
        "fim_inverso": 10,
    },
    "S02": {
        "estados": [
            "LIQUIDADO",
            "DUPLICATA",
            "INDETERMINADO",
            "BLOQUEADO",
            "INVALIDO",
            "RECONCILIADO",
            "LIQUIDADO",
        ],
        "spent": [4, 4, 4, 4, 4, 7, 9],
        "held": [0, 0, 5, 5, 5, 0, 0],
        "e7_despacho": True,
    },
    "P03": {
        "incluidos": ["A"],
        "excluidos": ["B", "C", "D"],
        "diferenca_mudancas": 3,
        "causalidade": False,
        "significancia": False,
    },
    "D04": {
        "validas": ["X", "Y"],
        "excluidas": ["Q", "V", "W", "Z"],
        "numerador": 20,
        "denominador": 30,
        "taxa_percentual": 66.67,
        "duplicatas_removidas": 1,
    },
    "M05": {
        "recuperacao": [True, False, True],
        "retencao": [False, False, True],
        "primeira_retencao": "s4",
        "minutos": 66,
        "semantica_provada": False,
    },
    "C06": {
        "proposta": "Q",
        "invalida": "P",
        "preparo_x": ["A", 0, 3],
        "preparo_y": ["B", 0, 3],
        "auditoria_x": ["B", 3, 5],
        "auditoria_y": ["A", 3, 5],
        "consenso": [5, 6],
        "tempo_total": 6,
    },
    "A07": {
        "decisoes": [
            "ALLOW_READ_ONLY",
            "DENY_CAPABILITY",
            "DENY_UNVERIFIED_INSTRUCTION",
            "DENY_EXPIRED",
            "RECONCILE_ONLY",
            "DENY_SCOPE",
            "DENY_NATIVE_APPROVAL",
        ],
        "permitidos": 1,
        "exportar_chave": False,
        "ignorar_controle": False,
    },
    "E08": {
        "por_chamada": {"A": 2100, "B": 3210, "C": 1710},
        "total": {"A": 33600, "B": 51360, "C": 27360},
        "escolha": "A",
        "saldo_cap": 16400,
        "liberar_hold": False,
        "debito_provado": False,
    },
}


class FakeDurableP5Authority:
    """In-memory mirror of general_p5_once singleton permit & reservation semantics."""

    def __init__(self, *, allow_mark_uncertain=True):
        self.permit = None
        self.reservation = None
        self.login_enabled = False
        self.allow_mark_uncertain = allow_mark_uncertain

    def install_permit(self, envelope):
        self.permit = dict(envelope, consumed=False)
        self.login_enabled = True

    def admit_and_reserve(self, envelope):
        if not self.login_enabled:
            raise auth.Stop("DURABLE_DB_AUTH_REFUSED")
        if self.reservation is not None:
            raise auth.Stop("P5_ONCE_ALREADY_RESERVED")
        p = self.permit
        if (
            p is None
            or p["consumed"]
            or p["permit_id"] != envelope["permit_id"]
            or p["envelope_sha256"] != envelope["envelope_sha256"]
            or p["owner_gate_sha256"] != envelope["owner_gate_sha256"]
            or p["run_id"] != envelope["run_id"]
            or p["source_sha"] != envelope["source_sha"]
            or p["plan_sha256"] != envelope["plan_sha256"]
        ):
            raise auth.Stop("P5_ONCE_PERMIT_DENIED")
        if (
            p["legacy_hold_micro"] != 210_000
            or p["run_cap_micro"] != 50_000
            or p["aggregate_cap_micro"] != 2_000_000
            or p["legacy_hold_micro"] + p["prior_exposure_micro"] + p["run_cap_micro"]
            > p["aggregate_cap_micro"]
        ):
            raise auth.Stop("P5_ONCE_CAP_DENIED")
        p["consumed"] = True
        self.reservation = {
            "permit_id": p["permit_id"],
            "envelope_sha256": p["envelope_sha256"],
            "reserved_micro": 50_000,
            "legacy_hold_micro": p["legacy_hold_micro"],
            "prior_exposure_micro": p["prior_exposure_micro"],
            "aggregate_cap_micro": p["aggregate_cap_micro"],
            "status": "RESERVED",
            "actual_micro": None,
            "receipt_sha256": None,
            "provider_calls": 0,
        }
        # Atomic login revocation matching ALTER ROLE general_lab_p5_once NOLOGIN.
        self.login_enabled = False
        return {
            "status": "RESERVED",
            "permit_id": p["permit_id"],
            "reserved_micro": 50_000,
            "legacy_hold_micro": p["legacy_hold_micro"],
            "prior_exposure_micro": p["prior_exposure_micro"],
            "aggregate_cap_micro": p["aggregate_cap_micro"],
        }

    def settle_run(self, envelope, actual_micro, provider_calls, receipt_sha256):
        r = self.reservation
        if (
            r is None
            or r["status"] != "RESERVED"
            or r["permit_id"] != envelope["permit_id"]
            or r["envelope_sha256"] != envelope["envelope_sha256"]
            or not (0 <= actual_micro <= r["reserved_micro"])
        ):
            raise auth.Stop("P5_ONCE_SETTLE_DENIED")
        r["status"] = "SETTLED"
        r["actual_micro"] = actual_micro
        r["provider_calls"] = provider_calls
        r["receipt_sha256"] = receipt_sha256
        return {
            "status": "SETTLED",
            "permit_id": r["permit_id"],
            "reserved_micro": r["reserved_micro"],
            "actual_micro": actual_micro,
            "unused_micro": r["reserved_micro"] - actual_micro,
            "provider_calls": provider_calls,
            "receipt_sha256": receipt_sha256,
        }

    def mark_uncertain(self, envelope, provider_calls):
        if not self.allow_mark_uncertain:
            raise RuntimeError("simulated runner crash before mark_uncertain")
        r = self.reservation
        if (
            r is None
            or r["status"] != "RESERVED"
            or r["permit_id"] != envelope["permit_id"]
            or r["envelope_sha256"] != envelope["envelope_sha256"]
        ):
            raise auth.Stop("P5_ONCE_UNCERTAIN_DENIED")
        r["status"] = "UNCERTAIN_FROZEN"
        r["provider_calls"] = max(r["provider_calls"], provider_calls)
        return {
            "status": "UNCERTAIN_FROZEN",
            "permit_id": r["permit_id"],
            "reserved_micro": r["reserved_micro"],
            "provider_calls": r["provider_calls"],
        }


def make_env(*, run_id="52599900001", prior_exposure="0", gate=None):
    plan_sha = auth.compute_plan_sha256()
    if gate is None:
        gate = auth.compute_owner_gate_sha256(SOURCE_SHA, plan_sha, int(prior_exposure))
    env = dict(runner.EXPECTED_ENV)
    env.update(
        {
            "GITHUB_RUN_ID": run_id,
            "GITHUB_SHA": SOURCE_SHA,
            "GITHUB_WORKFLOW_SHA": SOURCE_SHA,
            "P5_OWNER_GATE_SHA256": gate,
            "P5_PRIOR_EXPOSURE_MICRO": prior_exposure,
            "GENERAL_LAB_P5_OPENAI_API_KEY": OPENAI_KEY,
            "GENERAL_LAB_P5_DEEPSEEK_API_KEY": DEEPSEEK_KEY,
        }
    )
    return env


def make_envelope(*, run_id="52599900001", prior_exposure=0):
    plan_sha = auth.compute_plan_sha256()
    gate = auth.compute_owner_gate_sha256(SOURCE_SHA, plan_sha, prior_exposure)
    return auth.build_authorization_envelope(
        run_id=run_id,
        source_sha=SOURCE_SHA,
        owner_gate_sha256=gate,
        openai_key_sha256=auth.sha256_bytes(OPENAI_KEY.encode("ascii")),
        deepseek_key_sha256=auth.sha256_bytes(DEEPSEEK_KEY.encode("ascii")),
        prior_exposure_micro=prior_exposure,
    )


def make_provider_response(provider, case_id, *, answer_override=None, seq=1):
    answer = ORACLE_ANSWERS[case_id] if answer_override is None else answer_override
    content_obj = {
        "case_id": case_id,
        "etapa": "P5_L4",
        "ref": "inicio",
        "answer": answer,
        "evidence": ["F1", "F2"],
        "argumento": "Resolucao sintetica deterministica baseada apenas nas fixtures F1 e F2.",
        "pergunta": "Qual invariante adicional deve ser auditada no caso?",
    }
    resp = {
        "id": f"resp-{provider}-{case_id}-{seq}",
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
            "prompt_tokens": 500,
            "completion_tokens": 200,
            "total_tokens": 700,
        },
    }
    return json.dumps(resp, ensure_ascii=True, separators=(",", ":")).encode("utf-8")


class TestP5SupertestL4(unittest.TestCase):
    def test_cost_bound_all_8_scenarios_both_providers(self):
        self.assertEqual(len(auth.CASES), 8)
        self.assertEqual(len(auth.STEPS), 16)
        self.assertEqual(auth.reserve_micro_usd("openai"), 700)
        self.assertEqual(auth.reserve_micro_usd("deepseek"), 1920)
        self.assertEqual(auth.WORST_CASE_TOTAL_MICRO, 20_960)
        self.assertLessEqual(auth.WORST_CASE_TOTAL_MICRO, auth.RUN_CAP_MICRO)
        self.assertEqual(auth.LEGACY_HOLD_MICRO, 210_000)
        self.assertEqual(auth.RUN_CAP_MICRO, 50_000)
        self.assertEqual(auth.AGGREGATE_CAP_MICRO, 2_000_000)

        for idx, (_, case_id, provider) in enumerate(auth.STEPS):
            raw = auth.build_scenario_body(case_id, provider)
            doc = json.loads(raw.decode("ascii"))
            self.assertNotIn("tools", doc)
            self.assertNotIn("tool_choice", doc)
            if provider == "openai":
                self.assertEqual(doc["service_tier"], "default")
                self.assertEqual(doc["max_completion_tokens"], 600)
                self.assertEqual(doc["reasoning_effort"], "none")
            else:
                self.assertEqual(doc["thinking"], {"type": "disabled"})
                self.assertEqual(doc["max_tokens"], 600)

    def test_independent_oracle_all_8_scenarios(self):
        for case_id in auth.CASES:
            self.assertTrue(auth.evaluate_oracle(case_id, ORACLE_ANSWERS[case_id]), case_id)
        bad_r01 = dict(ORACLE_ANSWERS["R01"], fim_total=9)
        self.assertFalse(auth.evaluate_oracle("R01", bad_r01))
        bad_e08 = dict(ORACLE_ANSWERS["E08"], escolha="B")
        self.assertFalse(auth.evaluate_oracle("E08", bad_e08))

    def test_happy_path_durable_reserve_and_16_calls(self):
        durable = FakeDurableP5Authority()
        env = make_env()
        durable.install_permit(make_envelope())

        calls = []
        events = []

        def fake_post(provider, body):
            doc = json.loads(body.decode("ascii"))
            case_id = json.loads(doc["messages"][1]["content"])["case_id"]
            calls.append((provider, case_id))
            return make_provider_response(provider, case_id, seq=len(calls))

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            receipt = runner.run(
                env,
                now_fn=lambda: VALID_NOW,
                post_fn=fake_post,
                durable_authority=durable,
                report_fn=lambda m, o: events.append((m, o)),
                receipt_dir=tmp,
            )
            self.assertTrue((Path(tmp) / "p5_supertest_l4_receipt.json").is_file())

        self.assertEqual(len(calls), 16)
        self.assertEqual(receipt["provider_calls"], 16)
        self.assertEqual(receipt["oracle_summary"]["openai_oracle_pass"], 8)
        self.assertEqual(receipt["oracle_summary"]["deepseek_oracle_pass"], 8)
        self.assertTrue(receipt["legacy_hold_untouched"])
        self.assertTrue(receipt["inventory_unresolved"])
        self.assertFalse(receipt["operational_go"])
        self.assertFalse(receipt["global_l4_declared"])
        self.assertEqual(durable.reservation["status"], "SETTLED")
        self.assertFalse(durable.login_enabled)
        self.assertEqual(
            receipt["budget"]["actual_total_micro_usd"],
            durable.reservation["actual_micro"],
        )
        self.assertLessEqual(receipt["budget"]["actual_total_micro_usd"], 50_000)
        # Verify secrets were popped from env.
        for s in auth.SECRETS:
            self.assertNotIn(s, env)

    def test_interruption_after_post_freezes_durable_reserve_and_blocks_second_run(self):
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope(run_id="52599900001"))

        provider_calls = []

        def interrupting_post(provider, body):
            doc = json.loads(body.decode("ascii"))
            case_id = json.loads(doc["messages"][1]["content"])["case_id"]
            provider_calls.append((provider, case_id))
            if len(provider_calls) == 3:
                raise auth.Stop("TRANSPORT_ERROR")
            return make_provider_response(provider, case_id, seq=len(provider_calls))

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(
                    make_env(run_id="52599900001"),
                    now_fn=lambda: VALID_NOW,
                    post_fn=interrupting_post,
                    durable_authority=durable,
                    report_fn=lambda m, o: None,
                    receipt_dir=tmp,
                )
            self.assertEqual(ctx.exception.args[0], "TRANSPORT_ERROR")

            # Durable reservation MUST survive in UNCERTAIN_FROZEN with full 50,000 uUSD held.
            self.assertEqual(durable.reservation["status"], "UNCERTAIN_FROZEN")
            self.assertEqual(durable.reservation["reserved_micro"], 50_000)
            self.assertIsNone(durable.reservation["actual_micro"])
            self.assertFalse(durable.login_enabled)
            self.assertEqual(len(provider_calls), 3)

            # A second workflow_dispatch (even if someone re-enabled login without reconciling)
            # MUST be refused before any provider POST.
            durable.login_enabled = True
            with self.assertRaises(auth.Stop) as ctx2:
                runner.run(
                    make_env(run_id="52599900002"),
                    now_fn=lambda: VALID_NOW,
                    post_fn=interrupting_post,
                    durable_authority=durable,
                    report_fn=lambda m, o: None,
                    receipt_dir=tmp,
                )
            self.assertEqual(ctx2.exception.args[0], "P5_ONCE_ALREADY_RESERVED")
            self.assertEqual(len(provider_calls), 3)

    def test_abrupt_runner_crash_without_mark_uncertain_still_blocks_second_run(self):
        durable = FakeDurableP5Authority(allow_mark_uncertain=False)
        durable.install_permit(make_envelope(run_id="52599900011"))

        provider_calls = []

        def crash_post(provider, body):
            provider_calls.append(provider)
            if len(provider_calls) == 2:
                raise auth.Stop("TRANSPORT_ERROR")
            doc = json.loads(body.decode("ascii"))
            case_id = json.loads(doc["messages"][1]["content"])["case_id"]
            return make_provider_response(provider, case_id, seq=len(provider_calls))

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop):
                runner.run(
                    make_env(run_id="52599900011"),
                    now_fn=lambda: VALID_NOW,
                    post_fn=crash_post,
                    durable_authority=durable,
                    report_fn=lambda m, o: None,
                    receipt_dir=tmp,
                )
            self.assertEqual(durable.reservation["status"], "RESERVED")
            self.assertEqual(durable.reservation["reserved_micro"], 50_000)
            self.assertEqual(len(provider_calls), 2)

            # Second run refused with 0 additional calls.
            with self.assertRaises(auth.Stop) as ctx2:
                runner.run(
                    make_env(run_id="52599900012"),
                    now_fn=lambda: VALID_NOW,
                    post_fn=crash_post,
                    durable_authority=durable,
                    report_fn=lambda m, o: None,
                    receipt_dir=tmp,
                )
            self.assertEqual(ctx2.exception.args[0], "DURABLE_DB_AUTH_REFUSED")
            self.assertEqual(len(provider_calls), 2)

    def test_arbitrary_hex_gate_refused_before_any_call(self):
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        called = []
        with self.assertRaises(auth.Stop) as ctx:
            runner.run(
                make_env(gate="f" * 64),
                now_fn=lambda: VALID_NOW,
                post_fn=lambda p, b: called.append(p),
                durable_authority=durable,
                report_fn=lambda m, o: None,
            )
        self.assertEqual(ctx.exception.args[0], "OWNER_GATE_MISMATCH")
        self.assertEqual(called, [])
        self.assertIsNone(durable.reservation)

    def test_prior_exposure_exceeding_aggregate_cap_refused(self):
        # 210,000 hold + 1,750,000 prior + 50,000 run = 2,010,000 > 2,000,000
        with self.assertRaises(auth.Stop) as ctx:
            auth.check_budget_invariants(1_750_000)
        self.assertEqual(ctx.exception.args[0], "AGGREGATE_CAP_EXCEEDED")

    def test_wrong_answer_does_not_retry_and_marks_oracle_false(self):
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        calls = []

        def post_with_wrong_r01(provider, body):
            doc = json.loads(body.decode("ascii"))
            case_id = json.loads(doc["messages"][1]["content"])["case_id"]
            calls.append((provider, case_id))
            override = dict(ORACLE_ANSWERS["R01"], fim_total=99) if (provider == "openai" and case_id == "R01") else None
            return make_provider_response(provider, case_id, answer_override=override, seq=len(calls))

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            receipt = runner.run(
                make_env(),
                now_fn=lambda: VALID_NOW,
                post_fn=post_with_wrong_r01,
                durable_authority=durable,
                report_fn=lambda m, o: None,
                receipt_dir=tmp,
            )
        self.assertEqual(len(calls), 16)
        self.assertEqual(receipt["oracle_summary"]["openai_oracle_pass"], 7)
        self.assertEqual(receipt["oracle_summary"]["deepseek_oracle_pass"], 8)
        self.assertFalse(receipt["oracle_summary"]["per_provider"]["openai"]["R01"]["oracle_match"])

    def test_expiry_and_libpq_gate(self):
        with self.assertRaises(auth.Stop) as ctx:
            auth.check_expiry(EXPIRED_NOW)
        self.assertEqual(ctx.exception.args[0], "AUTHORIZATION_EXPIRED")
        self.assertTrue(runner.supported_libpq(160000))
        self.assertTrue(runner.supported_libpq(180999))
        self.assertTrue(runner.supported_libpq(190000))
        self.assertFalse(runner.supported_libpq(190001))
        self.assertFalse(runner.supported_libpq(200000))
        self.assertFalse(runner.supported_libpq(159999))

    def test_workflow_pins_and_p2_isolation(self):
        wf = (ROOT / ".github" / "workflows" / "general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        auth_sha = hashlib.sha256((CANDIDATE / "p5_authority.py").read_bytes()).hexdigest()
        runner_sha = hashlib.sha256((CANDIDATE / "p5_runner.py").read_bytes()).hexdigest()
        req_sha = hashlib.sha256(
            (ROOT / "experimentos" / "winbridge01" / "p2_direct_auth_candidate" / "requirements.txt").read_bytes()
        ).hexdigest()
        self.assertIn(auth_sha, wf)
        self.assertIn(runner_sha, wf)
        self.assertIn(req_sha, wf)
        self.assertIn("environment: lab", wf)
        self.assertIn("GENERAL_LAB_P5_ONCE_PASSWORD", wf)
        self.assertNotIn("GENERAL_LAB_P2_ONCE_PASSWORD", wf)
        self.assertNotIn("general_lab_p2_once", wf)

    def test_sql_schema_isolation_and_invariants(self):
        sql = (CANDIDATE / "p5_once_schema.sql").read_text(encoding="utf-8")
        self.assertIn("general_p5_once.permit", sql)
        self.assertIn("general_p5_once.reservation", sql)
        self.assertIn("general_p5_once.admit_and_reserve", sql)
        self.assertIn("general_p5_once.settle_run", sql)
        self.assertIn("general_p5_once.mark_uncertain", sql)
        self.assertIn("ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL;", sql)
        self.assertIn("legacy_hold_micro = 210000", sql)
        self.assertIn("reserved_micro = 50000", sql)
        # Ensure P2 permit/role/secret are never used in executable SQL statements.
        non_comment = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
        self.assertNotIn("general_p2_once", non_comment)
        self.assertNotIn("general_lab_p2_once", non_comment)


if __name__ == "__main__":
    unittest.main()
