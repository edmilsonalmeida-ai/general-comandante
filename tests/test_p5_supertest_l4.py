"""Unit and simulated-integration tests for P5 SUPERTEST L4 durable-once authority."""
from datetime import datetime, timezone
import ast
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
import p5_codex_session as _session
from unittest import mock
import tempfile as _tempfile

TEST_BINARIES = {
    "node_sha256": hashlib.sha256(b"node").hexdigest(),
    "codex_js_sha256": hashlib.sha256(b"codex").hexdigest(),
    "python_sha256": hashlib.sha256(b"python").hexdigest(),
}
_PATCHES = []
_TEST_DIR = None
DEFAULT_PAID_ROUTE_ENABLED = auth.PAID_ROUTE_ENABLED


def setUpModule():
    global _TEST_DIR
    _TEST_DIR = _tempfile.TemporaryDirectory()
    node = Path(_TEST_DIR.name) / "node.exe"
    node.write_bytes(b"synthetic node")
    _PATCHES.extend([
        mock.patch.object(_session, "fixed_node_candidates", lambda env: [node]),
        mock.patch.object(auth, "PAID_ROUTE_ENABLED", True),
        mock.patch.object(sys, "executable", str(Path(sys.executable).resolve())),
    ])
    for p in _PATCHES:
        p.start()


def tearDownModule():
    while _PATCHES:
        _PATCHES.pop().stop()
    _TEST_DIR.cleanup()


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

    def confirm_fence(self, envelope):
        r = self.reservation
        if r is None:
            raise auth.Stop("DURABLE_FENCE_INVALID")
        return {
            "status": r["status"],
            "permit_id": r["permit_id"],
            "envelope_sha256": r["envelope_sha256"],
            "run_id": self.permit["run_id"],
            "source_sha": self.permit["source_sha"],
            "plan_sha256": self.permit["plan_sha256"],
            "reserved_micro": r["reserved_micro"],
            "legacy_hold_micro": r["legacy_hold_micro"],
            "evidence_count": len(self.call_evidence),
            "login_revoked": not self.login_enabled,
            "session_owned": True,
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
        gate = auth.compute_owner_gate_sha256(
            SOURCE_SHA, plan_sha, int(prior_exposure), binary_sha256=TEST_BINARIES
        )
    env = dict(runner.EXPECTED_ENV)
    env.update(
        {
            "GITHUB_RUN_ID": run_id,
            "GITHUB_SHA": SOURCE_SHA,
            "GITHUB_WORKFLOW_SHA": SOURCE_SHA,
            "P5_OWNER_GATE_SHA256": gate,
            "P5_PRIOR_EXPOSURE_MICRO": prior_exposure,
            "GENERAL_LAB_P5_DEEPSEEK_API_KEY": DEEPSEEK_KEY,
            "P5_NODE_SHA256": TEST_BINARIES["node_sha256"],
            "P5_CODEX_JS_SHA256": TEST_BINARIES["codex_js_sha256"],
            "P5_PYTHON_SHA256": TEST_BINARIES["python_sha256"],
        }
    )
    return env


def make_envelope(*, run_id="52599900001", prior_exposure=0):
    plan_sha = auth.compute_plan_sha256()
    gate = auth.compute_owner_gate_sha256(
        SOURCE_SHA, plan_sha, prior_exposure, binary_sha256=TEST_BINARIES
    )
    return auth.build_authorization_envelope(
        run_id=run_id,
        source_sha=SOURCE_SHA,
        owner_gate_sha256=gate,
        deepseek_key_sha256=auth.sha256_bytes(DEEPSEEK_KEY.encode("ascii")),
        prior_exposure_micro=prior_exposure,
        binary_sha256=TEST_BINARIES,
    )


AUTH_SENTINEL = "AUTH_SENTINEL_TOKEN_DO_NOT_LEAK_424242"
FAKE_THREAD_ID = "01a25c7c-0409-79b1-8c06-a6a46ea01ded"


def write_fake_rollout(codex_home, thread_id, model, *, reroute=False):
    cwd = "C:\\Users\\someone\\secret-dir"
    now = datetime.now()
    day = Path(codex_home) / "sessions" / now.strftime("%Y") / now.strftime("%m") / now.strftime("%d")
    day.mkdir(parents=True, exist_ok=True)
    lines = [
        {"timestamp": "2026-12-29T16:00:00Z", "type": "session_meta",
         "payload": {"id": thread_id, "session_id": thread_id, "cwd": cwd,
                      "originator": "codex_exec", "cli_version": "0.177.3", "model_provider": "openai"}},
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
    path = day / f"rollout-{now.strftime('%Y-%m-%dT%H-%M-%S')}-{thread_id}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def make_codex_envelope(
    content_obj,
    *,
    seq=1,
    model="gpt-6.3-astra",
    inp=500,
    out=200,
    returncode=0,
    include_model=True,
    include_usage=True,
    extra_events=None,
    stderr="",
    pinned_model=None,
    reroute_to="gpt-5.2",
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
            "model_reroutes": (
                [{"from_model": model, "to_model": reroute_to}] if rerouted else []
            ),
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
        "codex_cli_version": "0.177.3",
        "model_selection": auth.CODEX_MODEL_SELECTION,
        "rollout_model_evidence": evidence,
    }
    if pinned_model is not None:
        env_obj["pinned_model"] = pinned_model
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
                self.assertNotIn("reasoning_effort", doc)
                self.assertNotIn("model", doc)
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
            sorted(["admit_and_reserve", "record_call_evidence", "confirm_fence", "settle_run", "mark_uncertain", "owner_close_after_audit"]),
        )
        headers = re.findall(r"CREATE FUNCTION general_p5_once\.\w+\(.*?AS \$function\$", code, re.S)
        self.assertEqual(len(headers), 6)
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
            ("disallowed_model", lambda obj: make_codex_envelope(obj, model="claude-3-opus"), "MODEL_NOT_ALLOWLISTED"),
("retired_model", lambda obj: make_codex_envelope(obj, model="gpt-5.5"), "MODEL_NOT_ALLOWLISTED"),
("reroute_outside_allowlist", lambda obj: make_codex_envelope(obj, rerouted=True), "MODEL_NOT_ALLOWLISTED"),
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
            (pkg / "package.json").write_text('{"version":"0.177.3"}', encoding="utf-8")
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
                write_fake_rollout(kwargs["env"]["CODEX_HOME"], FAKE_THREAD_ID, "gpt-6.3-astra")
                return sp.CompletedProcess(
                    cmd, 0, '{"type":"thread.started","thread_id":"' + FAKE_THREAD_ID + '"}\n', ""
                )

            tr = runner.CodexQuotaTransport(env, runner_fn=fake_run)
            self.assertEqual(tr.cli_version, "0.177.3")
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
            self.assertNotIn("--model", exec_cmd)
            self.assertFalse(any("model_reasoning_effort" in arg for arg in exec_cmd))
            native_home = Path(seen_homes[0])
            self.assertEqual(native_home.resolve(), real_home.resolve())
            self.assertTrue(native_home.exists())  # native user home is never deleted
            self.assertIn("--ignore-user-config", exec_cmd)
            self.assertIn("--skip-git-repo-check", exec_cmd)
            self.assertIn('web_search="disabled"', exec_cmd)
            self.assertIn("features.shell_tool=false", exec_cmd)
            self.assertIn("mcp_servers={}", exec_cmd)
            self.assertNotEqual(Path(exec_kw["cwd"]).resolve(), ROOT.resolve())
            parsed = json.loads(raw.decode("ascii"))
            self.assertEqual(parsed["returncode"], 0)
            self.assertEqual(parsed["codex_cli_version"], "0.177.3")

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
        self.cli_version = "0.177.3"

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
        self.assertIn(doc["model"], auth.CODEX_MODEL_ALLOWLIST)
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
        self.assertEqual(doc["model"], "gpt-6.3-astra")

    def _expect(self, raw, code):
        with self.assertRaises(auth.Stop) as ctx:
            auth.inspect_codex_response(raw)
        self.assertEqual(ctx.exception.args[0], code)

    def test_model_mismatch_freezes(self):
        self._expect(make_codex_envelope({}, rollout_models=["gpt-5.5"]), "MODEL_NOT_ALLOWLISTED")
        self._expect(
            make_codex_envelope({}, session_configured_models=["gpt-5.4"]), "MODEL_NOT_ALLOWLISTED"
        )
        self._expect(make_codex_envelope({}, pinned_model="gpt-5.4"), "CODEX_MODEL_SELECTION_MISMATCH")
        self._expect(make_codex_envelope({}, rerouted=True), "MODEL_NOT_ALLOWLISTED")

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

    def _transport_fixture(self, tmp, *, rollout_model="gpt-6.3-astra", write_rollout=True, rotate=False):
        import subprocess as sp

        local = Path(tmp) / "LocalAppData"
        pkg = local / "GENERAL" / "tools" / "codex" / "node_modules" / "@openai" / "codex"
        (pkg / "bin").mkdir(parents=True)
        (pkg / "bin" / "codex.js").write_text("// stub", encoding="utf-8")
        (pkg / "package.json").write_text(
            json.dumps({"name": "@openai/codex", "version": "0.177.3"}), encoding="utf-8"
        )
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
            "SYSTEMROOT": "C:\\Windows",
        }
        state = {"homes": [], "cmds": []}

        def fake_run(cmd, **kwargs):
            state["cmds"].append(cmd)
            if "login" in cmd:
                return sp.CompletedProcess(cmd, 0, "Logged in using ChatGPT\n", "")
            home = Path(kwargs["env"]["CODEX_HOME"])
            state["homes"].append(home)
            state["env"] = dict(kwargs["env"])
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

        tr = codex_session.CodexQuotaTransport(env, runner_fn=fake_run)
        return tr, state, real_home

    def test_transport_reads_only_new_rollout_and_preserves_native_home(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, real_home = self._transport_fixture(tmp)
            tr.preflight_chatgpt_login()
            tr.preflight_session_recording()
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            parsed = json.loads(raw.decode("ascii"))
            ev = parsed["rollout_model_evidence"]
            self.assertEqual(ev["status"], "FOUND")
            self.assertEqual(ev["turn_context_models"], ["gpt-6.3-astra"])
            self.assertEqual(ev["thread_id"], FAKE_THREAD_ID)
            self.assertEqual(parsed["model_selection"], "codex_auto")
            self.assertNotIn("pinned_model", parsed)
            self.assertEqual(state["homes"][0], real_home)
            self.assertTrue(real_home.exists())
            for k in ("OPENAI_API_KEY", "PGPASSWORD", "SSLKEYLOGFILE"):
                self.assertNotIn(k, state["env"])
            cmd = state["cmds"][1]
            self.assertNotIn("--ephemeral", cmd)
            self.assertNotIn("--model", cmd)
            self.assertNotIn("-m", cmd)
            self.assertFalse(any("model_reasoning_effort" in arg or "--effort" in arg for arg in cmd))
            doc, *_ = auth.inspect_codex_response(raw)
            self.assertEqual(doc["model"], "gpt-6.3-astra")
            # Real home untouched, old history not read.
            self.assertIn(AUTH_SENTINEL, (real_home / "auth.json").read_text())

    def test_transport_mismatch_and_missing_rollout_freeze(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = self._transport_fixture(tmp, rollout_model="gpt-5.5")
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            with self.assertRaises(auth.Stop) as ctx:
                auth.inspect_codex_response(raw)
            self.assertEqual(ctx.exception.args[0], "MODEL_NOT_ALLOWLISTED")
        with tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = self._transport_fixture(tmp, write_rollout=False)
            raw = tr.call(auth.build_scenario_body("R01", "openai"))
            self.assertEqual(json.loads(raw)["rollout_model_evidence"]["status"], "MISSING")
            with self.assertRaises(auth.Stop) as ctx:
                auth.inspect_codex_response(raw)
            self.assertEqual(ctx.exception.args[0], "CODEX_ROLLOUT_MISSING")

    def test_native_login_never_opens_credentials_or_other_sessions(self):
        import builtins
        import os
        import tempfile

        for timeout in (False, True):
            with self.subTest(timeout=timeout), tempfile.TemporaryDirectory() as tmp:
                tr, state, real_home = self._transport_fixture(tmp)
                old = next((real_home / "sessions" / "2026").iterdir())
                auth_path = real_home / "auth.json"
                before = auth_path.read_bytes()
                touched = []

                real_open, real_os_open = builtins.open, os.open
                real_listdir, real_scandir = os.listdir, os.scandir

                def check(path):
                    if isinstance(path, int):
                        return
                    p = os.fsdecode(os.fspath(path))
                    name = os.path.basename(p)
                    if name.startswith("auth.json") or os.path.abspath(p) == str(old):
                        touched.append(p)
                        raise AssertionError("forbidden file access: " + name)

                def guarded_open(path, *args, **kwargs):
                    check(path)
                    return real_open(path, *args, **kwargs)

                def guarded_os_open(path, flags, *args, **kwargs):
                    check(path)
                    return real_os_open(path, flags, *args, **kwargs)

                def guarded_listdir(path="."):
                    if str(path).startswith(str(real_home)):
                        touched.append(str(path))
                        raise AssertionError("forbidden session listing")
                    return real_listdir(path)

                def guarded_scandir(path="."):
                    if str(path).startswith(str(real_home)):
                        touched.append(str(path))
                        raise AssertionError("forbidden session listing")
                    return real_scandir(path)

                import io
                import subprocess as sp
                if timeout:
                    original = tr._runner_fn

                    def timed(cmd, **kwargs):
                        if "login" in cmd:
                            return original(cmd, **kwargs)
                        raise sp.TimeoutExpired(cmd, 85)

                    tr._runner_fn = timed

                with mock.patch("builtins.open", guarded_open), \
                     mock.patch("io.open", guarded_open), \
                     mock.patch("os.open", guarded_os_open), \
                     mock.patch("os.listdir", guarded_listdir), \
                     mock.patch("os.scandir", guarded_scandir):
                    tr.preflight_chatgpt_login()
                    tr.preflight_session_recording()
                    if timeout:
                        with self.assertRaises(auth.Stop) as ctx:
                            tr.call(auth.build_scenario_body("R01", "openai"))
                        self.assertEqual(ctx.exception.args[0], "CODEX_TIMEOUT")
                    else:
                        raw = tr.call(auth.build_scenario_body("R01", "openai"))
                        text = raw.decode("ascii")
                        for secret in (AUTH_SENTINEL, "refresh_token", str(real_home),
                                       "secret-dir", "ROLLOUT_FREE_TEXT_SENTINEL"):
                            self.assertNotIn(secret, text)

                self.assertEqual(touched, [])
                self.assertEqual(auth_path.read_bytes(), before)
                self.assertTrue(old.exists())

        for name in ("p5_authority.py", "p5_codex_session.py", "p5_codex_preflight.py", "p5_runner.py"):
            src = (CANDIDATE / name).read_text(encoding="utf-8")
            for forbidden in ("auth.json", "read_chatgpt_auth_file", "restore_rotated_auth",
                              "write_private_file", "p5-codex-home-"):
                self.assertNotIn(forbidden, src, (name, forbidden))

    def test_arbitrary_codex_home_and_path_are_refused(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tr, state, real_home = self._transport_fixture(tmp)
            env = {
                "LOCALAPPDATA": str(Path(tmp) / "LocalAppData"),
                "USERPROFILE": str(real_home.parent),
                "SYSTEMROOT": "C:\\Windows",
                "CODEX_HOME": str(Path(tmp) / "other"),
            }
            with self.assertRaises(auth.Stop) as ctx:
                codex_session.CodexQuotaTransport(env)
            self.assertEqual(ctx.exception.args[0], "CODEX_HOME_OVERRIDE_REFUSED")

            env.pop("CODEX_HOME")
            env["PATH"] = str(Path(tmp) / "untrusted")
            env["UNTRUSTED_OVERRIDE"] = "x"
            tr2 = codex_session.CodexQuotaTransport(env)
            self.assertNotIn("untrusted", tr2.clean_env["PATH"])
            self.assertNotIn("UNTRUSTED_OVERRIDE", tr2.clean_env)


class TestP5CodexPreflight(unittest.TestCase):
    def _raw(self, **kw):
        return make_codex_envelope({"preflight": "ok"}, inp=120, out=9, **kw)

    def test_preflight_pass_single_call(self):
        tr = _FakeCodexTransport(self._raw())
        marker, result = preflight.run_preflight(make_preflight_env(), transport=tr)
        self.assertEqual(marker, "CODEX_PREFLIGHT_PASS")
        self.assertEqual(tr.calls, 1)
        self.assertEqual(result["model_recorded"], "gpt-6.3-astra")
        self.assertEqual(result["output_tokens"], 9)
        for k in ("neon_used", "deepseek_used", "permit_used", "reservation_used"):
            self.assertIs(result[k], False)

    def test_preflight_model_failures(self):
        for kw, code in (
            ({ "rollout_models": ["gpt-5.5"]}, "MODEL_NOT_ALLOWLISTED"),
            ({"rollout": "missing"}, "CODEX_ROLLOUT_MISSING"),
            ({"include_model": False}, "CODEX_MODEL_UNREPORTED"),
        ):
            tr = _FakeCodexTransport(self._raw(**kw))
            with self.assertRaises(auth.Stop) as ctx:
                preflight.run_preflight(make_preflight_env(), transport=tr)
            self.assertEqual(ctx.exception.args[0], code)
            self.assertEqual(tr.calls, 1)
        self.assertEqual(preflight.CODE_MAP["MODEL_NOT_ALLOWLISTED"], "MODEL_NOT_ALLOWLISTED")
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


def _stdout_reroute(source, target):
    return {
        "type": "item.completed",
        "item": {"type": "error", "message": f"model rerouted: {source} -> {target} (HighRiskCyberActivity)"},
    }


def _simulate_run(mutator=None, durable=None):
    durable = durable or FakeDurableP5Authority()
    if durable.permit is None:
        durable.install_permit(make_envelope())
    calls, events = [], []

    def post(provider, body):
        raw, tag = make_any_response(provider, body, seq=len(calls) + 1)
        calls.append(provider)
        if mutator is not None:
            raw = mutator(provider, raw, len(calls) - 1)
        return raw

    with _tempfile.TemporaryDirectory() as tmp:
        try:
            receipt = runner.run(
                make_env(),
                now_fn=lambda: VALID_NOW,
                post_fn=post,
                durable_authority=durable,
                report_fn=lambda m, o: events.append((m, o)),
                receipt_dir=tmp,
            )
            return receipt, None, durable, calls, events
        except auth.Stop as exc:
            return None, exc.args[0], durable, calls, events


class TestP5AutomaticModelAndCliVersion(unittest.TestCase):
    def test_every_allowlisted_model_is_recorded(self):
        expected = {
            "gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol",
            "gpt-6.1-terra", "gpt-6-astra", "gpt-6-sol", "gpt-6-luna",
        }
        self.assertEqual(set(auth.CODEX_MODEL_ALLOWLIST), expected)
        for model in sorted(expected):
            with self.subTest(model=model):
                doc, _, _, cost = auth.inspect_codex_response(make_codex_envelope({}, model=model))
                self.assertEqual(doc["model_initial"], model)
                self.assertEqual(doc["model_effective"], model)
                self.assertIs(doc["rerouted"], False)
                self.assertEqual(cost, 0)
                self.assertEqual(doc["codex_backend_model_attestation"], "NOT_ATTESTED")

    def test_nonallowlisted_and_missing_models_stop(self):
        for field in ("turn_context_models", "session_configured_models",
                      "token_usage_record_models", "other_models"):
            for bad, code in (("gpt-5.5", "MODEL_NOT_ALLOWLISTED"),
                              ("gpt-5.6-sol", "MODEL_NOT_ALLOWLISTED"),
                              (None, "CODEX_MODEL_UNREPORTED")):
                with self.subTest(field=field, bad=bad):
                    env = json.loads(make_codex_envelope({}))
                    env["rollout_model_evidence"][field] = [bad]
                    with self.assertRaises(auth.Stop) as ctx:
                        auth.inspect_codex_response(auth.canonical_json(env))
                    self.assertEqual(ctx.exception.args[0], code)

    def test_allowed_reroute_is_recorded_in_durable_evidence_and_stdout(self):
        def reroute(provider, raw, idx):
            if provider != "openai":
                return raw
            env = json.loads(raw)
            events = [json.loads(line) for line in env["stdout"].splitlines()]
            events.insert(2, _stdout_reroute("gpt-6.3-astra", "gpt-6.2-sol"))
            env["stdout"] = "\n".join(json.dumps(e) for e in events)
            return auth.canonical_json(env)

        receipt, error, durable, calls, events = _simulate_run(reroute)
        self.assertIsNone(error)
        self.assertEqual(len(calls), 21)
        gpt = [e for e in durable.call_evidence if e["provider"] == "openai"]
        self.assertEqual(len(gpt), 11)
        for e in gpt:
            self.assertEqual(e["model_initial"], "gpt-6.3-astra")
            self.assertEqual(e["model_effective"], "gpt-6.2-sol")
            self.assertIs(e["rerouted"], True)
            self.assertEqual(e["codex_cli_version"], "0.177.3")
        public = [
            o for m, o in events
            if m in ("P5_L4_CALL_SETTLED", "P5_L4_DIALOGUE_TURN_SETTLED") and o["provider"] == "openai"
        ]
        self.assertEqual(len(public), 11)
        self.assertTrue(all(o["model_effective"] == "gpt-6.2-sol" and o["rerouted"] for o in public))

        doc, *_ = auth.inspect_codex_response(
            make_codex_envelope({}, rerouted=True, reroute_to="gpt-6-luna")
        )
        self.assertEqual((doc["model_initial"], doc["model_effective"], doc["rerouted"]),
                         ("gpt-6.3-astra", "gpt-6-luna", True))

    def test_reroutes_outside_allowlist_or_malformed_stop(self):
        cases = [
            (make_codex_envelope({}, rerouted=True, reroute_to="gpt-5.5"), "MODEL_NOT_ALLOWLISTED"),
            (make_codex_envelope({}, extra_events=[_stdout_reroute("gpt-6.3-astra", "gpt-5.2")]),
             "MODEL_NOT_ALLOWLISTED"),
            (make_codex_envelope({}, extra_events=[_stdout_reroute("gpt-5.2", "gpt-6.3-astra")]),
             "MODEL_NOT_ALLOWLISTED"),
            (make_codex_envelope({}, extra_events=[
                {"type": "item.completed", "item": {"type": "error", "message": "model rerouted: broken"}}
            ]), "CODEX_MODEL_REROUTED"),
            (make_codex_envelope({}, extra_events=[_stdout_reroute("gpt-6-luna", "gpt-6.2-sol")]),
             "CODEX_MODEL_REROUTED"),
        ]
        bare = json.loads(make_codex_envelope({}))
        bare["rollout_model_evidence"]["model_rerouted"] = True
        cases.append((auth.canonical_json(bare), "CODEX_MODEL_REROUTED"))
        for raw, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(auth.Stop) as ctx:
                    auth.inspect_codex_response(raw)
                self.assertEqual(ctx.exception.args[0], code)

    def test_preflight_shows_effective_allowlisted_model(self):
        tr = _FakeCodexTransport(make_codex_envelope(
            {"preflight": "ok"}, model="gpt-6-luna", inp=120, out=9
        ))
        marker, result = preflight.run_preflight(make_preflight_env(), transport=tr)
        self.assertEqual(marker, "CODEX_PREFLIGHT_PASS")
        self.assertEqual(result["model_effective"], "gpt-6-luna")
        self.assertEqual(result["codex_cli_version"], "0.177.3")
        self.assertIs(result["paid_route_authorized"], False)

    def test_cli_version_gate(self):
        for version in ("0.177.2", "0.104.0", "0.99.99", "0.177.3-alpha.1"):
            with self.subTest(version=version):
                tr = _FakeCodexTransport(make_codex_envelope({"preflight": "ok"}))
                tr.cli_version = version
                with mock.patch.object(tr, "preflight_chatgpt_login") as login:
                    with self.assertRaises(auth.Stop) as ctx:
                        preflight.run_preflight(make_preflight_env(), transport=tr)
                    login.assert_not_called()
                self.assertEqual(ctx.exception.args[0], "CODEX_CLI_TOO_OLD")
                self.assertEqual(tr.calls, 0)
                self.assertEqual(preflight.CODE_MAP["CODEX_CLI_TOO_OLD"], "CODEX_CLI_TOO_OLD")
        for version in (None, "", "arbitrary free text", 177):
            with self.subTest(version=version):
                tr = _FakeCodexTransport(make_codex_envelope({"preflight": "ok"}))
                tr.cli_version = version
                with self.assertRaises(auth.Stop) as ctx:
                    preflight.run_preflight(make_preflight_env(), transport=tr)
                self.assertEqual(ctx.exception.args[0], "CODEX_CLI_VERSION_UNKNOWN")
                self.assertEqual(tr.calls, 0)
        for version in ("0.177.3", "0.177.10", "0.180.0", "1.0.0"):
            self.assertEqual(auth.require_supported_codex_cli(version), version)

        with _tempfile.TemporaryDirectory() as tmp:
            helper = TestP5CodexRolloutModelEvidence()
            tr, state, real_home = helper._transport_fixture(tmp)
            tr.cli_version = "0.177.2"
            with self.assertRaises(auth.Stop) as ctx:
                tr.call(auth.build_scenario_body("R01", "openai"))
            self.assertEqual(ctx.exception.args[0], "CODEX_CLI_TOO_OLD")
            self.assertEqual(state["cmds"], [])

            durable = FakeDurableP5Authority()
            durable.install_permit(make_envelope())
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(
                    make_env(), now_fn=lambda: VALID_NOW, codex_transport=tr,
                    durable_authority=durable, report_fn=lambda m, o: None, receipt_dir=tmp,
                )
            self.assertEqual(ctx.exception.args[0], "CODEX_CLI_TOO_OLD")
            self.assertIsNone(durable.reservation)


class TestP5PaidRouteControls(unittest.TestCase):
    def test_paid_route_enabled_and_preflight_default(self):
        self.assertIs(DEFAULT_PAID_ROUTE_ENABLED, True)
        with mock.patch.object(auth, "PAID_ROUTE_ENABLED", False):
            _, error, durable, calls, _ = _simulate_run()
        self.assertEqual(error, "P5_PAID_ROUTE_DISABLED")
        self.assertEqual(calls, [])
        self.assertIsNone(durable.reservation)
        wf = (ROOT / ".github/workflows/general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        mode = wf[wf.index("      mode:"):wf.index("      prior_exposure_micro:")]
        self.assertIn('default: "codex_preflight"', mode)
        paid = wf[wf.index("  supertest_l4_lab:"):wf.index("  codex_preflight_lab:")]
        condition = paid[:paid.index("    environment: lab")]
        self.assertNotIn("&& false", condition)
        self.assertIn("inputs.mode == 'p5_run'", condition)

    def test_binary_hashes_are_bound_to_gate(self):
        with _tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = TestP5CodexRolloutModelEvidence()._transport_fixture(tmp)
            actual = tr.current_binaries()
            plan = auth.compute_plan_sha256()
            gate = auth.compute_owner_gate_sha256(SOURCE_SHA, plan, 0, binary_sha256=actual)

            def env_for(values):
                env = make_env(gate=gate)
                env.update({
                    "P5_NODE_SHA256": values["node_sha256"],
                    "P5_CODEX_JS_SHA256": values["codex_js_sha256"],
                    "P5_PYTHON_SHA256": values["python_sha256"],
                })
                return env

            for key in auth.CODEX_BINARY_KEYS:
                changed = dict(actual)
                changed[key] = "f" * 64
                durable = FakeDurableP5Authority()
                durable.install_permit(make_envelope())
                with self.subTest(key=key), self.assertRaises(auth.Stop) as ctx:
                    runner.run(env_for(changed), now_fn=lambda: VALID_NOW, codex_transport=tr,
                               durable_authority=durable, report_fn=lambda m, o: None, receipt_dir=tmp)
                self.assertEqual(ctx.exception.args[0], "OWNER_GATE_MISMATCH")
                self.assertIsNone(durable.reservation)

            # The gate matches other hashes, but the installed binaries differ.
            other_gate = auth.compute_owner_gate_sha256(SOURCE_SHA, plan, 0, binary_sha256=TEST_BINARIES)
            env = env_for(TEST_BINARIES)
            env["P5_OWNER_GATE_SHA256"] = other_gate
            durable = FakeDurableP5Authority()
            durable.install_permit(make_envelope())
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(env, now_fn=lambda: VALID_NOW, codex_transport=tr,
                           durable_authority=durable, report_fn=lambda m, o: None, receipt_dir=tmp)
            self.assertEqual(ctx.exception.args[0], "CODEX_BINARY_MISMATCH")
            self.assertEqual(state["cmds"], [])
            self.assertIsNone(durable.reservation)

            env = env_for(actual)
            env["P5_NODE_SHA256"] = ""
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(env, now_fn=lambda: VALID_NOW, codex_transport=tr,
                           durable_authority=durable, report_fn=lambda m, o: None, receipt_dir=tmp)
            self.assertEqual(ctx.exception.args[0], "CODEX_BINARY_PINS_REQUIRED")

            marker, result = preflight.run_preflight(make_preflight_env(), transport=tr)
            self.assertEqual(marker, "CODEX_PREFLIGHT_PASS")
            line = marker + " " + json.dumps(result)
            self.assertEqual(auth.binary_pins_from_preflight(line), actual)

            Path(tr.codex_bin).write_text("// changed", encoding="utf-8")
            with self.assertRaises(auth.Stop) as ctx:
                tr.verify_binaries(actual)
            self.assertEqual(ctx.exception.args[0], "CODEX_BINARY_MISMATCH")

    def test_fence_checked_before_every_paid_post_and_loss_freezes(self):
        durable = FakeDurableP5Authority()
        durable.install_permit(make_envelope())
        checks = []
        original = durable.confirm_fence

        def confirm(envelope):
            checks.append(len(durable.call_evidence))
            return original(envelope)

        durable.confirm_fence = confirm
        _, error, durable, calls, _ = _simulate_run(durable=durable)
        self.assertIsNone(error)
        self.assertEqual(checks, [i for i, p in enumerate(calls) if p == "deepseek"])
        self.assertEqual(len(checks), 10)

        for lost_at in (1, 2, 10):
            with self.subTest(lost_at=lost_at):
                durable = FakeDurableP5Authority()
                durable.install_permit(make_envelope())
                original = durable.confirm_fence
                count = [0]

                def lose(envelope, original=original, count=count, lost_at=lost_at):
                    count[0] += 1
                    state = original(envelope)
                    if count[0] == lost_at:
                        state["run_id"] = "999"
                    return state

                durable.confirm_fence = lose
                _, error, durable, calls, _ = _simulate_run(durable=durable)
                self.assertEqual(error, "DURABLE_FENCE_INVALID")
                self.assertEqual(calls.count("deepseek"), lost_at - 1)
                self.assertEqual(durable.reservation["status"], "UNCERTAIN_FROZEN")
                self.assertEqual(durable.reservation["reserved_micro"], 50000)

    def _deliver_custody(self, sources=None):
        import types
        module = types.ModuleType("p5_custody_sources")
        if sources is None:
            sources = {name: (ROOT / relative).read_bytes()
                       for name, (relative, _) in runner.P2_CUSTODY_SOURCES.items()}
        module.SOURCES = sources
        previous = sys.modules.get("p5_custody_sources")
        sys.modules["p5_custody_sources"] = module
        self.addCleanup(lambda: sys.modules.__setitem__("p5_custody_sources", previous)
                        if previous is not None else sys.modules.pop("p5_custody_sources", None))

    def test_p2_custody_loader_verifies_sources(self):
        import types
        self._deliver_custody()
        before = {k: sys.modules.get(k) for k in ("core", "p5_p2_tls_probe")}
        with runner.load_p2_custody() as tls:
            self.assertIsInstance(tls, types.ModuleType)
            self.assertEqual(tls.AREA, runner.SIGNED_CLIENT_AREA)
            self.assertEqual(tls.HOST_PIN, auth.HOST_PIN)
        self.assertEqual(before, {k: sys.modules.get(k) for k in before})

        name = "p5_p2_tls_probe"
        bad = dict(runner.P2_CUSTODY_SOURCES)
        bad[name] = (bad[name][0], "0" * 64)
        with mock.patch.object(runner, "P2_CUSTODY_SOURCES", bad):
            with self.assertRaises(auth.Stop) as ctx:
                with runner.load_p2_custody():
                    self.fail("unverified custody module loaded")
        self.assertEqual(ctx.exception.args[0], "DRIVER_CUSTODY_REFUSED")

    def test_p2_custody_loader_requires_launcher_delivery_and_never_reads_checkout(self):
        previous = sys.modules.pop("p5_custody_sources", None)
        try:
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("checkout read")):
                with self.assertRaises(auth.Stop) as ctx:
                    with runner.load_p2_custody():
                        self.fail("custody loaded without launcher delivery")
            self.assertEqual(ctx.exception.args[0], "DRIVER_CUSTODY_REFUSED")
        finally:
            if previous is not None:
                sys.modules["p5_custody_sources"] = previous
        good = {name: (ROOT / relative).read_bytes()
                for name, (relative, _) in runner.P2_CUSTODY_SOURCES.items()}
        tampered = dict(good)
        tampered["core.p2_windows_acl35"] = good["core.p2_windows_acl35"] + b"\n# changed\n"
        incomplete = dict(good)
        incomplete.pop("p5_p2_tls_probe")
        for bad in (tampered, incomplete, {**good, "extra": b"x"}):
            self._deliver_custody(bad)
            with self.assertRaises(auth.Stop) as ctx:
                with runner.load_p2_custody():
                    self.fail("unverified custody module loaded")
            self.assertEqual(ctx.exception.args[0], "DRIVER_CUSTODY_REFUSED")
        self._deliver_custody(good)
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("checkout read")):
            with runner.load_p2_custody() as tls:
                self.assertEqual(tls.AREA, runner.SIGNED_CLIENT_AREA)


class TestP5WorkflowLauncher(unittest.TestCase):
    """Execute the actual workflow launcher scripts, redirecting only the fixed
    Windows Python executable to the interpreter running this test."""

    def _script(self, job):
        import textwrap
        wf = (ROOT / ".github/workflows/general26-p5-supertest-l4-lab.yml").read_text(encoding="utf-8")
        start = wf.index("  " + job + ":")
        begin = wf.index("        run: |\n", start) + len("        run: |\n")
        lines = []
        for line in wf[begin:].splitlines(keepends=True):
            if line.strip() and not line.startswith(" " * 10):
                break
            lines.append(line)
        return textwrap.dedent("".join(lines))

    def _launch(self, job, *, tamper=False, forbidden=False):
        import copy
        import io
        import os
        import subprocess as sp
        import textwrap
        import types

        with _tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / "repo"
            cand = root / "experimentos/general26/p5_supertest_l4_candidate"
            cand.mkdir(parents=True)
            script = self._script(job)
            tree = ast.parse(script)
            pins = None
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "PINS" for t in node.targets
                ):
                    pins = ast.literal_eval(node.value)
            self.assertIsNotNone(pins)

            # Replace only the main program with a probe that uses the real
            # p5_runner.pop_secrets implementation over the delivered environment.
            names = list(pins)
            runner_src = (CANDIDATE / "p5_runner.py").read_bytes()
            contents = {
                "p5_authority.py": (CANDIDATE / "p5_authority.py").read_bytes(),
                "p5_codex_session.py": (CANDIDATE / "p5_codex_session.py").read_bytes(),
                "p5_runner.py": (
                    b"import ast, hashlib, json, os, re, sys\n"
                    + b"import p5_authority as auth\n"
                    + ("SRC = " + repr(runner_src.decode("utf-8")) + "\n").encode()
                    + b"tree = ast.parse(SRC)\n"
                    + b"fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'pop_secrets')\n"
                    + b"FORBIDDEN_ENV_KEYS = frozenset(('GENERAL_LAB_P5_OPENAI_API_KEY', 'OPENAI_API_KEY'))\n"
                    + b"exec(compile(ast.Module(body=[fn], type_ignores=[]), 'pop_secrets', 'exec'))\n"
                    + b"host, pw, key = pop_secrets(os.environ, require_db=False)\n"
                    + b"print(json.dumps({'host': bool(host), 'password': bool(pw), 'key': bool(key),"
                      b"'remaining': [k for k in auth.SECRETS if k in os.environ]}))\n"
                ),
                "p5_codex_preflight.py": (
                    b"import json, os\n"
                    b"print(json.dumps({'preflight': True, 'secrets': sorted(k for k in os.environ if k.startswith('GENERAL_LAB_'))}))\n"
                ),
            }
            for name in names:
                data = contents[name]
                (cand / name).write_bytes(data)
                script = script.replace(pins[name], hashlib.sha256(data).hexdigest())
            if tamper:
                contents[names[0]] = b"raise SystemExit('tampered')"
            # Serve the pinned modules the way the proven P2 launcher does: from the
            # official codeload ZIP of the exact GITHUB_SHA (regular files carry
            # create_system 0 and external_attr 0, see #187). No network in tests.
            import zipfile
            sha = "8c57cc0bbd10f97ff7e569e09883025805b6d4a1"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
                for name in names:
                    info = zipfile.ZipInfo("general-comandante-" + sha + "/experimentos/general26/p5_supertest_l4_candidate/" + name)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    bundle.writestr(info, contents[name])
                    info.create_system = 0
                    info.external_attr = 0
                for relative in ("core/p2_windows_acl35.py", "core/p2_windows_filesystem35.py",
                                 "core/p2_windows_store35.py",
                                 "experimentos/general35/g4_signed_tls_candidate/tls_probe.py"):
                    info = zipfile.ZipInfo("general-comandante-" + sha + "/" + relative)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    bundle.writestr(info, (ROOT / relative).read_bytes())
                    info.create_system = 0
                    info.external_attr = 0
            archive = buffer.getvalue()
            import urllib.request as ur

            class FakeResponse:
                status = 200

                def __init__(self, url):
                    self.url = url

                def geturl(self):
                    return self.url

                def read(self, n=-1):
                    return archive[:n]

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

            fake_urllib = types.SimpleNamespace(
                HTTPRedirectHandler=ur.HTTPRedirectHandler,
                ProxyHandler=ur.ProxyHandler,
                HTTPSHandler=ur.HTTPSHandler,
                build_opener=lambda *handlers: types.SimpleNamespace(open=lambda url, timeout=None: FakeResponse(url)),
            )

            local = base / "local"
            py = local / "GENERAL/operador-venv/Scripts/python.exe"
            py.parent.mkdir(parents=True)
            py.write_bytes(b"")
            system = base / "windows"
            (system / "System32").mkdir(parents=True)
            profile = base / "profile"
            profile.mkdir()
            work = base / "work"
            work.mkdir()
            output = base / "out.json"

            env = {
                "RUNNER_NAME": "GENERAL-LAB-WINDOWS", "RUNNER_OS": "Windows",
                "RUNNER_ARCH": "X64", "RUNNER_ENVIRONMENT": "self-hosted",
                "LOCALAPPDATA": str(local), "SYSTEMROOT": str(system),
                "USERPROFILE": str(profile), "GITHUB_WORKSPACE": str(root),
                "RUNNER_TEMP": str(work), "PATH": str(base / "untrusted"),
                "GITHUB_SHA": sha, "GITHUB_WORKFLOW_SHA": sha,
                "GENERAL_LAB_PGHOST": "synthetic-host",
                "GENERAL_LAB_P5_ONCE_PASSWORD": "synthetic-password-123456",
                "GENERAL_LAB_P5_DEEPSEEK_API_KEY": "synthetic-deepseek-key",
            }
            if job == "codex_preflight_lab" and not forbidden:
                for k in ("GENERAL_LAB_PGHOST", "GENERAL_LAB_P5_ONCE_PASSWORD",
                          "GENERAL_LAB_P5_DEEPSEEK_API_KEY"):
                    env.pop(k)

            context = dict(preflight.EXPECTED_ENV)
            env.update(context)
            launched = []
            real_run = sp.run

            def run_child(cmd, **kwargs):
                self.assertEqual(cmd[0], str(py))
                for key, value in context.items():
                    self.assertEqual(kwargs["env"].get(key), value, key)
                self.assertEqual(cmd[1:5], ["-I", "-B", "-S", "-c"])
                self.assertFalse(any(k.startswith("GENERAL_LAB_") for k in kwargs["env"]))
                proc = real_run([sys.executable] + cmd[1:], capture_output=True, **kwargs)
                launched.append(proc)
                return proc

            fake_subprocess = types.SimpleNamespace(run=run_child)
            real_import = __import__

            def importing(name, *args, **kwargs):
                if name == "subprocess":
                    return fake_subprocess
                if name == "urllib.request":
                    return types.SimpleNamespace(request=fake_urllib)
                return real_import(name, *args, **kwargs)

            import builtins
            scope = {"__builtins__": dict(vars(builtins), __import__=importing)}
            stdout = io.StringIO()
            import contextlib
            exit_code = None
            with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(stdout):
                try:
                    exec(compile(script, "<workflow>", "exec"), scope)
                except SystemExit as exc:
                    exit_code = exc.code
                leftover = [k for k in ("GENERAL_LAB_PGHOST", "GENERAL_LAB_P5_ONCE_PASSWORD",
                                        "GENERAL_LAB_P5_DEEPSEEK_API_KEY") if k in os.environ]
            result = {
                "exit": exit_code,
                "stdout": stdout.getvalue(),
                "launched": len(launched),
                "child": launched[0].stdout.decode() if launched else "",
                "child_err": launched[0].stderr.decode() if launched else "",
                "leftover": leftover,
            }
            return result

    def test_paid_launcher_delivers_secrets_to_program_then_scrubs(self):
        r = self._launch("supertest_l4_lab")
        self.assertEqual(r["exit"], 0, r)
        self.assertEqual(json.loads(r["child"]), {
            "host": True, "password": True, "key": True, "remaining": []
        })
        self.assertEqual(r["leftover"], [])

    def test_launcher_refuses_tampered_source(self):
        for job in ("supertest_l4_lab", "codex_preflight_lab"):
            with self.subTest(job=job):
                r = self._launch(job, tamper=True)
                self.assertEqual(r["exit"], 2)
                self.assertEqual(r["launched"], 0)
                self.assertIn("PIN_MISMATCH", r["stdout"])

    def test_preflight_launcher_is_isolated(self):
        r = self._launch("codex_preflight_lab")
        self.assertEqual(r["exit"], 0, r)
        self.assertEqual(json.loads(r["child"]), {"preflight": True, "secrets": []})
        r = self._launch("codex_preflight_lab", forbidden=True)
        self.assertEqual(r["exit"], 2)
        self.assertEqual(r["launched"], 0)
        self.assertIn("PREFLIGHT_SECRET_PRESENT", r["stdout"])


class TestP5DriverFailureStopsBeforeDatabase(unittest.TestCase):
    def test_driver_custody_failure_prevents_connection_and_admission(self):
        with _tempfile.TemporaryDirectory() as tmp:
            tr, state, _ = TestP5CodexRolloutModelEvidence()._transport_fixture(tmp)
            py = Path(sys.executable).resolve()
            with mock.patch.object(sys, "executable", str(py)):
                actual = tr.current_binaries()
            gate = auth.compute_owner_gate_sha256(
                SOURCE_SHA, auth.compute_plan_sha256(), 0, binary_sha256=actual
            )
            env = make_env(gate=gate)
            env.update({
                "P5_NODE_SHA256": actual["node_sha256"],
                "P5_CODEX_JS_SHA256": actual["codex_js_sha256"],
                "P5_PYTHON_SHA256": actual["python_sha256"],
            })
            with mock.patch.object(runner, "pop_secrets", return_value=("host", "password", DEEPSEEK_KEY)), \
                 mock.patch.object(runner, "NeonDurableAuthority") as db:
                with self.assertRaises(auth.Stop) as ctx:
                    runner.run(env, now_fn=lambda: VALID_NOW, codex_transport=tr,
                               report_fn=lambda m, o: None, receipt_dir=tmp)
                db.assert_not_called()
            self.assertEqual(ctx.exception.args[0], "DRIVER_CUSTODY_REFUSED")
            self.assertEqual(state["homes"], [])
