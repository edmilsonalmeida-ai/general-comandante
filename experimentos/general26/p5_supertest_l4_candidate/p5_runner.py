r"""GitHub Actions LAB runner for P5 SUPERTEST L4 (GPT Codex Plus x DeepSeek API).

Executed on GENERAL-LAB-WINDOWS under:
  %LOCALAPPDATA%\GENERAL\operador-venv\Scripts\python.exe -I -B -S

Topology: single job on GENERAL-LAB-WINDOWS so the 5-turn alternating GPT x DeepSeek
dialogue stays inside ONE Neon durable one-shot session fence (general_lab_p5_once is
revoked to NOLOGIN atomically on admit_and_reserve):
- Neon LAB: reuses the P2-proven Windows signed libpq/psycopg 18.7 driver
  (%LOCALAPPDATA%\GENERAL-G4-SIGNED-CLIENT-18-7), sslmode=verify-full,
  channel_binding=require, gssencmode=disable.
- GPT side: reuses the 2026-12-09 Codex CLI precedent (runs 48397570082 & 48404199484)
  via personal ChatGPT Plus login (forced_login_method="chatgpt", --sandbox read-only,
  --ignore-user-config, tools/web/plugins/hooks/MCP disabled) in a fresh temp
  directory, with --model pinned and a fresh per-call CODEX_HOME (copy of the
  ChatGPT auth.json only) so the persisted rollout records the model. Zero OpenAI API key, zero fallback, zero retries.
- DeepSeek side: stdlib HTTPS POST with GENERAL_LAB_P5_DEEPSEEK_API_KEY only.
- Public stdout emits ONLY closed-vocabulary JSON + SHA-256 digests (no free text).
"""
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

if "p5_authority" not in sys.modules:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
import p5_authority as auth
import p5_codex_session as codex_session
from p5_codex_session import (  # noqa: E402  (shared Codex path, also used by the preflight)
    CODEX_STRIP_ENV_RE,
    CHATGPT_LOGIN_RE,
    CodexQuotaTransport,
    build_codex_base_cfg,
    build_codex_exec_args,
    clean_codex_env,
    read_rollout_model_evidence,
    resolve_codex_home,
)

SIGNED_CLIENT_AREA = "GENERAL-G4-SIGNED-CLIENT-18-7"
EXPECTED_WINDOWS_LIBPQ_VERSION = 180007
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
    "RUNNER_ENVIRONMENT": "self-hosted",
    "RUNNER_OS": "Windows",
    "RUNNER_ARCH": "X64",
    "RUNNER_NAME": "GENERAL-LAB-WINDOWS",
    "GITHUB_WORKFLOW_REF": WORKFLOW_REF,
}
FORBIDDEN_ENV_KEYS = frozenset(("GENERAL_LAB_P5_OPENAI_API_KEY", "OPENAI_API_KEY"))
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
    # Matches the P2-proven Windows signed libpq 18.7 (180007).
    return type(version) is int and version == EXPECTED_WINDOWS_LIBPQ_VERSION


@contextmanager
def verified_windows_driver(env):
    """Load the P2-proven signed Windows libpq.dll + psycopg + certifi bundle."""
    auth.req(sys.platform == "win32", "PLATFORM")
    auth.req("psycopg" not in sys.modules, "DRIVER_REFUSED")
    local = env.get("LOCALAPPDATA", "")
    sysroot = env.get("SYSTEMROOT", "")
    auth.req(bool(local) and bool(sysroot), "DRIVER_REFUSED")
    root = Path(local) / SIGNED_CLIENT_AREA
    client = root / "client"
    site = root / "site"
    auth.req(
        client.is_dir()
        and not client.is_symlink()
        and site.is_dir()
        and not site.is_symlink(),
        "DRIVER_REFUSED",
    )
    sys.path.insert(0, str(site))
    os.environ["PSYCOPG_IMPL"] = "python"
    os.environ["PATH"] = str(client) + os.pathsep + str(Path(sysroot) / "System32")
    with os.add_dll_directory(str(client)):
        import certifi
        import psycopg
        from psycopg.pq import _pq_ctypes
        from ctypes import wintypes

        fn = ctypes.windll.kernel32.GetModuleFileNameW
        fn.argtypes = (wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
        fn.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(32768)
        n = fn(_pq_ctypes.pq._handle, buf, len(buf))
        ca = Path(certifi.where()).resolve(strict=True)
        auth.req(
            0 < n < len(buf)
            and Path(buf.value).resolve(strict=True) == client / "libpq.dll"
            and ca == site / "certifi" / "cacert.pem"
            and supported_libpq(psycopg.pq.version())
            and psycopg.pq.__impl__ == "python"
            and site in Path(psycopg.__file__).resolve(strict=True).parents,
            "DRIVER_REFUSED",
        )
        ctx = ssl.create_default_context(cafile=str(ca))
        auth.req(
            ctx.verify_mode == ssl.CERT_REQUIRED
            and ctx.check_hostname
            and ctx.keylog_filename is None,
            "CA_REFUSED",
        )
        os.environ["SSL_CERT_FILE"] = str(ca)
        yield psycopg, ca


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
                sslrootcert="system",
                channel_binding="require",
                gssencmode="disable",
                prepare_threshold=None,
                connect_timeout=15,
                autocommit=False,
                application_name="GENERAL26-P5-supertest-l4-once",
            )
            auth.req(
                self._conn.pgconn.ssl_in_use is True
                and self._conn.info.host == host
                and self._conn.info.port == 5432
                and self._conn.info.dbname == auth.DB_NAME
                and self._conn.info.user == auth.DB_ROLE,
                "DURABLE_DB_ERROR",
            )
        except auth.Stop:
            raise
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
        auth.req(row is not None and len(row) == 1 and type(row[0]) is dict, "DURABLE_DB_ERROR")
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
    for forbidden in FORBIDDEN_ENV_KEYS:
        auth.req(not env.get(forbidden), "OPENAI_API_KEY_FORBIDDEN")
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
        auth.HEX64.fullmatch(gate) is not None and gate != "0" * 64,
        "OWNER_GATE_INVALID",
    )
    prior_raw = env.get("P5_PRIOR_EXPOSURE_MICRO", "0")
    auth.req(re.fullmatch(r"0|[1-9][0-9]{0,9}", prior_raw) is not None, "PRIOR_EXPOSURE_INVALID")
    prior_exposure = int(prior_raw)
    auth.check_budget_invariants(prior_exposure)
    return run_id, sha, gate, prior_exposure


def pop_secrets(env, *, require_db=True):
    for forbidden in FORBIDDEN_ENV_KEYS:
        if env.pop(forbidden, None):
            raise auth.Stop("OPENAI_API_KEY_FORBIDDEN")
    host = env.pop("GENERAL_LAB_PGHOST", "")
    db_pass = env.pop("GENERAL_LAB_P5_ONCE_PASSWORD", "")
    deepseek_key = env.pop("GENERAL_LAB_P5_DEEPSEEK_API_KEY", "")
    if require_db:
        auth.req(
            type(host) is str
            and re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", host) is not None
            and hashlib.sha256(host.encode("ascii")).hexdigest() == auth.HOST_PIN,
            "DB_HOST_REFUSED",
        )
        auth.req(type(db_pass) is str and len(db_pass) >= 16, "DB_SECRET_MISSING")
    auth.req(
        type(deepseek_key) is str
        and len(deepseek_key) >= 16
        and deepseek_key.isascii()
        and not any(c.isspace() for c in deepseek_key),
        "SECRET_MISSING",
    )
    return host, db_pass, deepseek_key


def direct_post_deepseek(key, body, *, now_fn=None, cafile=None):
    """Single direct HTTPS POST to DeepSeek API. No retries, no redirects, no proxies."""
    clock = now_fn or (lambda: datetime.now(timezone.utc))
    auth.check_expiry(clock())
    auth.req(
        type(body) is bytes and 0 < len(body) <= auth.MAX_REQUEST_BODY_BYTES,
        "WIRE_SIZE",
    )
    url = auth.TARIFFS["deepseek"]["endpoint"]
    ctx = ssl.create_default_context(cafile=str(cafile)) if cafile else ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    auth.req(
        ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None,
        "TLS_CONTEXT",
    )
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect(),
        urllib.request.HTTPSHandler(context=ctx),
    )
    req_obj = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "general26-p5-supertest-l4/3",
        },
    )
    try:
        with opener.open(req_obj, timeout=35) as resp:
            auth.req(resp.status == 200 and resp.geturl() == url, "HTTP_STATUS")
            raw = resp.read(auth.MAX_RESPONSE_BYTES + 1)
            auth.req(0 < len(raw) <= auth.MAX_RESPONSE_BYTES, "RESPONSE_SIZE")
            return raw
    except auth.Stop:
        raise
    except urllib.error.HTTPError:
        raise auth.Stop("PROVIDER_HTTP_ERROR") from None
    except urllib.error.URLError:
        raise auth.Stop("PROVIDER_NETWORK_ERROR") from None
    except TimeoutError:
        raise auth.Stop("PROVIDER_TIMEOUT") from None


def run(
    env=None,
    *,
    post_fn=None,
    durable_authority=None,
    codex_transport=None,
    now_fn=None,
    report_fn=report,
    receipt_dir=None,
):
    target_env = os.environ if env is None else env
    clock = now_fn or (lambda: datetime.now(timezone.utc))
    host = ""
    db_pass = ""
    deepseek_key = ""
    owned_durable = None
    try:
        run_id, sha, gate, prior_exposure = validate_context(target_env)
        auth.check_expiry(clock())
        host, db_pass, deepseek_key = pop_secrets(target_env, require_db=(durable_authority is None))

        envelope = auth.build_authorization_envelope(
            run_id=run_id,
            source_sha=sha,
            owner_gate_sha256=gate,
            deepseek_key_sha256=auth.sha256_bytes(deepseek_key.encode("ascii")),
            prior_exposure_micro=prior_exposure,
        )

        # Preflight Codex ChatGPT Plus login BEFORE touching Neon / consuming the permit.
        if post_fn is None:
            codex = codex_transport if codex_transport is not None else CodexQuotaTransport(target_env)
            codex.preflight_chatgpt_login()
            codex.preflight_session_recording()
        else:
            codex = codex_transport

        out_root = Path(receipt_dir) if receipt_dir is not None else Path(target_env["RUNNER_TEMP"])
        auth.req(out_root.is_dir() and not out_root.is_symlink(), "TEMP_DIR_INVALID")

        def _execute_with(durable_obj, ca_path):
            with tempfile.TemporaryDirectory(prefix="p5-supertest-l4-") as tmpdir:
                db_path = Path(tmpdir) / "p5_run_ledger.sqlite3"
                authority = auth.RunAuthority(db_path, envelope=envelope)
                try:
                    authority.initialize_once()

                    def _dispatch(provider, body):
                        if provider == "openai":
                            return codex.call(body)
                        if provider == "deepseek":
                            return direct_post_deepseek(
                                deepseek_key, body, now_fn=clock, cafile=ca_path
                            )
                        raise auth.Stop("TARIFF_UNKNOWN")

                    transport = _dispatch if post_fn is None else post_fn
                    return auth.execute_supertest(
                        authority,
                        durable_obj,
                        transport,
                        envelope=envelope,
                        now_fn=clock,
                        report_fn=report_fn,
                    )
                finally:
                    authority.close()

        if durable_authority is not None:
            receipt = _execute_with(durable_authority, None)
        else:
            with verified_windows_driver(target_env) as (psycopg_mod, ca_path):
                owned_durable = NeonDurableAuthority(
                    psycopg_mod, host=host, password=db_pass, ca_path=ca_path
                )
                receipt = _execute_with(owned_durable, ca_path)

        receipt_path = out_root / "p5_supertest_l4_receipt.json"
        receipt_path.write_bytes(auth.canonical_json(receipt) + b"\n")
        return receipt
    finally:
        if owned_durable is not None:
            owned_durable.close()
        for secret_name in auth.SECRETS:
            target_env.pop(secret_name, None)
        for forbidden in FORBIDDEN_ENV_KEYS:
            target_env.pop(forbidden, None)
        host = ""
        db_pass = ""
        deepseek_key = ""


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
