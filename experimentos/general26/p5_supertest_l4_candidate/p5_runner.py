"""GitHub Actions LAB runner for P5 SUPERTEST L4 (GPT x DeepSeek).

Executed under `python -I -B -S`.
- Uses pinned psycopg==3.3.11 (PSYCOPG_IMPL=python) + certifi==2026.10.23 with
  strict libpq verification (160000<=v<190000 or v==190000), sslmode=verify-full,
  and channel_binding=require to talk to the dedicated Neon LAB role
  general_lab_p5_once (NEVER general_lab_p2_once).
- Reserves the full 50,000 micro-USD cap durably in general_p5_once BEFORE the
  first provider HTTPS POST.
- Uses stdlib HTTPS only for provider calls, pops all secrets from os.environ
  immediately, and emits only closed-vocabulary JSON output.
"""
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import ssl
import stat
import sys
import tempfile
import urllib.error
import urllib.request

import p5_authority as auth

SITE_NAME = "general26-p5-l4-site"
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
KNOWN_DB_ERRORS = frozenset(
    (
        "P5_ONCE_SCOPE_DENIED",
        "P5_ONCE_PARAM_INVALID",
        "P5_ONCE_ALREADY_RESERVED",
        "P5_ONCE_PERMIT_DENIED",
        "P5_ONCE_CAP_DENIED",
        "P5_ONCE_SETTLE_DENIED",
        "P5_ONCE_UNCERTAIN_DENIED",
        "P5_ONCE_EVIDENCE_DENIED",
        "P5_ONCE_EVIDENCE_ORDER_DENIED",
        "P5_ONCE_EVIDENCE_INCOMPLETE",
        "DURABLE_FENCE_INVALID",
    )
)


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


def supported_libpq(version):
    # Matches P2 proven hosted ubuntu-24.04 libpq gate (16..18 and exact 19.0).
    return type(version) is int and (160000 <= version < 190000 or version == 190000)


def actual_libpq():
    found = set()
    for line in Path("/proc/self/maps").read_text(encoding="ascii").splitlines():
        parts = line.split(None, 5)
        if len(parts) == 6 and "/libpq.so." in parts[5]:
            found.add(parts[5])
    auth.req(len(found) == 1, "DRIVER_REFUSED")
    path = Path(found.pop())
    auth.req(
        re.fullmatch(r"/usr/lib/x86_64-linux-gnu/libpq\.so\.5(?:\.\d+)*", str(path)) is not None
        and path.resolve(strict=True) == path,
        "DRIVER_REFUSED",
    )
    for part in [path, *path.parents]:
        info = part.stat()
        auth.req(info.st_uid == 0 and info.st_mode & 0o022 == 0, "DRIVER_REFUSED")
    auth.req(stat.S_ISREG(path.stat().st_mode), "DRIVER_REFUSED")


def verified_driver(site):
    auth.req("psycopg" not in sys.modules, "DRIVER_REFUSED")
    auth.req(
        site.is_dir()
        and not site.is_symlink()
        and site.resolve(strict=True) == site
        and site.stat().st_uid == os.getuid()
        and site.stat().st_mode & 0o077 == 0,
        "DRIVER_REFUSED",
    )
    sys.path.insert(0, str(site))
    os.environ["PSYCOPG_IMPL"] = "python"
    import certifi
    import psycopg

    auth.req(
        psycopg.pq.__impl__ == "python"
        and importlib.metadata.version("psycopg") == "3.3.11"
        and importlib.metadata.version("certifi") == "2026.10.23",
        "DRIVER_REFUSED",
    )
    auth.req(
        site in Path(psycopg.__file__).resolve(strict=True).parents
        and site in Path(certifi.__file__).resolve(strict=True).parents,
        "DRIVER_REFUSED",
    )
    version = psycopg.pq.version()
    auth.req(supported_libpq(version), "DRIVER_VERSION_REFUSED")
    actual_libpq()
    ca = Path(certifi.where()).resolve(strict=True)
    auth.req(ca == site / "certifi" / "cacert.pem", "CA_REFUSED")
    ctx = ssl.create_default_context(cafile=str(ca))
    auth.req(
        ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None,
        "CA_REFUSED",
    )
    return psycopg, ca


def _classify_db_error(exc):
    diag = getattr(exc, "diag", None)
    primary = getattr(diag, "message_primary", None) if diag is not None else None
    if type(primary) is str and primary in KNOWN_DB_ERRORS:
        return primary
    sqlstate = getattr(exc, "sqlstate", None)
    if sqlstate in ("28P01", "28000"):
        return "DURABLE_DB_AUTH_REFUSED"
    if sqlstate == "53300":
        return "DURABLE_DB_CONN_LIMIT"
    return "DURABLE_DB_ERROR"


class NeonDurableAuthority:
    """Dedicated Neon LAB durable one-shot authority (schema general_p5_once)."""

    def __init__(self, psycopg_mod, *, host, password, ca_path):
        self._psycopg = psycopg_mod
        self._session_fence = None
        try:
            self._conn = psycopg_mod.connect(
                host=host,
                port=5432,
                dbname=auth.DB_NAME,
                user=auth.DB_ROLE,
                password=password,
                sslmode="verify-full",
                sslrootcert=str(ca_path),
                channel_binding="require",
                connect_timeout=15,
                autocommit=False,
            )
        except Exception as exc:
            raise auth.Stop(_classify_db_error(exc)) from None

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass

    def _call_jsonb(self, sql, params):
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
            self._conn.commit()
        except Exception as exc:
            try:
                self._conn.rollback()
            except Exception:
                pass
            raise auth.Stop(_classify_db_error(exc)) from None
        auth.req(row is not None and type(row[0]) is dict, "DURABLE_DB_INVALID")
        return row[0]

    def admit_and_reserve(self, envelope):
        res = self._call_jsonb(
            "SELECT general_p5_once.admit_and_reserve(%s,%s,%s,%s,%s,%s)",
            (
                envelope["permit_id"],
                envelope["envelope_sha256"],
                envelope["owner_gate_sha256"],
                envelope["run_id"],
                envelope["source_sha"],
                envelope["plan_sha256"],
            ),
        )
        # Keep the admission session fence only in memory; never report or persist it.
        fence = res.pop("session_fence", None) if type(res) is dict else None
        auth.req(type(fence) is str and auth.HEX64.fullmatch(fence) is not None, "DURABLE_FENCE_INVALID")
        self._session_fence = fence
        return res

    def record_call_evidence(self, envelope, step_index, evidence_canonical, evidence_sha256):
        auth.req(self._session_fence is not None, "DURABLE_FENCE_INVALID")
        return self._call_jsonb(
            "SELECT general_p5_once.record_call_evidence(%s,%s,%s,%s,%s,%s)",
            (
                envelope["permit_id"],
                envelope["envelope_sha256"],
                self._session_fence,
                step_index,
                evidence_canonical,
                evidence_sha256,
            ),
        )

    def settle_run(
        self,
        envelope,
        observed_actual_micro,
        provider_calls,
        receipt_sha256,
        evidence_canonical,
        evidence_sha256,
    ):
        # Records observations only (SETTLED_PENDING_AUDIT); reserved_micro stays 50,000.
        auth.req(self._session_fence is not None, "DURABLE_FENCE_INVALID")
        return self._call_jsonb(
            "SELECT general_p5_once.settle_run(%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                envelope["permit_id"],
                envelope["envelope_sha256"],
                self._session_fence,
                observed_actual_micro,
                provider_calls,
                receipt_sha256,
                evidence_canonical,
                evidence_sha256,
            ),
        )

    def mark_uncertain(self, envelope, provider_calls):
        return self._call_jsonb(
            "SELECT general_p5_once.mark_uncertain(%s,%s,%s)",
            (
                envelope["permit_id"],
                envelope["envelope_sha256"],
                provider_calls,
            ),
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
    prior_raw = env.get("P5_PRIOR_EXPOSURE_MICRO", "0")
    auth.req(
        type(prior_raw) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,7})", prior_raw) is not None,
        "PRIOR_EXPOSURE_INVALID",
    )
    prior_exposure = int(prior_raw)
    auth.check_budget_invariants(prior_exposure)
    allowed_lab = frozenset(auth.SECRETS)
    auth.req(
        not any(
            k.upper().startswith(("PG", "SSL_CERT_", "OPENSSL_", "PSYCOPG_"))
            or k.upper() == "SSLKEYLOGFILE"
            or (k.upper().startswith("GENERAL_LAB_") and k.upper() not in allowed_lab)
            for k in env
        ),
        "ENV_REFUSED",
    )
    return run_id, sha, gate, prior_exposure


def pop_secrets(env, *, require_db=True):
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
    db_creds = None
    host = env.pop("GENERAL_LAB_PGHOST", None)
    db_pw = env.pop("GENERAL_LAB_P5_ONCE_PASSWORD", None)
    if require_db:
        auth.req(type(host) is str and type(db_pw) is str and bool(db_pw), "DB_SECRET_MISSING")
        auth.req(
            re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", host) is not None
            and hashlib.sha256(host.encode("ascii")).hexdigest() == auth.HOST_PIN
            and db_pw == db_pw.strip()
            and "\n" not in db_pw
            and "\r" not in db_pw
            and db_pw.isascii(),
            "DB_SECRET_SHAPE",
        )
        db_creds = (host, db_pw)
    return keys, db_creds


def direct_post(provider, api_key, body, *, now_fn, cafile=None):
    auth.check_expiry(now_fn())
    auth.req(
        not any(os.environ.get(v) for v in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE")),
        "TLS_REFUSED",
    )
    endpoint = auth.TARIFFS[provider]["endpoint"]
    ctx = ssl.create_default_context(cafile=str(cafile) if cafile is not None else None)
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


def run(
    env=None,
    *,
    now_fn=None,
    post_fn=None,
    durable_authority=None,
    report_fn=report,
    receipt_dir=None,
):
    target_env = os.environ if env is None else env
    clock = (lambda: datetime.now(timezone.utc)) if now_fn is None else now_fn
    keys = {}
    owned_durable = None
    ca_path = None
    try:
        run_id, sha, gate, prior_exposure = validate_context(target_env)
        auth.check_expiry(clock())
        keys, db_creds = pop_secrets(target_env, require_db=(durable_authority is None))

        envelope = auth.build_authorization_envelope(
            run_id=run_id,
            source_sha=sha,
            owner_gate_sha256=gate,
            openai_key_sha256=auth.sha256_bytes(keys["openai"].encode("ascii")),
            deepseek_key_sha256=auth.sha256_bytes(keys["deepseek"].encode("ascii")),
            prior_exposure_micro=prior_exposure,
        )

        report_fn(
            "P5_L4_ADMISSION",
            {
                "domain": auth.DOMAIN,
                "scope": auth.SCOPE,
                "protocol_scope": auth.PROTOCOL_SCOPE,
                "operational_go": auth.OPERATIONAL_GO,
                "global_l4_declared": auth.GLOBAL_L4_DECLARED,
                "permit_id": envelope["permit_id"],
                "envelope_sha256": envelope["envelope_sha256"],
                "plan_sha256": envelope["plan_sha256"],
                "run_id": run_id,
                "source_sha": sha,
                "owner_gate_sha256": gate,
                "ratification_comment_id": auth.RATIFICATION_COMMENT_ID,
                "ratification_correction_comment_id": auth.RATIFICATION_CORRECTION_COMMENT_ID,
                "expires_at_utc": auth.EXPIRES_AT_ISO,
                "run_cap_micro_usd": auth.RUN_CAP_MICRO,
                "worst_case_plan_micro_usd": auth.WORST_CASE_TOTAL_MICRO,
                "legacy_hold_micro_usd": auth.LEGACY_HOLD_MICRO,
                "prior_exposure_micro_usd": prior_exposure,
                "legacy_hold_untouched": True,
                "aggregate_cap_micro_usd": auth.AGGREGATE_CAP_MICRO,
                "provider_calls": 0,
            },
        )

        if durable_authority is None:
            temp_root = Path(target_env["RUNNER_TEMP"])
            auth.req(temp_root.is_absolute() and temp_root.resolve(strict=True) == temp_root, "CONTEXT_REFUSED")
            psycopg_mod, ca_path = verified_driver(temp_root / SITE_NAME)
            host, db_pw = db_creds
            owned_durable = NeonDurableAuthority(
                psycopg_mod, host=host, password=db_pw, ca_path=ca_path
            )
            durable = owned_durable
        else:
            durable = durable_authority

        out_root = (
            Path(receipt_dir)
            if receipt_dir is not None
            else Path(target_env.get("RUNNER_TEMP", tempfile.gettempdir()))
        )
        with tempfile.TemporaryDirectory(prefix="general26-p5-l4-") as tmpdir:
            os.chmod(tmpdir, 0o700)
            db_path = Path(tmpdir) / "p5_run_ledger.sqlite3"
            authority = auth.RunAuthority(db_path, envelope=envelope)
            try:
                authority.initialize_once()
                transport = (
                    (
                        lambda provider, body: direct_post(
                            provider, keys[provider], body, now_fn=clock, cafile=ca_path
                        )
                    )
                    if post_fn is None
                    else post_fn
                )
                receipt = auth.execute_supertest(
                    authority,
                    durable,
                    transport,
                    envelope=envelope,
                    now_fn=clock,
                    report_fn=report_fn,
                )
            finally:
                authority.close()

        receipt_path = out_root / "p5_supertest_l4_receipt.json"
        receipt_path.write_bytes(auth.canonical_json(receipt) + b"\n")
        return receipt
    finally:
        if owned_durable is not None:
            owned_durable.close()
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
