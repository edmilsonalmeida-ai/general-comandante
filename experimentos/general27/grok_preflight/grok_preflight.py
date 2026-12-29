r"""Grok-only PREFLIGHT for GENERAL #27 (owner: "Onde tem o DeepSeek, vou colocar voce tambem" / X Premium).

Runs on GENERAL-LAB-WINDOWS via the workflow general27-grok-preflight-lab.yml (environment lab).

- Exactly ONE Grok Build CLI call, headless, with the owner's native X subscription login.
  No credential is copied or read. Fresh empty temporary working directory. Fixed synthetic prompt.
  85 s timeout, no retry, no fallback, API keys forbidden.
- Model proven from the CLI's own output for the new session (system/init line of
  streaming-messages-json, matched to the client-chosen session id) and cross-checked with the
  session summary written by the CLI for that same session, opened read-only by exact path.
- Uses NO DeepSeek, NO Neon/PostgreSQL, NO permit, NO reservation and NO GitHub secret.
- stdout: one closed-vocabulary marker line with hashes, the model name and token counts.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

if "grok_session" not in sys.modules:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
import grok_session as gs

PREFLIGHT_MODE = "grok_preflight"
PREFLIGHT_PROMPT = (
    "Preflight LAB sintetico. Nao use ferramentas, rede nem arquivos. "
    'Responda somente com este JSON exato: {"preflight":"ok"}'
)
PREFLIGHT_OUTPUT_TOKEN_LIMIT = 2000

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
    "XAI_API_KEY",
    "GROK_CODE_XAI_API_KEY",
    "GENERAL_LAB_P5_OPENAI_API_KEY",
    "OPENAI_API_KEY",
    "GENERAL_LAB_PGHOST",
    "GENERAL_LAB_P5_ONCE_PASSWORD",
    "GENERAL_LAB_P5_DEEPSEEK_API_KEY",
    "GENERAL_LAB_P2_ONCE_PASSWORD",
)
HEX40 = re.compile(r"[a-f0-9]{40}\Z")
HEX64 = re.compile(r"[a-f0-9]{64}\Z")

PUBLIC_MARKERS = frozenset({
    "GROK_PREFLIGHT_PASS",
    "GROK_CLI_MISSING",
    "GROK_CLI_TOO_OLD",
    "GROK_CLI_VERSION_UNKNOWN",
    "GROK_AUTH_MISSING_OR_EXPIRED",
    "GROK_API_KEY_PRESENT",
    "GROK_MODEL_UNREPORTED",
    "GROK_MODEL_NOT_ALLOWLISTED",
    "GROK_TOOL_REQUESTED",
    "GROK_TIMEOUT",
    "GROK_QUOTA_OR_AUTH_FAIL",
    "GROK_PREFLIGHT_ANSWER_UNEXPECTED",
    "GROK_PREFLIGHT_STOP",
})

CODE_MAP = {
    "GROK_TIMEOUT": "GROK_TIMEOUT",
    "GROK_CLI_MISSING": "GROK_CLI_MISSING",
    "GROK_CLI_TOO_OLD": "GROK_CLI_TOO_OLD",
    "GROK_CLI_VERSION_UNKNOWN": "GROK_CLI_VERSION_UNKNOWN",
    "GROK_API_KEY_PRESENT": "GROK_API_KEY_PRESENT",
    "GROK_AUTH_MISSING_OR_EXPIRED": "GROK_AUTH_MISSING_OR_EXPIRED",
    "GROK_AUTH_HOME_UNAVAILABLE": "GROK_AUTH_MISSING_OR_EXPIRED",
    "GROK_QUOTA_OR_AUTH_FAIL": "GROK_QUOTA_OR_AUTH_FAIL",
    "GROK_MODEL_UNREPORTED": "GROK_MODEL_UNREPORTED",
    "GROK_MODEL_NOT_ALLOWLISTED": "GROK_MODEL_NOT_ALLOWLISTED",
    "GROK_TOOL_REQUESTED": "GROK_TOOL_REQUESTED",
}


def emit(marker, obj):
    if marker not in PUBLIC_MARKERS:
        marker = "GROK_PREFLIGHT_STOP"
    print(
        marker
        + " "
        + json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")),
        flush=True,
    )


def validate_preflight_context(env):
    gs.req(env.get("G27_MODE") == PREFLIGHT_MODE, "PREFLIGHT_MODE_REFUSED")
    gs.req(
        all(env.get(k) == v for k, v in EXPECTED_ENV.items()) and env.get("RUNNER_DEBUG") != "1",
        "CONTEXT_REFUSED",
    )
    for key, value in env.items():
        upper = key.upper()
        if value and (upper in FORBIDDEN_PRESENT or upper.startswith("GENERAL_LAB_P2_")):
            raise gs.Stop("GROK_API_KEY_PRESENT" if upper in gs.API_KEY_ENV else "PREFLIGHT_SECRET_PRESENT")
        if upper.startswith(("SSL_CERT_", "OPENSSL_", "PG", "PSYCOPG_")) or upper in ("SSLKEYLOGFILE", "NODE_OPTIONS"):
            raise gs.Stop("ENVIRONMENT_REFUSED")
    run_id = env.get("GITHUB_RUN_ID", "")
    sha = env.get("GITHUB_SHA", "")
    gs.req(
        re.fullmatch(r"[1-9][0-9]{0,19}", run_id) is not None
        and HEX40.fullmatch(sha) is not None
        and env.get("GITHUB_WORKFLOW_SHA") == sha,
        "RUN_REFUSED",
    )
    return run_id, sha


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


def evaluate_call(res):
    """Apply closed checks to one call result. Returns (model, evidence dict). Raises Stop."""
    stream = res["stream"]
    summary = res["summary"]
    if res["failure_class"] is not None:
        raise gs.Stop(res["failure_class"])
    gs.req(not stream["malformed"], "GROK_OUTPUT_MALFORMED")
    gs.req(stream["init_seen"], "GROK_MODEL_UNREPORTED")
    gs.req(stream["session_matches"], "GROK_SESSION_MISMATCH")
    # Authentication source proven by the CLI itself: must be the cached subscription login.
    gs.req(stream["api_key_source"] == "oauth", "GROK_API_KEY_PRESENT" if stream["api_key_source"] == "user" else "GROK_AUTH_SOURCE_UNREPORTED")
    gs.req(stream["tool_events"] == 0, "GROK_TOOL_REQUESTED")
    gs.req(stream["result_seen"] and stream["result_is_error"] is False, "GROK_QUOTA_OR_AUTH_FAIL")
    gs.req(stream["stop_reason"] in ("end_turn", "stop", None), "GROK_PREFLIGHT_STOP")
    if stream["num_turns"] is not None:
        gs.req(stream["num_turns"] <= 1, "GROK_TOOL_REQUESTED")
    # Billing signal: cost is stamped for API-key traffic; a positive cost means STOP.
    gs.req(not stream["cost_positive"] and not stream["cost_partial"], "GROK_BILLING_SIGNAL")
    model = stream["init_model"]
    gs.req(model is not None, "GROK_MODEL_UNREPORTED")
    gs.req(model in gs.GROK_MODEL_ALLOWLIST, "GROK_MODEL_NOT_ALLOWLISTED")
    for other in list(stream["assistant_models"]) + list(stream["model_usage_models"]):
        gs.req(other is not None, "GROK_MODEL_UNREPORTED")
        gs.req(other == model, "GROK_MODEL_NOT_ALLOWLISTED" if other not in gs.GROK_MODEL_ALLOWLIST else "GROK_MODEL_MISMATCH")
    # Session record written by the CLI for this new session only.
    gs.req(summary["status"] == "FOUND", "GROK_MODEL_UNREPORTED")
    gs.req(summary["info_id_matches"] is not False, "GROK_SESSION_MISMATCH")
    recorded = summary["current_model_id"]
    gs.req(recorded is not None, "GROK_MODEL_UNREPORTED")
    if recorded != model:
        raise gs.Stop("GROK_MODEL_NOT_ALLOWLISTED" if recorded not in gs.GROK_MODEL_ALLOWLIST else "GROK_MODEL_MISMATCH")
    usage = stream["usage"]
    inp = usage.get("input_tokens")
    out = usage.get("output_tokens")
    gs.req(type(inp) is int and type(out) is int, "GROK_USAGE_UNREPORTED")
    cache_read = usage.get("cache_read_input_tokens") or 0
    cache_creation = usage.get("cache_creation_input_tokens") or 0
    evidence = {
        "init_model": model,
        "session_model": recorded,
        "assistant_models": sorted(set(stream["assistant_models"])),
        "model_usage_models": sorted(set(stream["model_usage_models"])),
        "api_key_source": stream["api_key_source"],
        "summary_sha256": summary["summary_sha256"],
        "tool_events": stream["tool_events"],
        "num_turns": stream["num_turns"],
        "stop_reason": stream["stop_reason"],
        "cost_reported": stream["cost_present"],
    }
    return model, inp + cache_read + cache_creation, out, evidence


def run_preflight(env=None, *, transport=None):
    target_env = os.environ if env is None else env
    run_id, sha = validate_preflight_context(target_env)
    grok = transport if transport is not None else gs.GrokQuotaTransport(target_env)
    checked_version = grok.preflight_cli_version()
    before = grok.current_binaries()
    res = grok.call(PREFLIGHT_PROMPT)  # exactly one call; no retry
    model, inp, out, evidence = evaluate_call(res)
    after = grok.current_binaries()
    gs.req(after == before, "GROK_BINARY_MISMATCH")
    content = res["stream"]["result_text"]
    content = content if type(content) is str else ""
    try:
        parsed = json.loads(content.strip())
    except Exception:
        parsed = None
    answer_ok = type(parsed) is dict and parsed == {"preflight": "ok"}
    result = {
        "mode": PREFLIGHT_MODE,
        "scope": "LAB_ONLY",
        "run_id": run_id,
        "source_sha": sha,
        "model_selection": gs.GROK_MODEL_SELECTION,
        "model_recorded": model,
        "model_allowlist": sorted(gs.GROK_MODEL_ALLOWLIST),
        "model_evidence_source": gs.GROK_MODEL_EVIDENCE_SOURCE,
        "backend_model_attestation": gs.GROK_BACKEND_MODEL_ATTESTATION,
        "auth_source": evidence["api_key_source"],
        "grok_cli_version": checked_version,
        "grok_session_id_sha256": hashlib.sha256(res["session_id"].encode("ascii")).hexdigest(),
        "grok_evidence_sha256": hashlib.sha256(_canonical(evidence).encode("ascii")).hexdigest(),
        "grok_session_summary_sha256": evidence["summary_sha256"],
        "input_tokens": inp,
        "output_tokens": out,
        "output_within_limit": out <= PREFLIGHT_OUTPUT_TOKEN_LIMIT,
        "answer_matches_fixed_json": answer_ok,
        "answer_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "prompt_sha256": hashlib.sha256(PREFLIGHT_PROMPT.encode("utf-8")).hexdigest(),
        "cost_reported_by_cli": evidence["cost_reported"],
        "quota_vs_prepaid_credit": "OWNER_CHECK_USAGE_PAGE_REQUIRED",
        "tools_fully_disabled_by_cli": False,
        "api_key_used": False,
        "tools_used": False,
        "neon_used": False,
        "deepseek_used": False,
        "permit_used": False,
        **after,
    }
    marker = (
        "GROK_PREFLIGHT_PASS"
        if (answer_ok and out <= PREFLIGHT_OUTPUT_TOKEN_LIMIT)
        else "GROK_PREFLIGHT_ANSWER_UNEXPECTED"
    )
    return marker, result


def main():
    gs.req(
        sys.platform == "win32"
        and sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and sys.flags.no_site,
        "PLATFORM",
    )
    local = os.environ.get("LOCALAPPDATA", "")
    gs.req(bool(local), "PLATFORM")
    expected_py = Path(local) / "GENERAL" / "operador-venv" / "Scripts" / "python.exe"
    gs.req(
        Path(sys.executable) == expected_py and expected_py.resolve(strict=True) == expected_py,
        "PLATFORM",
    )
    marker, result = run_preflight()
    emit(marker, result)
    if marker != "GROK_PREFLIGHT_PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as exc:
        code = (
            exc.args[0]
            if isinstance(exc, gs.Stop)
            and len(exc.args) == 1
            and type(exc.args[0]) is str
            and re.fullmatch(r"[A-Z0-9_]{3,60}", exc.args[0]) is not None
            else "UNVERIFIED_STOP"
        )
        details = {"stop_code": code}
        if code in ("GROK_CLI_TOO_OLD", "GROK_CLI_VERSION_UNKNOWN"):
            details["grok_cli_version"] = getattr(exc, "grok_cli_version", None)
            details["minimum_grok_cli_version"] = gs.GROK_MIN_CLI_VERSION
        emit(CODE_MAP.get(code, "GROK_PREFLIGHT_STOP"), details)
        raise SystemExit(2) from None
