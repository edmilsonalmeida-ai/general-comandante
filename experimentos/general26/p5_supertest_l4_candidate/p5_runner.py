"""GitHub Actions LAB runner for P5 SUPERTEST L4 (GPT x DeepSeek).

Executed under `python -I -B -S`. Uses stdlib HTTPS only, pops secrets from
os.environ immediately, enforces strict context/TLS/expiry/cap guards, and emits
only closed-vocabulary output (no secrets, no raw prompts or free-text replies).
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile
import urllib.error
import urllib.request

import p5_authority as auth

WORKFLOW_REF = (
    "edmilsonalmeida-ai/general-comandante/"
    ".github/workflows/general26-p5-supertest-l4-lab.yml@refs/heads/main"
)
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
    "RUNNER_ENVIRONMENT": "github-hosted",
    "RUNNER_OS": "Linux",
    "RUNNER_ARCH": "X64",
    "GITHUB_WORKFLOW_REF": WORKFLOW_REF,
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def report(marker, obj):
    print(
        marker
        + " "
        + json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")),
        flush=True,
    )


def validate_context(env):
    auth.req(
        all(env.get(k) == v for k, v in EXPECTED_ENV.items())
        and env.get("RUNNER_DEBUG") != "1",
        "CONTEXT_REFUSED",
    )
    run_id = env.get("GITHUB_RUN_ID", "")
    sha = env.get("GITHUB_SHA", "")
    auth.req(
        re.fullmatch(r"[1-9][0-9]{0,19}", run_id) is not None
        and auth.HEX40.fullmatch(sha) is not None
        and env.get("GITHUB_WORKFLOW_SHA") == sha,
        "RUN_REFUSED",
    )
    gate = env.get("P5_OWNER_GATE_SHA256", "")
    auth.req(
        type(gate) is str and auth.HEX64.fullmatch(gate) is not None and gate != "0" * 64,
        "OWNER_GATE_INVALID",
    )
    auth.req(
        not any(env.get(v) for v in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE")),
        "TLS_REFUSED",
    )
    return run_id, sha, gate


def pop_secrets(env):
    keys = {}
    for secret_name, provider in (
        ("GENERAL_LAB_P5_OPENAI_API_KEY", "openai"),
        ("GENERAL_LAB_P5_DEEPSEEK_API_KEY", "deepseek"),
    ):
        val = env.pop(secret_name, None)
        auth.req(type(val) is str and len(val) > 0, "SECRET_MISSING")
        auth.req(
            val == val.strip()
            and "\n" not in val
            and "\r" not in val
            and 16 <= len(val) <= 512
            and val.isascii(),
            "SECRET_SHAPE",
        )
        keys[provider] = val
    return keys


def direct_post(provider, api_key, body, *, now_fn):
    auth.check_expiry(now_fn())
    auth.req(
        not any(os.environ.get(v) for v in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE")),
        "TLS_REFUSED",
    )
    endpoint = auth.TARIFFS[provider]["endpoint"]
    ctx = ssl.create_default_context()
    auth.req(ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED, "TLS_REFUSED")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect(),
        urllib.request.HTTPSHandler(context=ctx),
    )
    request = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with opener.open(request, timeout=60) as response:
            auth.req(
                response.status == 200 and response.geturl() == endpoint,
                "HTTP_REFUSED",
            )
            auth.req(
                response.headers.get_content_type() == "application/json",
                "CONTENT_TYPE",
            )
            raw = response.read(auth.MAX_RESPONSE_BYTES + 1)
            auth.req(0 < len(raw) <= auth.MAX_RESPONSE_BYTES, "RESPONSE_INVALID")
            return raw
    except auth.Stop:
        raise
    except urllib.error.HTTPError as exc:
        code = getattr(exc, "code", 0)
        if code in (401, 403):
            raise auth.Stop("PROVIDER_AUTH_REFUSED") from None
        if code == 429:
            raise auth.Stop("PROVIDER_RATE_LIMITED") from None
        raise auth.Stop("HTTP_REFUSED") from None
    except Exception:
        raise auth.Stop("TRANSPORT_ERROR") from None


def run(env=None, *, now_fn=None, post_fn=None, report_fn=report, receipt_dir=None):
    target_env = os.environ if env is None else env
    clock = (lambda: datetime.now(timezone.utc)) if now_fn is None else now_fn
    keys = {}
    try:
        run_id, sha, gate = validate_context(target_env)
        auth.check_expiry(clock())
        keys = pop_secrets(target_env)

        report_fn(
            "P5_L4_ADMISSION",
            {
                "domain": auth.DOMAIN,
                "scope": auth.SCOPE,
                "operational_go": auth.OPERATIONAL_GO,
                "run_id": run_id,
                "source_sha": sha,
                "owner_gate_sha256": gate,
                "ratification_comment_id": auth.RATIFICATION_COMMENT_ID,
                "ratification_correction_comment_id": auth.RATIFICATION_CORRECTION_COMMENT_ID,
                "expires_at_utc": auth.EXPIRES_AT_ISO,
                "run_cap_micro_usd": auth.RUN_CAP_MICRO,
                "legacy_hold_micro_usd": auth.LEGACY_HOLD_MICRO,
                "legacy_hold_untouched": True,
                "aggregate_cap_micro_usd": auth.AGGREGATE_CAP_MICRO,
                "provider_calls": 0,
            },
        )

        out_root = Path(receipt_dir) if receipt_dir is not None else Path(
            target_env.get("RUNNER_TEMP", tempfile.gettempdir())
        )
        with tempfile.TemporaryDirectory(prefix="general26-p5-l4-") as tmpdir:
            os.chmod(tmpdir, 0o700)
            db_path = Path(tmpdir) / "p5_run_ledger.sqlite3"
            authority = auth.RunAuthority(
                db_path,
                run_id=run_id,
                source_sha=sha,
                owner_gate_sha256=gate,
            )
            try:
                authority.initialize_once()
                transport = (
                    (lambda provider, body: direct_post(provider, keys[provider], body, now_fn=clock))
                    if post_fn is None
                    else post_fn
                )
                receipt = auth.execute_supertest(
                    authority,
                    transport,
                    now_fn=clock,
                    report_fn=report_fn,
                )
            finally:
                authority.close()

        receipt_path = out_root / "p5_supertest_l4_receipt.json"
        receipt_path.write_bytes(auth.canonical_json(receipt) + b"\n")
        return receipt
    finally:
        for secret_name in auth.SECRETS:
            target_env.pop(secret_name, None)
        keys.clear()


def main():
    auth.req(
        sys.platform == "linux"
        and sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and sys.flags.no_site,
        "PLATFORM",
    )
    run()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = (
            exc.args[0]
            if isinstance(exc, auth.Stop)
            and len(exc.args) == 1
            and type(exc.args[0]) is str
            and re.fullmatch(r"[A-Z0-9_]{3,60}", exc.args[0]) is not None
            else "UNVERIFIED_STOP"
        )
        print("P5_L4_STOP " + code, flush=True)
        raise SystemExit(2) from None
