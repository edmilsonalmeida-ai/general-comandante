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
        self.call_evidence = []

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

    def record_call_evidence(self, envelope, step_index, evidence_canonical, evidence_sha256):
        r = self.reservation
        if (
            r is None
            or r["status"] != "RESERVED"
            or r["permit_id"] != envelope["permit_id"]
            or r["envelope_sha256"] != envelope["envelope_sha256"]
            or step_index != len(self.call_evidence)
            or hashlib.sha256(evidence_canonical.encode("ascii")).hexdigest() != evidence_sha256
        ):
            raise auth.Stop("P5_ONCE_EVIDENCE_DENIED")
        self.call_evidence.append(json.loads(evidence_canonical))
        return {
            "status": "RESERVED",
            "permit_id": r["permit_id"],
            "reserved_micro": r["reserved_micro"],
            "step_index": step_index,
            "evidence_sha256": evidence_sha256,
        }

    def settle_run(
        self,
        envelope,
        actual_micro,
        provider_calls,
        receipt_sha256,
        evidence_canonical,
        evidence_sha256,
    ):
        r = self.reservation
        if (
            r is None
            or r["status"] != "RESERVED"
            or r["permit_id"] != envelope["permit_id"]
            or r["envelope_sha256"] != envelope["envelope_sha256"]
            or not (0 <= actual_micro <= r["reserved_micro"])
            or provider_calls != 21
            or len(self.call_evidence) != 21
            or receipt_sha256 != evidence_sha256
            or hashlib.sha256(evidence_canonical.encode("ascii")).hexdigest() != evidence_sha256
        ):
            raise auth.Stop("P5_ONCE_SETTLE_DENIED")
        # Observations only: reserved_micro is never modified.
        r["status"] = "SETTLED_PENDING_AUDIT"
        r["actual_micro"] = actual_micro
        r["provider_calls"] = provider_calls
        r["receipt_sha256"] = receipt_sha256
        return {
            "status": "SETTLED_PENDING_AUDIT",
            "permit_id": r["permit_id"],
            "reserved_micro": r["reserved_micro"],
            "observed_actual_micro": actual_micro,
            "observed_unused_micro_pending_audit": r["reserved_micro"] - actual_micro,
            "provider_calls": provider_calls,
            "receipt_sha256": receipt_sha256,
            "evidence_sha256": evidence_sha256,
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
        deepseek_key_sha256=auth.sha256_bytes(DEEPSEEK_KEY.encode("ascii")),
        prior_exposure_micro=prior_exposure,
    )


AUTH_SENTINEL = "AUTH_SENTINEL_TOKEN_DO_NOT_LEAK_424242"
FAKE_THREAD_ID = "01a25c7c-0409-79b1-8c06-a6a46ea01ded"


def write_fake_rollout(codex_home, thread_id, model, *, reroute=False):
    cwd = "C:\\Users\\someone\\secret-dir"
    day = Path(codex_home) / "sessions" / "2026" / "12" / "29"
    day.mkdir(parents=True, exist_ok=True)
    lines = [
        {"timestamp": "2026-12-29T16:00:00Z", "type": "session_meta",
         "payload": {"id": thread_id, "session_id": thread_id, "cwd": cwd,
                      "originator": "codex_exec", "cli_version": "0.104.0", "model_provider": "openai"}},
        {"timestamp": "2026-12-29T16:00:00Z", "type": "event_msg",
         "payload": {"type": "session_configured", "session_id": thread_id, "thread_id": thread_id,
                      "model": model, "model_provider_id": "openai"}},
        {"timestamp": "2026-12-29T16:00:01Z", "type": "turn_context",
         "payload": {"cwd": cwd, "model": model}},
        {"timestamp": "2026-12-29T16:00:02Z", "type": "response_item",
         "payload": {"type": "message", "text": "ROLLOUT_FREE_TEXT_SENTINEL"}},
    ]
    if reroute:
        lines.append({"timestamp": "2026-12-29T16:00:03Z", "type": "event_msg",
                      "payload": {"type": "model_reroute", "from_model": model,
                                   "to_model": "gpt-5.2", "reason": "high_risk_cyber_activity"}})
    path = day / f"rollout-2026-12-29T16-00-00-{thread_id}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def make_codex_envelope(
    content_obj,
    *,
    seq=1,
    model="gpt-5.5",
    inp=500,
    out=200,
    returncode=0,
    include_model=True,
    include_usage=True,
    extra_events=None,
    stderr="",
    pinned_model=None,
    rollout="found",
    rollout_models=None,
    session_configured_models=(),
    rerouted=False,
    meta_id=None,
):
    h = hashlib.sha256(
        (json.dumps(content_obj, sort_keys=True, ensure_ascii=True) + f":{seq}").encode("ascii")
    ).hexdigest()
    sid = f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"
    # Upstream `codex exec --json` thread.started carries only thread_id (no model).
    ev_start = {"type": "thread.started", "thread_id": sid}
    events = [
        ev_start,
        {"type": "turn.started"},
        {
            "type": "item.completed",
            "item": {
                "type": "agent_message",
                "text": json.dumps(content_obj, ensure_ascii=True, separators=(",", ":")),
            },
        },
    ]
    if extra_events:
        events.extend(extra_events)
    if include_usage:
        events.append(
            {"type": "turn.completed", "usage": {"input_tokens": inp, "output_tokens": out}}
        )
    else:
        events.append({"type": "turn.completed"})
    stdout = "\n".join(json.dumps(e, ensure_ascii=True, separators=(",", ":")) for e in events)
    if rollout_models is None:
        rollout_models = [model] if (include_model and model is not None) else []
    if rollout == "found":
        evidence = {
            "status": "FOUND",
            "thread_id": sid,
            "session_meta_ids": [meta_id or sid],
            "turn_context_models": list(rollout_models),
            "session_configured_models": list(session_configured_models),
            "token_usage_record_models": [],
            "session_meta_count": 1,
            "model_rerouted": rerouted,
            "rollout_sha256": hashlib.sha256(("rollout:" + sid).encode("ascii")).hexdigest(),
        }
    elif rollout == "missing":
        evidence = {
            "status": "MISSING",
            "thread_id": sid,
            "session_meta_ids": [],
            "turn_context_models": [],
            "session_configured_models": [],
            "token_usage_record_models": [],
            "session_meta_count": 0,
            "model_rerouted": False,
            "rollout_sha256": None,
        }
    else:
        evidence = None
    env_obj = {
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "codex_cli_version": "0.104.0",
        "pinned_model": auth.CODEX_PINNED_MODEL if pinned_model is None else pinned_model,
        "rollout_model_evidence": evidence,
        "auth_restore_status": "UNCHANGED",
    }
    return auth.canonical_json(env_obj)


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
    if provider == "openai":
        return make_codex_envelope(content_obj, seq=seq)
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


def make_dialogue_response(provider, user, *, seq=1, mutate=None):
    stage = user["stage"]
    content_obj = {
        "stage": stage,
        "turn_id": user["turn_id"],
        "addresses": user["addresses"],
        "prior_output_sha256": user["prior_output_sha256"],
        "decisoes": dict(auth.DIALOGUE_EXPECTED),
        "challenge": (
            {"kind": "evidence", "question": "Qual fato sintetico sustenta a decisao sobre o lote C?"}
            if stage in auth.CHALLENGE_STAGES
            else None
        ),
        "note": "Turno sintetico deterministico encadeado ao turno anterior pelo digest.",
    }
    if mutate is not None:
        mutate(content_obj)
    if provider == "openai":
        return make_codex_envelope(content_obj, seq=100 + seq)
    resp = {
        "id": f"resp-{provider}-{user['turn_id']}-{seq}",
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
        "usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700},
    }
    return json.dumps(resp, ensure_ascii=True, separators=(",", ":")).encode("utf-8")


def _extract_user_from_body(provider, body):
    doc = json.loads(body.decode("ascii"))
    if provider == "openai":
        return json.loads(doc["user_content"])
    return json.loads(doc["messages"][1]["content"])


def make_any_response(provider, body, *, seq=1, scenario_override=None, dialogue_mutate=None):
    """Answer either a scenario request or a dialogue turn request."""
    user = _extract_user_from_body(provider, body)
    if "turn_id" in user:
        return make_dialogue_response(provider, user, seq=seq, mutate=dialogue_mutate), ("dialogue", user["turn_id"])
    override = scenario_override(provider, user["case_id"]) if scenario_override else None
    return (
        make_provider_response(provider, user["case_id"], answer_override=override, seq=seq),
        ("scenario", user["case_id"]),
    )


class TestP5SupertestL4(unittest.TestCase):
    def test_cost_bound_all_8_scenarios_both_providers(self):
        self.assertEqual(len(auth.CASES), 8)
        self.assertEqual(len(auth.STEPS), 21)
        self.assertEqual(len(auth.SCENARIO_STEPS), 16)
        self.assertEqual(len(auth.DIALOGUE_STEPS), 5)
        self.assertEqual(auth.INPUT_TOKEN_CEILING, 9_216)
        self.assertEqual(auth.OUTPUT_MAX_TOKENS, 500)
        self.assertEqual(auth.reserve_micro_usd("openai"), 0)
        self.assertEqual(auth.reserve_micro_usd("deepseek"), 3_365)
        self.assertEqual(auth.SCENARIO_WORST_CASE_MICRO, 26_920)
        self.assertEqual(auth.DIALOGUE_WORST_CASE_MICRO, 6_730)
        self.assertEqual(auth.WORST_CASE_TOTAL_MICRO, 33_650)
        self.assertEqual(auth.TOTAL_CALLS, 21)
        self.assertLessEqual(auth.WORST_CASE_TOTAL_MICRO, auth.RUN_CAP_MICRO)
        self.assertEqual(auth.LEGACY_HOLD_MICRO, 210_000)
        self.assertEqual(auth.RUN_CAP_MICRO, 50_000)
        self.assertEqual(auth.AGGREGATE_CAP_MICRO, 2_000_000)

        for idx, (_, case_id, provider) in enumerate(auth.SCENARIO_STEPS):
            raw = auth.build_scenario_body(case_id, provider)
            doc = json.loads(raw.decode("ascii"))
            self.assertNotIn("tools", doc)
            self.assertNotIn("tool_choice", doc)
            if provider == "openai":
                self.assertEqual(doc["transport"], "codex_chatgpt_plus_quota")
                self.assertEqual(doc["billing_mode"], "chatgpt_login")
                self.assertEqual(doc["gpt_billing_evidence"], "QUOTA_SESSION_ONLY")
                self.assertIs(doc["fallback_to_openai_api"], False)
                self.assertEqual(doc["output_max_tokens"], 500)
                self.assertEqual(doc["reasoning_effort"], "low")
            else:
                self.assertEqual(doc["thinking"], {"type": "disabled"})
                self.assertEqual(doc["max_tokens"], 500)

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
            raw, tag = make_any_response(provider, body, seq=len(calls) + 1)
            calls.append((provider,) + tag)
            return raw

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

        self.assertEqual(len(calls), 21)
        self.assertEqual(receipt["provider_calls"], 21)
        self.assertEqual(receipt["scenario_calls"], 16)
        self.assertEqual(len(durable.call_evidence), 21)
        self.assertEqual(durable.reservation["reserved_micro"], 50_000)
        self.assertTrue(receipt["dialogue"]["checks"]["dialogue_checks_pass"])
        self.assertEqual(receipt["oracle_summary"]["openai_oracle_pass"], 8)
        self.assertEqual(receipt["oracle_summary"]["deepseek_oracle_pass"], 8)
        self.assertTrue(receipt["legacy_hold_untouched"])
        self.assertTrue(receipt["inventory_unresolved"])
        self.assertFalse(receipt["operational_go"])
        self.assertFalse(receipt["global_l4_declared"])
        self.assertEqual(durable.reservation["status"], "SETTLED_PENDING_AUDIT")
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
            case_id = _extract_user_from_body(provider, body)["case_id"]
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
            case_id = _extract_user_from_body(provider, body)["case_id"]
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
            calls.append(provider)
            raw, tag = make_any_response(
                provider,
                body,
                seq=len(calls),
                scenario_override=lambda p, c: dict(ORACLE_ANSWERS["R01"], fim_total=99)
                if (p == "openai" and c == "R01")
                else None,
            )
            return raw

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
        self.assertEqual(len(calls), 21)
        self.assertEqual(receipt["oracle_summary"]["openai_oracle_pass"], 7)
        self.assertEqual(receipt["oracle_summary"]["deepseek_oracle_pass"], 8)
        self.assertFalse(receipt["oracle_summary"]["per_provider"]["openai"]["R01"]["oracle_match"])

    def test_expiry_and_libpq_gate(self):
        with self.assertRaises(auth.Stop) as ctx:
            auth.check_expiry(EXPIRED_NOW)
        self.assertEqual(ctx.exception.args[0], "AUTHORIZATION_EXPIRED")
        self.assertTrue(runner.supported_libpq(180007))
        self.assertFalse(runner.supported_libpq(180006))
        self.assertFalse(runner.supported_libpq(190000))
        self.assertFalse(runner.supported_libpq(159999))

    def test_workflow_pins_and_p2_isolation(self):
        wf = (ROOT / ".github" / "workflows" / "general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        auth_sha = hashlib.sha256((CANDIDATE / "p5_authority.py").read_bytes()).hexdigest()
        runner_sha = hashlib.sha256((CANDIDATE / "p5_runner.py").read_bytes()).hexdigest()
        self.assertIn(auth_sha, wf)
        self.assertIn(runner_sha, wf)
        self.assertIn("environment: lab", wf)
        self.assertIn("[self-hosted, Windows, X64, general-lab]", wf)
        self.assertIn("shell: python.exe -I -B -S {0}", wf)
        self.assertIn("GENERAL_LAB_P5_ONCE_PASSWORD", wf)
        self.assertIn("GENERAL_LAB_P5_DEEPSEEK_API_KEY", wf)
        self.assertNotIn("secrets.GENERAL_LAB_P5_OPENAI_API_KEY", wf)
        self.assertNotIn("GENERAL_LAB_P2_ONCE_PASSWORD", wf)
        self.assertNotIn("general_lab_p2_once", wf)

    def test_sql_schema_isolation_and_invariants(self):
        sql = (CANDIDATE / "p5_once_schema.sql").read_text(encoding="utf-8")
        self.assertIn("general_p5_once.permit", sql)
        self.assertIn("general_p5_once.reservation", sql)
        self.assertIn("general_p5_once.admit_and_reserve", sql)
        self.assertIn("general_p5_once.settle_run", sql)
        self.assertIn("general_p5_once.mark_uncertain", sql)
        self.assertIn("general_p5_once.record_call_evidence", sql)
        self.assertIn("general_p5_once.owner_close_after_audit", sql)
        self.assertIn("ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL;", sql)
        self.assertIn("legacy_hold_micro = 210000", sql)
        self.assertIn("reserved_micro = 50000", sql)
        # Ensure P2 permit/role/secret are never used in executable SQL statements.
        non_comment = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
        self.assertNotIn("general_p2_once", non_comment)
        self.assertNotIn("general_lab_p2_once", non_comment)


if __name__ == "__main__":
    unittest.main()


class TestP5ReservationAuditAndDialogue(unittest.TestCase):
    SQL = CANDIDATE / "p5_once_schema.sql"

    def _run(self, durable, post, tmp, run_id="52599900001"):
        return runner.run(
            make_env(run_id=run_id),
            now_fn=lambda: VALID_NOW,
            post_fn=post,
            durable_authority=durable,
            report_fn=lambda m, o: None,
            receipt_dir=tmp,
        )

    def test_settle_records_observations_and_never_changes_reserved_micro(self):
        import tempfile

        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        with tempfile.TemporaryDirectory() as tmp:
            receipt = self._run(durable, lambda p, b: make_any_response(p, b)[0], tmp)
        r = durable.reservation
        self.assertEqual(r["status"], "SETTLED_PENDING_AUDIT")
        self.assertEqual(r["reserved_micro"], 50_000)
        self.assertEqual(receipt["durable_settlement"]["reserved_micro_usd"], 50_000)
        self.assertTrue(receipt["durable_settlement"]["release_requires_owner_audit"])
        self.assertTrue(receipt["budget"]["reservation_kept_intact_pending_audit"])
        self.assertEqual(
            receipt["budget"]["observed_unused_micro_pending_audit"],
            50_000 - receipt["budget"]["actual_total_micro_usd"],
        )
        self.assertNotIn("unused_micro_usd", receipt["durable_settlement"])
        # Even after the receipt is recorded, a second dispatch stays blocked.
        durable.login_enabled = True
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                self._run(durable, lambda p, b: make_any_response(p, b)[0], tmp, run_id="52599900002")
        self.assertEqual(ctx.exception.args[0], "P5_ONCE_ALREADY_RESERVED")
        self.assertEqual(durable.reservation["reserved_micro"], 50_000)

    def test_crash_after_settle_before_evidence_file_keeps_full_reservation(self):
        import tempfile
        from unittest import mock

        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(Path, "write_bytes", side_effect=OSError("simulated crash")):
                with self.assertRaises(BaseException):
                    self._run(durable, lambda p, b: make_any_response(p, b)[0], tmp)
            self.assertFalse((Path(tmp) / "p5_supertest_l4_receipt.json").exists())
        r = durable.reservation
        self.assertEqual(r["reserved_micro"], 50_000)
        self.assertIn(r["status"], ("RESERVED", "SETTLED_PENDING_AUDIT", "UNCERTAIN_FROZEN"))
        # Evidence survives in the durable store even though the artifact was never written.
        self.assertEqual(len(durable.call_evidence), 21)
        durable.login_enabled = True
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                self._run(durable, lambda p, b: make_any_response(p, b)[0], tmp, run_id="52599900003")
        self.assertEqual(ctx.exception.args[0], "P5_ONCE_ALREADY_RESERVED")

    def test_dialogue_five_turn_ordering_and_context_chaining(self):
        import tempfile

        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        seen = []

        def post(provider, body):
            user = _extract_user_from_body(provider, body)
            if "turn_id" in user:
                seen.append((provider, user["turn_id"], user["stage"], user["addresses"], user["prior_turn_output"]))
            return make_any_response(provider, body, seq=len(seen) + 1)[0]

        with tempfile.TemporaryDirectory() as tmp:
            receipt = self._run(durable, post, tmp)
        self.assertEqual(
            [(p, t, s) for p, t, s, _, _ in seen],
            [
                ("openai", "T1", "proposta"),
                ("deepseek", "T2", "questionamento"),
                ("openai", "T3", "revisao"),
                ("deepseek", "T4", "contestacao"),
                ("openai", "T5", "sintese"),
            ],
        )
        self.assertIsNone(seen[0][3])
        self.assertIsNone(seen[0][4])
        # Public receipt has NO free text (objective_projection lives only in private Neon call_evidence).
        for pub_t in receipt["dialogue"]["turns"]:
            self.assertNotIn("objective_projection", pub_t)
            self.assertNotIn("note", pub_t)
        turns = [
            durable.call_evidence[16 + i]["objective_projection"]
            for i in range(5)
        ]
        for i in range(1, 5):
            self.assertEqual(seen[i][3], f"T{i}")
            # The prior turn output is passed explicitly and matches the recorded projection.
            self.assertEqual(seen[i][4], turns[i - 1])
            self.assertEqual(turns[i]["addresses"], f"T{i}")
            self.assertEqual(
                turns[i]["prior_output_sha256"],
                hashlib.sha256(auth.canonical_json(turns[i - 1])).hexdigest(),
            )
        checks = receipt["dialogue"]["checks"]
        self.assertTrue(checks["order_ok"])
        self.assertTrue(checks["references_previous_turn_ok"])
        self.assertTrue(checks["contestation_happened"])
        self.assertFalse(receipt["global_l4_declared"])

    def test_dialogue_broken_chain_or_missing_contestation_stops_and_freezes(self):
        import tempfile

        for mutate, code in (
            (lambda c: c.__setitem__("addresses", "T1") if c["turn_id"] == "T4" else None, "DIALOGUE_CHAIN_BROKEN"),
            (lambda c: c.__setitem__("challenge", None) if c["stage"] == "contestacao" else None, "DIALOGUE_CHALLENGE_MISSING"),
        ):
            durable = FakeDurableP5Authority()
            durable.install_permit(make_envelope())
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(auth.Stop) as ctx:
                    self._run(
                        durable,
                        lambda p, b: make_any_response(p, b, dialogue_mutate=mutate)[0],
                        tmp,
                    )
            self.assertEqual(ctx.exception.args[0], code)
            self.assertEqual(durable.reservation["status"], "UNCERTAIN_FROZEN")
            self.assertEqual(durable.reservation["reserved_micro"], 50_000)

    def test_crash_mid_dialogue_keeps_reservation_and_blocks_second_run(self):
        import tempfile

        durable = FakeDurableP5Authority(allow_mark_uncertain=False)
        durable.install_permit(make_envelope())
        calls = []

        def post(provider, body):
            calls.append(provider)
            if len(calls) == 19:  # third dialogue turn (contest... revisao)
                raise KeyboardInterrupt("simulated runner death mid-dialogue")
            return make_any_response(provider, body, seq=len(calls))[0]

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(BaseException):
                self._run(durable, post, tmp)
        self.assertEqual(len(calls), 19)
        self.assertEqual(durable.reservation["status"], "RESERVED")
        self.assertEqual(durable.reservation["reserved_micro"], 50_000)
        self.assertEqual(len(durable.call_evidence), 18)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                self._run(durable, post, tmp, run_id="52599900004")
        self.assertEqual(ctx.exception.args[0], "DURABLE_DB_AUTH_REFUSED")
        self.assertEqual(len(calls), 19)
        self.assertEqual(durable.reservation["reserved_micro"], 50_000)

    def test_usage_divergence_stops_and_conserves_reservation(self):
        import tempfile

        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())

        def post(provider, body):
            resp = make_any_response(provider, body)[0]
            if provider == "deepseek":
                raw = json.loads(resp)
                raw["usage"] = {"prompt_tokens": 9_500, "completion_tokens": 200, "total_tokens": 9_700}
                return json.dumps(raw).encode("utf-8")
            return resp

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                self._run(durable, post, tmp)
        self.assertEqual(ctx.exception.args[0], "USAGE_ABOVE_BOUND")
        self.assertEqual(durable.reservation["status"], "UNCERTAIN_FROZEN")
        self.assertEqual(durable.reservation["reserved_micro"], 50_000)

    def test_static_sql_reservation_and_privilege_invariants(self):
        import re

        sql = self.SQL.read_text(encoding="utf-8")
        code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
        self.assertNotIn("IF NOT EXISTS", code)
        self.assertNotIn("OR REPLACE", code)
        funcs = re.findall(
            r"CREATE FUNCTION general_p5_once\.(\w+)\(.*?\$function\$(.*?)\$function\$;", code, re.S
        )
        names = [n for n, _ in funcs]
        self.assertEqual(
            sorted(names),
            sorted(["admit_and_reserve", "record_call_evidence", "settle_run", "mark_uncertain", "owner_close_after_audit"]),
        )
        headers = re.findall(r"CREATE FUNCTION general_p5_once\.\w+\(.*?AS \$function\$", code, re.S)
        self.assertEqual(len(headers), 5)
        for h in headers:
            self.assertIn("SECURITY DEFINER", h)
            self.assertIn("SET search_path = pg_catalog, pg_temp", h)
        for name, body in funcs:
            # No function updates reserved_micro.
            for upd in re.findall(r"UPDATE general_p5_once\.reservation(.*?)WHERE", body, re.S):
                self.assertNotRegex(upd, r"(^|[\s,])reserved_micro\s*=", name)
            self.assertNotRegex(body, r"DELETE\s+FROM", name)
        for sig in (
            "admit_and_reserve(text, text, text, text, text, text)",
            "record_call_evidence(text, text, text, integer, text, text)",
            "settle_run(text, text, text, bigint, integer, text, text, text)",
            "mark_uncertain(text, text, integer)",
            "owner_close_after_audit(text, bigint)",
        ):
            self.assertRegex(code, r"REVOKE ALL ON FUNCTION general_p5_once\." + re.escape(sig) + r" FROM PUBLIC")
            self.assertIn(f"ALTER FUNCTION general_p5_once.{sig} OWNER TO general_lab_owner;", code)
        grants = re.findall(r"GRANT EXECUTE ON FUNCTION general_p5_once\.(\w+)\(.*?\) TO (\w+);", code)
        self.assertNotIn("owner_close_after_audit", [g[0] for g in grants])
        self.assertTrue(all(role == "general_lab_p5_once" for _, role in grants))
        self.assertIn(
            "REVOKE ALL ON FUNCTION general_p5_once.owner_close_after_audit(text, bigint) FROM PUBLIC, general_lab_p5_once;",
            code,
        )
        self.assertIn("session_user <> 'general_lab_owner'", dict(funcs)["owner_close_after_audit"])
        self.assertNotIn("'SETTLED'", code)
        self.assertIn("'SETTLED_PENDING_AUDIT'", code)
        self.assertNotIn("unused_micro bigint", code)
        self.assertIn("observed_unused_micro_pending_audit", code)
        self.assertIn("admission_backend_pid = pg_catalog.pg_backend_pid()", dict(funcs)["settle_run"])
        self.assertIn("admission_fence_sha256 = pg_catalog.encode", dict(funcs)["settle_run"])
        self.assertNotIn("pg_stat_activity", code)
        self.assertIn("ALTER ROLE general_lab_p5_once NOLOGIN PASSWORD NULL;", dict(funcs)["admit_and_reserve"])


class TestP5CodexQuotaAndSanitization(unittest.TestCase):
    def test_openai_api_key_forbidden_and_not_required(self):
        import tempfile

        env = make_env()
        self.assertNotIn("GENERAL_LAB_P5_OPENAI_API_KEY", env)
        self.assertEqual(auth.PROVIDER_SECRETS, ("GENERAL_LAB_P5_DEEPSEEK_API_KEY",))
        env_with_openai = dict(env, GENERAL_LAB_P5_OPENAI_API_KEY="sk-openai-forbidden-0123456789")
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(
                    env_with_openai,
                    now_fn=lambda: VALID_NOW,
                    post_fn=lambda p, b: make_any_response(p, b)[0],
                    durable_authority=durable,
                    report_fn=lambda m, o: None,
                    receipt_dir=tmp,
                )
        self.assertEqual(ctx.exception.args[0], "OPENAI_API_KEY_FORBIDDEN")
        self.assertIsNone(durable.reservation)

    def test_codex_failure_modes_freeze_reservation_with_zero_fallback(self):
        import tempfile

        cases = [
            ("nonzero_exit", lambda obj: make_codex_envelope(obj, returncode=1), "CODEX_EXIT_NONZERO"),
            ("missing_model", lambda obj: make_codex_envelope(obj, include_model=False), "CODEX_MODEL_UNREPORTED"),
            ("missing_usage", lambda obj: make_codex_envelope(obj, include_usage=False), "CODEX_USAGE_UNREPORTED"),
            ("disallowed_model", lambda obj: make_codex_envelope(obj, model="claude-3-opus"), "MODEL_MISMATCH"),
            (
                "external_tool_used",
                lambda obj: make_codex_envelope(
                    obj,
                    extra_events=[{"type": "item.completed", "item": {"type": "command_execution"}}],
                ),
                "CODEX_TOOL_USE_DETECTED",
            ),
        ]
        for label, builder, expected_code in cases:
            with self.subTest(label=label):
                durable = FakeDurableP5Authority()
                durable.install_permit(make_envelope())
                calls = []

                def post(provider, body):
                    calls.append(provider)
                    if provider == "openai":
                        return builder({"case_id": "R01"})
                    return make_any_response(provider, body)[0]

                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(auth.Stop) as ctx:
                        runner.run(
                            make_env(),
                            now_fn=lambda: VALID_NOW,
                            post_fn=post,
                            durable_authority=durable,
                            report_fn=lambda m, o: None,
                            receipt_dir=tmp,
                        )
                self.assertEqual(ctx.exception.args[0], expected_code)
                # Stopped on the very first Codex call; zero fallback or retry.
                self.assertEqual(calls, ["openai"])
                self.assertEqual(durable.reservation["status"], "UNCERTAIN_FROZEN")
                self.assertEqual(durable.reservation["reserved_micro"], 50_000)

    def test_no_free_text_in_stdout_or_public_receipt(self):
        import tempfile

        SENTINEL_NOTE = "SENTINEL_FREE_TEXT_NOTE_XYZ987654321"
        SENTINEL_Q = "SENTINEL_FREE_TEXT_QUESTION_ABC123456?"
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        stdout_lines = []

        def capture_report(marker, obj):
            stdout_lines.append(
                marker
                + " "
                + json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))
            )

        def mutate(c):
            c["note"] = SENTINEL_NOTE
            if c["challenge"] is not None:
                c["challenge"]["question"] = SENTINEL_Q

        with tempfile.TemporaryDirectory() as tmp:
            receipt = runner.run(
                make_env(),
                now_fn=lambda: VALID_NOW,
                post_fn=lambda p, b: make_any_response(p, b, dialogue_mutate=mutate)[0],
                durable_authority=durable,
                report_fn=capture_report,
                receipt_dir=tmp,
            )

        joined_stdout = "\n".join(stdout_lines)
        receipt_text = json.dumps(receipt, ensure_ascii=True, sort_keys=True)
        for sentinel in (
            SENTINEL_NOTE,
            SENTINEL_Q,
            "Resolucao sintetica deterministica",
            "Qual invariante adicional",
        ):
            self.assertNotIn(sentinel, joined_stdout)
            self.assertNotIn(sentinel, receipt_text)
        # Private Neon call_evidence preserves the sanitized projection for owner audit.
        ev_t2 = durable.call_evidence[17]
        self.assertEqual(ev_t2["objective_projection"]["note"], SENTINEL_NOTE)
        self.assertEqual(ev_t2["objective_projection"]["challenge"]["question"], SENTINEL_Q)
        self.assertEqual(receipt["gpt_billing_evidence"], "QUOTA_SESSION_ONLY")
        self.assertEqual(receipt["budget"]["gpt_api_cost_micro_usd"], 0)
        self.assertEqual(receipt["budget"]["gpt_cache_write_api_cost_micro_usd"], 0)

    def test_codex_quota_transport_env_sanitization_and_sandboxing(self):
        import subprocess as sp
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "LocalAppData"
            pkg = local / "GENERAL" / "tools" / "codex" / "node_modules" / "@openai" / "codex"
            (pkg / "bin").mkdir(parents=True)
            (pkg / "bin" / "codex.js").write_text("// stub", encoding="utf-8")
            (pkg / "package.json").write_text('{"version":"0.104.0"}', encoding="utf-8")
            env = {
                "LOCALAPPDATA": str(local),
                "SYSTEMROOT": "C:\\Windows",
                "GENERAL_LAB_P5_DEEPSEEK_API_KEY": "sk-deepseek-secret-0123456789",
                "GENERAL_LAB_P5_ONCE_PASSWORD": "db-password-secret-0123456789",
                "GENERAL_LAB_PGHOST": "ep-secret.neon.tech",
                "OPENAI_API_KEY": "sk-openai-secret-0123456789",
                "GITHUB_TOKEN": "ghs_secret_token",
                "USERPROFILE": str(Path(tmp) / "UserProfile"),
            }
            real_home = Path(tmp) / "UserProfile" / ".codex"
            real_home.mkdir(parents=True)
            (real_home / "auth.json").write_text(
                json.dumps({"auth_mode": "chatgpt", "tokens": {"access_token": AUTH_SENTINEL}}),
                encoding="utf-8",
            )
            seen = []
            seen_homes = []

            def fake_run(cmd, **kwargs):
                seen.append((cmd, kwargs))
                if "login" in cmd:
                    return sp.CompletedProcess(cmd, 0, "Logged in using ChatGPT\n", "")
                seen_homes.append(kwargs["env"]["CODEX_HOME"])
                copied = sorted(x.name for x in Path(kwargs["env"]["CODEX_HOME"]).iterdir())
                seen_homes.append(copied)
                write_fake_rollout(kwargs["env"]["CODEX_HOME"], FAKE_THREAD_ID, "gpt-5.5")
                return sp.CompletedProcess(
                    cmd, 0, '{"type":"thread.started","thread_id":"' + FAKE_THREAD_ID + '"}\n', ""
                )

            tr = runner.CodexQuotaTransport(env, runner_fn=fake_run, which_fn=lambda name: "C:\\Program Files\\nodejs\\node.exe")
            self.assertEqual(tr.cli_version, "0.104.0")
            for leaked in (
                "GENERAL_LAB_P5_DEEPSEEK_API_KEY",
                "GENERAL_LAB_P5_ONCE_PASSWORD",
                "GENERAL_LAB_PGHOST",
                "OPENAI_API_KEY",
                "GITHUB_TOKEN",
            ):
                self.assertNotIn(leaked, tr.clean_env)
            tr.preflight_chatgpt_login()
            tr.preflight_session_recording()
            body = auth.build_scenario_body("R01", "openai")
            raw = tr.call(body)
            self.assertEqual(len(seen), 2)
            exec_cmd, exec_kw = seen[1]
            self.assertIn("--sandbox", exec_cmd)
            self.assertIn("read-only", exec_cmd)
            self.assertNotIn("--ephemeral", exec_cmd)
            self.assertEqual(exec_cmd[exec_cmd.index("--model") + 1], auth.CODEX_PINNED_MODEL)
            self.assertLess(exec_cmd.index("--model"), exec_cmd.index("exec"))
            temp_home = Path(seen_homes[0])
            self.assertEqual(seen_homes[1], ["auth.json"])  # only the auth file is copied
            self.assertNotEqual(temp_home.resolve(), real_home.resolve())
            self.assertFalse(temp_home.exists())  # per-call CODEX_HOME deleted afterwards
            self.assertIn("--ignore-user-config", exec_cmd)
            self.assertIn("--skip-git-repo-check", exec_cmd)
            self.assertIn('web_search="disabled"', exec_cmd)
            self.assertIn("features.shell_tool=false", exec_cmd)
            self.assertIn("mcp_servers={}", exec_cmd)
            self.assertNotEqual(Path(exec_kw["cwd"]).resolve(), ROOT.resolve())
            parsed = json.loads(raw.decode("ascii"))
            self.assertEqual(parsed["returncode"], 0)
            self.assertEqual(parsed["codex_cli_version"], "0.104.0")

    def test_sql_settle_requires_receipt_equal_evidence_and_terminal_close(self):
        sql = (CANDIDATE / "p5_once_schema.sql").read_text(encoding="utf-8")
        self.assertIn("OR p_receipt_sha256 <> p_evidence_sha256", sql)
        self.assertIn("AND status IN ('SETTLED_PENDING_AUDIT', 'UNCERTAIN_FROZEN')", sql)


import p5_codex_session as codex_session
import p5_codex_preflight as preflight


def make_preflight_env(**over):
    env = dict(runner.EXPECTED_ENV)
    env.update(
        {
            "GITHUB_RUN_ID": "52599900077",
            "GITHUB_SHA": SOURCE_SHA,
            "GITHUB_WORKFLOW_SHA": SOURCE_SHA,
            "P5_MODE": "codex_preflight",
        }
    )
    env.update(over)
    return env


class _FakeCodexTransport:
    def __init__(self, raw=None, fail=None):
        self.raw = raw
        self.fail = fail
        self.calls = 0
        self.cli_version = "0.104.0"

    def preflight_chatgpt_login(self):
        pass

    def preflight_session_recording(self):
        pass

    def call(self, body):
        self.calls += 1
        if self.fail is not None:
            raise self.fail
        return self.raw


class TestP5CodexRolloutModelEvidence(unittest.TestCase):
    def test_model_matched_from_rollout(self):
        raw = make_codex_envelope({"case_id": "R01"})
        doc, inp, out, cost = auth.inspect_codex_response(raw)
        self.assertEqual(doc["model"], auth.CODEX_PINNED_MODEL)
        self.assertEqual(doc["codex_model_evidence_source"], auth.CODEX_MODEL_EVIDENCE_SOURCE)
        self.assertRegex(doc["codex_rollout_sha256"], r"^[a-f0-9]{64}$")
        self.assertEqual(cost, 0)

    def test_stdout_model_field_is_not_evidence(self):
        # Even if a stdout event claimed another model, only the rollout counts.
        raw = json.loads(make_codex_envelope({"case_id": "R01"}).decode("ascii"))
        raw["stdout"] = raw["stdout"].replace(
            '"type":"thread.started"', '"type":"thread.started","model":"gpt-6-astra"'
        )
        doc, *_ = auth.inspect_codex_response(auth.canonical_json(raw))
        self.assertEqual(doc["model"], "gpt-5.5")

    def _expect(self, raw, code):
        with self.assertRaises(auth.Stop) as ctx:
            auth.inspect_codex_response(raw)
        self.assertEqual(ctx.exception.args[0], code)

    def test_model_mismatch_freezes(self):
        self._expect(make_codex_envelope({}, rollout_models=["gpt-6-astra"]), "MODEL_MISMATCH")
        self._expect(
            make_codex_envelope({}, session_configured_models=["gpt-5.4"]), "MODEL_MISMATCH"
        )
        self._expect(make_codex_envelope({}, pinned_model="gpt-5.4"), "CODEX_MODEL_PIN_MISMATCH")
        self._expect(make_codex_envelope({}, rerouted=True), "CODEX_MODEL_REROUTED")

    def test_missing_rollout_freezes(self):
        self._expect(make_codex_envelope({}, rollout="missing"), "CODEX_ROLLOUT_MISSING")
        self._expect(make_codex_envelope({}, rollout="absent"), "CODEX_ROLLOUT_MISSING")
        self._expect(make_codex_envelope({}, include_model=False), "CODEX_MODEL_UNREPORTED")
        other = "ffffffff-0409-79b1-8c06-a6a46ea01ded"
        self._expect(make_codex_envelope({}, meta_id=other), "CODEX_ROLLOUT_THREAD_MISMATCH")

    def test_malformed_or_unexpected_events_and_counts_rejected(self):
        raw = json.loads(make_codex_envelope({}).decode("ascii"))
        bad = dict(raw, stdout=raw["stdout"] + "\nnot json")
        self._expect(auth.canonical_json(bad), "CODEX_JSONL_MALFORMED")
        bad = dict(raw, stdout=raw["stdout"] + '\n{"type":"mystery.event"}')
        self._expect(auth.canonical_json(bad), "CODEX_EVENT_UNEXPECTED")
        bad = dict(raw, stdout=raw["stdout"] + "\n" + raw["stdout"].splitlines()[-1])
        self._expect(auth.canonical_json(bad), "CODEX_TURN_COUNT_INVALID")

    def _transport_fixture(self, tmp, *, rollout_model="gpt-5.5", write_rollout=True, rotate=False):
        import subprocess as sp

        local = Path(tmp) / "LocalAppData"
        pkg = local / "GENERAL" / "tools" / "codex" / "node_modules" / "@openai" / "codex"
        (pkg / "bin").mkdir(parents=True)
        (pkg / "bin" / "codex.js").write_text("// stub", encoding="utf-8")
        real_home = Path(tmp) / "UserProfile" / ".codex"
        (real_home / "sessions" / "2026").mkdir(parents=True)
        (real_home / "sessions" / "2026" / "rollout-old-ffffffff-0000-0000-0000-000000000000.jsonl").write_text("{}")
        auth_doc = {"auth_mode": "chatgpt", "tokens": {"access_token": AUTH_SENTINEL, "refresh_token": "R1"}}
        (real_home / "auth.json").write_text(json.dumps(auth_doc), encoding="utf-8")
        env = {
            "LOCALAPPDATA": str(local),
            "USERPROFILE": str(Path(tmp) / "UserProfile"),
            "OPENAI_API_KEY": "sk-openai-secret-0123456789",
            "PGPASSWORD": "pg-secret",
            "SSLKEYLOGFILE": "x",
            "CODEX_HOME": str(real_home),
        }
        state = {"homes": [], "cmds": []}

        def fake_run(cmd, **kwargs):
            state["cmds"].append(cmd)
            if "login" in cmd:
                return sp.CompletedProcess(cmd, 0, "Logged in using ChatGPT\n", "")
            home = Path(kwargs["env"]["CODEX_HOME"])
            state["homes"].append(home)
            state["env"] = dict(kwargs["env"])
            state["copied"] = sorted(p.name for p in home.iterdir())
            if write_rollout:
                write_fake_rollout(home, FAKE_THREAD_ID, rollout_model)
            if rotate:
                (home / "auth.json").write_text(
                    json.dumps({"auth_mode": "chatgpt", "tokens": {"access_token": AUTH_SENTINEL + "N", "refresh_token": "R2"}}),
                    encoding="utf-8",
                )
            out = (
                '{"type":"thread.started","thread_id":"' + FAKE_THREAD_ID + '"}\n'
                '{"type":"turn.started"}\n'
                '{"type":"item.completed","item":{"type":"agent_message","text":"{\\"preflight\\":\\"ok\\"}"}}\n'
                '{"type":"turn.completed","usage":{"input_tokens":120,"output_tokens":9}}\n'
            )
            return sp.CompletedProcess(cmd, 0, out, "")

        tr = codex_session.CodexQuotaTransport(
            env, runner_fn=fake_run, which_fn=lambda name: "C:\\node.exe"
        )
        return tr, state, real_home

    def test_transport_reads_only_new_isolated_rollout_and_deletes_home(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, real_home = self._transport_fixture(tmp)
            tr.preflight_chatgpt_login()
            tr.preflight_session_recording()
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            parsed = json.loads(raw.decode("ascii"))
            ev = parsed["rollout_model_evidence"]
            self.assertEqual(ev["status"], "FOUND")
            self.assertEqual(ev["turn_context_models"], ["gpt-5.5"])
            self.assertEqual(ev["thread_id"], FAKE_THREAD_ID)
            self.assertEqual(parsed["pinned_model"], "gpt-5.5")
            self.assertEqual(state["copied"], ["auth.json"])
            self.assertFalse(state["homes"][0].exists())
            for k in ("OPENAI_API_KEY", "PGPASSWORD", "SSLKEYLOGFILE"):
                self.assertNotIn(k, state["env"])
            cmd = state["cmds"][1]
            self.assertNotIn("--ephemeral", cmd)
            self.assertEqual(cmd[cmd.index("--model") + 1], "gpt-5.5")
            doc, *_ = auth.inspect_codex_response(raw)
            self.assertEqual(doc["model"], "gpt-5.5")
            # Real home untouched, old history not read.
            self.assertIn(AUTH_SENTINEL, (real_home / "auth.json").read_text())

    def test_transport_mismatch_and_missing_rollout_freeze(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = self._transport_fixture(tmp, rollout_model="gpt-6-astra")
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            with self.assertRaises(auth.Stop) as ctx:
                auth.inspect_codex_response(raw)
            self.assertEqual(ctx.exception.args[0], "MODEL_MISMATCH")
        with tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = self._transport_fixture(tmp, write_rollout=False)
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            self.assertEqual(json.loads(raw)["rollout_model_evidence"]["status"], "MISSING")
            with self.assertRaises(auth.Stop) as ctx:
                auth.inspect_codex_response(raw)
            self.assertEqual(ctx.exception.args[0], "CODEX_ROLLOUT_MISSING")

    def test_auth_not_leaked_and_rotation_restored(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, real_home = self._transport_fixture(tmp, rotate=True)
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            text = raw.decode("ascii")
            self.assertNotIn(AUTH_SENTINEL, text)
            self.assertNotIn("refresh_token", text)
            self.assertNotIn(str(real_home), text)
            self.assertNotIn("secret-dir", text)
            self.assertNotIn("ROLLOUT_FREE_TEXT_SENTINEL", text)
            parsed = json.loads(text)
            self.assertEqual(parsed["auth_restore_status"], "REFRESHED_RESTORED")
            self.assertIn("R2", (real_home / "auth.json").read_text())
            self.assertFalse(state["homes"][0].exists())

    def test_api_key_auth_file_refused(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, real_home = self._transport_fixture(tmp)
            (real_home / "auth.json").write_text(json.dumps({"OPENAI_API_KEY": "sk-x", "tokens": None}))
            with self.assertRaises(auth.Stop) as ctx:
                tr.preflight_session_recording()
            self.assertEqual(ctx.exception.args[0], "CODEX_AUTH_NOT_CHATGPT")


class TestP5CodexPreflight(unittest.TestCase):
    def _raw(self, **kw):
        return make_codex_envelope({"preflight": "ok"}, inp=120, out=9, **kw)

    def test_preflight_pass_single_call(self):
        tr = _FakeCodexTransport(self._raw())
        marker, result = preflight.run_preflight(make_preflight_env(), transport=tr)
        self.assertEqual(marker, "CODEX_PREFLIGHT_PASS")
        self.assertEqual(tr.calls, 1)
        self.assertEqual(result["model_recorded"], "gpt-5.5")
        self.assertEqual(result["output_tokens"], 9)
        for k in ("neon_used", "deepseek_used", "permit_used", "reservation_used"):
            self.assertIs(result[k], False)

    def test_preflight_model_failures(self):
        for kw, code in (
            ({ "rollout_models": ["gpt-6-astra"]}, "MODEL_MISMATCH"),
            ({"rollout": "missing"}, "CODEX_ROLLOUT_MISSING"),
            ({"include_model": False}, "CODEX_MODEL_UNREPORTED"),
        ):
            tr = _FakeCodexTransport(self._raw(**kw))
            with self.assertRaises(auth.Stop) as ctx:
                preflight.run_preflight(make_preflight_env(), transport=tr)
            self.assertEqual(ctx.exception.args[0], code)
            self.assertEqual(tr.calls, 1)
        self.assertEqual(preflight.CODE_MAP["MODEL_MISMATCH"], "CODEX_MODEL_MISMATCH")
        self.assertEqual(preflight.CODE_MAP["CODEX_ROLLOUT_MISSING"], "CODEX_MODEL_UNREPORTED")
        self.assertEqual(preflight.CODE_MAP["CODEX_TIMEOUT"], "CODEX_TIMEOUT")
        self.assertEqual(preflight.CODE_MAP["CODEX_EXIT_NONZERO"], "CODEX_QUOTA_OR_AUTH_FAIL")

    def test_preflight_refuses_secrets_and_wrong_mode(self):
        for key in ("GENERAL_LAB_PGHOST", "GENERAL_LAB_P5_DEEPSEEK_API_KEY", "OPENAI_API_KEY", "GENERAL_LAB_P5_ONCE_PASSWORD"):
            tr = _FakeCodexTransport(self._raw())
            with self.assertRaises(auth.Stop) as ctx:
                preflight.run_preflight(make_preflight_env(**{key: "x" * 20}), transport=tr)
            self.assertEqual(ctx.exception.args[0], "PREFLIGHT_SECRET_PRESENT")
            self.assertEqual(tr.calls, 0)
        tr = _FakeCodexTransport(self._raw())
        with self.assertRaises(auth.Stop) as ctx:
            preflight.run_preflight(make_preflight_env(P5_MODE="p5_run"), transport=tr)
        self.assertEqual(ctx.exception.args[0], "PREFLIGHT_MODE_REFUSED")

    def test_preflight_cannot_reach_neon_or_deepseek(self):
        import subprocess as sp

        code = (
            "import sys; sys.path.insert(0, %r); import p5_codex_preflight; "
            "bad = [m for m in ('p5_runner', 'psycopg', 'sqlite3') if m in sys.modules and m != 'sqlite3']; "
            "print(','.join(sorted(bad)))" % str(CANDIDATE)
        )
        proc = sp.run([sys.executable, "-I", "-c", code.replace("-I", "")], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")
        for name in ("p5_codex_preflight.py", "p5_codex_session.py"):
            src = (CANDIDATE / name).read_text(encoding="utf-8")
            for forbidden in (
                "import p5_runner",
                "psycopg",
                "general_p5_once",
                "deepseek.com",
                "urllib",
                "admit_and_reserve",
                "NeonDurableAuthority",
            ):
                self.assertNotIn(forbidden, src, (name, forbidden))

    def test_workflow_preflight_job_has_no_secrets_and_lab_environment(self):
        wf = (ROOT / ".github" / "workflows" / "general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        pre = wf[wf.index("  codex_preflight_lab:"):]
        self.assertIn("inputs.mode == 'codex_preflight'", pre)
        self.assertIn("environment: lab", pre)
        self.assertIn("GENERAL-LAB-WINDOWS", pre)
        self.assertNotIn("secrets.", pre)
        self.assertNotIn("p5_runner.py", pre)
        for name in ("p5_authority.py", "p5_codex_session.py", "p5_codex_preflight.py"):
            h = hashlib.sha256((CANDIDATE / name).read_bytes()).hexdigest()
            self.assertIn(h, pre)
        h = hashlib.sha256((CANDIDATE / "p5_codex_session.py").read_bytes()).hexdigest()
        self.assertIn(h, wf[: wf.index("  codex_preflight_lab:")])
        self.assertIn("inputs.mode == 'p5_run'", wf)
