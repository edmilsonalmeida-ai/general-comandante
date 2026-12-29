r"""Codex-only PREFLIGHT for P5 SUPERTEST L4 (owner review #195 comment 8192923379).

Runs on GENERAL-LAB-WINDOWS via the workflow mode ``codex_preflight`` (environment ``lab``).

- Exactly ONE Codex CLI call, through the SAME invocation path as the real P5 run
  (p5_codex_session.CodexQuotaTransport): Codex-selected model checked against the allowlist, native Codex login,
  fresh per-call temporary working directory, no --ephemeral,
  same read-only/no-tool flags, 85 s timeout, no retry, no fallback.
- Reads the model from Codex's own rollout (turn_context / session_configured /
  token_usage_record) matched to the thread_id, with the same matching rules as P5.
- Uses NO DeepSeek, NO Neon/PostgreSQL, NO permit, NO reservation and NO GitHub secret.
  This module never imports p5_runner (Neon + DeepSeek code).
- stdout: one closed-vocabulary marker line with hashes, the model name and token counts.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

_here = str(Path(__file__).resolve().parent)
if _here not in sys.path:
    sys.path.insert(0, _here)
import p5_authority as auth
import p5_codex_session as codex_session

PREFLIGHT_MODE = "codex_preflight"
PREFLIGHT_PROMPT = (
    "Preflight LAB sintetico. Nao use ferramentas, rede nem arquivos. "
    'Responda somente com este JSON exato: {"preflight":"ok"}'
)
PREFLIGHT_OUTPUT_TOKEN_LIMIT = 500

EXPECTED_ENV = {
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
    "RUNNER_ENVIRONMENT": "self-hosted",
    "RUNNER_OS": "Windows",
    "RUNNER_ARCH": "X64",
    "RUNNER_NAME": "GENERAL-LAB-WINDOWS",
}
FORBIDDEN_PRESENT = (
    "GENERAL_LAB_P5_OPENAI_API_KEY",
    "OPENAI_API_KEY",
    "GENERAL_LAB_PGHOST",
    "GENERAL_LAB_P5_ONCE_PASSWORD",
    "GENERAL_LAB_P5_DEEPSEEK_API_KEY",
    "GENERAL_LAB_P2_ONCE_PASSWORD",
)

# Internal stop code -> public preflight marker (closed vocabulary).
CODE_MAP = {
    "CODEX_TIMEOUT": "CODEX_TIMEOUT",
    "CODEX_LOGIN_TIMEOUT": "CODEX_TIMEOUT",
    "CODEX_CLI_TOO_OLD": "CODEX_CLI_TOO_OLD",
    "CODEX_CLI_VERSION_UNKNOWN": "CODEX_CLI_VERSION_UNKNOWN",
    "MODEL_NOT_ALLOWLISTED": "MODEL_NOT_ALLOWLISTED",
    "MODEL_MISMATCH": "CODEX_MODEL_MISMATCH",
    "CODEX_MODEL_SELECTION_MISMATCH": "CODEX_MODEL_MISMATCH",
    "CODEX_MODEL_REROUTED": "CODEX_MODEL_MISMATCH",
    "CODEX_MODEL_UNREPORTED": "CODEX_MODEL_UNREPORTED",
    "CODEX_ROLLOUT_MISSING": "CODEX_MODEL_UNREPORTED",
    "CODEX_ROLLOUT_THREAD_MISMATCH": "CODEX_MODEL_UNREPORTED",
    "CODEX_LOGIN_FAILED": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_CHATGPT_LOGIN_NOT_CONFIRMED": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_HOME_OVERRIDE_REFUSED": "CODEX_PREFLIGHT_STOP",
    "CODEX_AUTH_HOME_UNAVAILABLE": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_EXIT_NONZERO": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_TURN_FAILED": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_EXEC_FAILED": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_PROFILE_UNAVAILABLE": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_INSTALL_MISSING": "CODEX_QUOTA_OR_AUTH_FAIL",
    "CODEX_NODE_UNAVAILABLE": "CODEX_QUOTA_OR_AUTH_FAIL",
}


def emit(marker, obj):
    print(
        marker
        + " "
        + json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")),
        flush=True,
    )


def sha256_file(path):
    try:
        p = Path(path)
        if not p.is_file():
            return None
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def validate_preflight_context(env):
    auth.req(env.get("P5_MODE") == PREFLIGHT_MODE, "PREFLIGHT_MODE_REFUSED")
    auth.req(
        all(env.get(k) == v for k, v in EXPECTED_ENV.items()) and env.get("RUNNER_DEBUG") != "1",
        "CONTEXT_REFUSED",
    )
    for key in FORBIDDEN_PRESENT:
        auth.req(not env.get(key), "PREFLIGHT_SECRET_PRESENT")
    run_id = env.get("GITHUB_RUN_ID", "")
    sha = env.get("GITHUB_SHA", "")
    auth.req(
        re.fullmatch(r"[1-9][0-9]{0,19}", run_id) is not None
        and auth.HEX40.fullmatch(sha) is not None
        and env.get("GITHUB_WORKFLOW_SHA") == sha,
        "RUN_REFUSED",
    )
    return run_id, sha


def run_preflight(env=None, *, transport=None):
    target_env = os.environ if env is None else env
    run_id, sha = validate_preflight_context(target_env)
    for key in FORBIDDEN_PRESENT:
        target_env.pop(key, None)
    codex = transport if transport is not None else codex_session.CodexQuotaTransport(target_env)
    checked_version = auth.require_supported_codex_cli(getattr(codex, "cli_version", None))
    before = codex.current_binaries() if isinstance(codex, codex_session.CodexQuotaTransport) else {
        "node_sha256": sha256_file(getattr(codex, "node_exe", None) or ""),
        "codex_js_sha256": sha256_file(getattr(codex, "codex_bin", None) or ""),
        "python_sha256": sha256_file(sys.executable),
    }
    if isinstance(codex, codex_session.CodexQuotaTransport):
        codex.expected_binaries = dict(before)
    codex.preflight_chatgpt_login()
    codex.preflight_session_recording()
    body = auth.canonical_json(
        {
            "transport": "codex_chatgpt_plus_quota",
            "billing_mode": "chatgpt_login",
            "gpt_billing_evidence": auth.GPT_BILLING_EVIDENCE,
            "fallback_to_openai_api": False,
            "output_max_tokens": PREFLIGHT_OUTPUT_TOKEN_LIMIT,
            "system_prompt": PREFLIGHT_PROMPT,
            "user_content": "preflight",
        }
    )
    raw = codex.call(body)  # exactly one call; no retry
    doc, inp, out, cost = auth.inspect_codex_response(raw)
    auth.req(cost == 0, "USAGE_ABOVE_BOUND")
    auth.req(doc.get("codex_cli_version") == checked_version, "CODEX_CLI_VERSION_CHANGED")
    content = doc["choices"][0]["message"]["content"]
    try:
        parsed = json.loads(content)
    except Exception:
        parsed = None
    answer_ok = type(parsed) is dict and parsed == {"preflight": "ok"}
    binaries = {
        "node_sha256": sha256_file(getattr(codex, "node_exe", None) or ""),
        "codex_js_sha256": sha256_file(getattr(codex, "codex_bin", None) or ""),
        "python_sha256": sha256_file(sys.executable),
    }
    auth.req(binaries == before, "CODEX_BINARY_MISMATCH")
    result = {
        "mode": PREFLIGHT_MODE,
        "scope": "LAB_ONLY",
        "run_id": run_id,
        "source_sha": sha,
        "model_selection": auth.CODEX_MODEL_SELECTION,
        "model_initial": doc["model_initial"],
        "model_effective": doc["model_effective"],
        "model_recorded": doc["model"],
        "rerouted": doc["rerouted"],
        "model_allowlisted": doc["model_effective"] in auth.CODEX_MODEL_ALLOWLIST,
        "model_evidence_source": doc.get("codex_model_evidence_source"),
        "backend_model_attestation": auth.CODEX_BACKEND_MODEL_ATTESTATION,
        "paid_route_authorized": False,
        "paid_credits_and_autoreload": "OWNER_CONFIRMATION_REQUIRED",
        "codex_session_id_sha256": hashlib.sha256(doc["id"].encode("ascii")).hexdigest(),
        "codex_rollout_sha256": doc.get("codex_rollout_sha256"),
        "codex_cli_version": doc.get("codex_cli_version"),
        "input_tokens": inp,
        "output_tokens": out,
        "output_within_limit": out <= PREFLIGHT_OUTPUT_TOKEN_LIMIT,
        "answer_matches_fixed_json": answer_ok,
        "answer_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "prompt_sha256": hashlib.sha256(PREFLIGHT_PROMPT.encode("utf-8")).hexdigest(),
        "gpt_billing_evidence": auth.GPT_BILLING_EVIDENCE,
        "neon_used": False,
        "deepseek_used": False,
        "permit_used": False,
        "reservation_used": False,
        "api_cost_micro_usd": 0,
        **binaries,
    }
    marker = (
        "CODEX_PREFLIGHT_PASS"
        if (answer_ok and out <= PREFLIGHT_OUTPUT_TOKEN_LIMIT)
        else "CODEX_PREFLIGHT_ANSWER_UNEXPECTED"
    )
    return marker, result


def main():
    auth.req(
        sys.platform == "win32"
        and sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and sys.flags.no_site,
        "PLATFORM",
    )
    local = os.environ.get("LOCALAPPDATA", "")
    auth.req(bool(local), "PLATFORM")
    expected_py = Path(local) / "GENERAL" / "operador-venv" / "Scripts" / "python.exe"
    auth.req(
        Path(sys.executable) == expected_py and expected_py.resolve(strict=True) == expected_py,
        "PLATFORM",
    )
    marker, result = run_preflight()
    emit(marker, result)
    if marker != "CODEX_PREFLIGHT_PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as exc:
        code = (
            exc.args[0]
            if isinstance(exc, auth.Stop)
            and len(exc.args) == 1
            and type(exc.args[0]) is str
            and re.fullmatch(r"[A-Z0-9_]{3,60}", exc.args[0]) is not None
            else "UNVERIFIED_STOP"
        )
        details = {"stop_code": code}
        if code in ("CODEX_CLI_TOO_OLD", "CODEX_CLI_VERSION_UNKNOWN"):
            details["codex_cli_version"] = auth.closed_codex_cli_version(
                getattr(exc, "codex_cli_version", None)
            )
            details["minimum_codex_cli_version"] = auth.CODEX_MIN_CLI_VERSION
        emit(CODE_MAP.get(code, "CODEX_PREFLIGHT_STOP"), details)
        raise SystemExit(2) from None
