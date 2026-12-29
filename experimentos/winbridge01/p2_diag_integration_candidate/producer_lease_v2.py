"""Single Windows reservation and id-specific cloud takeover for the LAB canary."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import sys
import time

from diagnostic import Stage
from lease_v2_candidate import _dedicated, _owner_only, challenge, verify_proof

PROD_HOST = "win-desktop-17h2jdj"
PROD_WORKER = "lab-win-producer"
REC_HOST = "cloud-gh-runner"
REC_WORKER = "lab-cloud-recovery"
ROLE = "general_lab_p2_once"


def require(ok, reason):
    if not ok:
        raise PermissionError(reason)


@contextmanager
def signed_client(stage=lambda _: None):
    """Keep the existing G4 client locked while the Windows subprocess runs."""
    from experimentos.general35.g4_signed_tls_candidate import tls_probe as tls
    require(sys.platform == "win32" and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode and sys.flags.optimize == 0, "WINDOWS_REQUIRED")
    safe = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "USERPROFILE", "LOCALAPPDATA",
        "TEMP", "TMP", "USERNAME", "COMPUTERNAME"}}
    safe["PATH"] = str(Path(safe["SYSTEMROOT"]) / "System32")
    stage('PARENT_POLICY')
    policy = tls.enforced_policy(safe)
    stage('PARENT_CLIENT_ROOT')
    with tls.reopen_client_root() as scope:
        stage('PARENT_MANIFEST')
        snap = tls.tree_snapshot(scope)
        digests = tls.tree_digests(scope, snap)
        require(tls.manifest_digest(digests) == tls.MANIFEST, "CLIENT_MANIFEST")
        client = scope.directory / "client"
        dlls = list(client.iterdir())
        require(len(dlls) == 28 and all(d.suffix.casefold() == ".dll" for d in dlls)
                and (client / "libpq.dll").is_file(), "CLIENT_FILES")
        stage('PARENT_SIGNATURES')
        tls.signatures(client, safe)
        stage('PARENT_DLL_FENCE')
        with tls.hold_client_dlls(scope, dlls):
            require(tls.tree_snapshot(scope) == snap and tls.tree_digests(scope, snap) == digests,
                    "CLIENT_CHANGED")
            yield
            stage('PARENT_POST_FENCE')
            require(tls.tree_snapshot(scope) == snap and tls.tree_digests(scope, snap) == digests,
                    "CLIENT_CHANGED")
        require(tls.enforced_policy(safe) == policy, "POLICY_CHANGED")


def connected_or_close(conn, host, stage):
    """Emit CONNECTED only after actual authenticated TLS and idle context checks."""
    try:
        require(conn.pgconn.ssl_in_use is True
                and conn.info.host==host and type(conn.info.port) is int and conn.info.port==5432
                and conn.info.dbname=="general_lab" and conn.info.user==ROLE,
                "CONNECTED_CONTEXT_DENIED")
        _dedicated(conn)
        stage(Stage.CONNECTED)
    except BaseException:
        conn.close()
        raise
    return conn


def connect_once(stage=lambda _: None):
    """The sole live Windows connection. Neither owner nor reader is accepted."""
    import ctypes
    from ctypes import wintypes
    from experimentos.general35.g4_signed_tls_candidate import tls_probe as tls
    host = os.environ.pop("GENERAL_LAB_PGHOST")
    secret = os.environ.pop("GENERAL_LAB_P2_ONCE_PASSWORD")
    require(sys.platform == "win32" and sys.flags.isolated and sys.flags.no_site
            and re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", host)
            and hashlib.sha256(host.encode("ascii")).hexdigest() == tls.HOST_PIN
            and secret and "psycopg" not in sys.modules, "DESTINATION_DENIED")
    stage(Stage.DRIVER)
    root = Path(os.environ["LOCALAPPDATA"]) / tls.AREA
    client, site = root / "client", root / "site"
    sys.path.insert(0, str(site))
    os.environ.update(PSYCOPG_IMPL="python", PATH=str(client) + os.pathsep
                      + str(Path(os.environ["SYSTEMROOT"]) / "System32"))
    with os.add_dll_directory(str(client)):
        import certifi
        import psycopg
        from psycopg.pq import _pq_ctypes
        get_path = ctypes.windll.kernel32.GetModuleFileNameW
        get_path.argtypes = (wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
        get_path.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(32768)
        n = get_path(_pq_ctypes.pq._handle, buf, len(buf))
        ca = Path(certifi.where()).resolve(strict=True)
        require(0 < n < len(buf) and Path(buf.value).resolve(strict=True) == client / "libpq.dll"
                and ca == site / "certifi" / "cacert.pem" and psycopg.pq.version() == 180007
                and psycopg.pq.__impl__ == "python" and site in Path(psycopg.__file__).resolve().parents,
                "UNVERIFIED_DRIVER")
        import ssl
        tls_context=ssl.create_default_context(cafile=str(ca))
        require(tls_context.verify_mode==ssl.CERT_REQUIRED and tls_context.check_hostname
                and tls_context.keylog_filename is None,"CA_CONTEXT_DENIED")
        os.environ["SSL_CERT_FILE"] = str(ca)
        stage(Stage.TLS_CONNECT)
        conn=psycopg.connect(host=host, port=5432, dbname="general_lab", user=ROLE,
                               password=secret, sslmode="verify-full", sslrootcert="system",
                               channel_binding="require", gssencmode="disable", prepare_threshold=None,
                               connect_timeout=15, autocommit=True, application_name="GENERAL26-P2-once")
        return connected_or_close(conn,host,stage)


def reserve(job, key, public, stage=lambda _: None):
    stage(Stage.PROOF)
    ctx = dict(host=PROD_HOST, worker=PROD_WORKER, epoch=os.environ["P2_EPOCH"],
               seal=os.environ["P2_SEAL"], queue_instance=os.environ["P2_QUEUE_INSTANCE"],
               generation=int(os.environ["P2_GENERATION"]), fence=1, lease_nonce=token_hex(32))
    require(public.hex() == os.environ["P2_PRODUCER_PUBLIC"], "PRODUCER_KEY_DENIED")
    proof = key.sign(challenge(job, ctx))
    verify_proof(job, ctx, public, proof)
    digest = hashlib.sha256(proof).hexdigest()
    stage(Stage.DESTINATION)
    with connect_once(stage) as conn:
        _dedicated(conn)
        require(conn.info.user == ROLE and conn.info.dbname == "general_lab", "ROLE_DENIED")
        with conn.transaction():
            conn.execute("SET LOCAL synchronous_commit TO on")
            stage(Stage.PERMIT_CALL)
            row = conn.execute(
                "SELECT general_p2_once.reserve(%s,%s,%s::jsonb,%s)",
                (job["id"], job["request_digest"], json.dumps(ctx), proof)).fetchone()
            require(row == (digest,), "RESERVATION_DENIED")
            stage(Stage.COMMIT_PENDING)
        stage(Stage.COMMIT_RETURNED)
        stage(Stage.LOGIN_READBACK)
        _dedicated(conn)
        require(conn.execute("SELECT rolcanlogin FROM pg_catalog.pg_roles WHERE rolname=session_user")
                .fetchone() == (False,), "TEMP_LOGIN_STILL_ENABLED")
    return digest


def verify_first(conn, job, auth, expected_digest, *, lock=False):
    row = conn.execute("SELECT context,proof FROM general_lab_queue.lease_v2 "
                       "WHERE id=%s AND fence=1" + (" FOR SHARE" if lock else ""),
                       (job["id"],)).fetchone()
    require(row is not None, "NO_WINDOWS_LEASE")
    ctx, proof = row
    require((ctx["host"], ctx["worker"], ctx["fence"]) == (PROD_HOST, PROD_WORKER, 1)
            and (ctx["epoch"], ctx["seal"], ctx["queue_instance"], ctx["generation"])
            == (auth.epoch, auth.seal, auth.instance, auth.generation), "WINDOWS_CONTEXT_DENIED")
    require(hashlib.sha256(proof).hexdigest() == expected_digest, "WINDOWS_PROOF_MISMATCH")
    verify_proof(job, ctx, auth.pins[PROD_HOST, PROD_WORKER], bytes(proof))
    if lock:
        auth._pin_for(conn, PROD_HOST, PROD_WORKER, ctx)
        auth._pin_for(conn, REC_HOST, REC_WORKER, ctx)


def take_over(conn, job, auth, expected_digest):
    """No queue-wide claim. Lock, verify and advance only the expired first lease."""
    _dedicated(conn)
    deadline = time.monotonic() + 30
    while True:
        with conn.transaction():
            _owner_only(conn)
            row = conn.execute(
                "SELECT request_digest,operation,state,worker,fence,lease_until<=clock_timestamp() "
                "FROM general_lab_queue.job WHERE id=%s FOR UPDATE", (job["id"],)).fetchone()
            require(row and row[:5] == (job["request_digest"], job["operation"], "leased",
                                        PROD_WORKER, 1), "NO_WINDOWS_RESERVATION")
            verify_first(conn, job, auth, expected_digest, lock=True)
            require(conn.execute(
                "SELECT NOT r.rolcanlogin AND p.consumed_at IS NOT NULL "
                "FROM general_p2_once.permit p JOIN pg_catalog.pg_roles r ON r.rolname=%s "
                "WHERE p.id=%s AND p.request_digest=%s", (ROLE, job["id"], job["request_digest"])
            ).fetchone() == (True,), "ONCE_NOT_CONSUMED")
            if row[5] is True:
                changed = conn.execute(
                    "UPDATE general_lab_queue.job SET worker=%s, fence=2, changed_at=clock_timestamp(), "
                    "lease_until=clock_timestamp()+interval '60 seconds' WHERE id=%s "
                    "AND worker=%s AND fence=1 AND state='leased' AND lease_until<=clock_timestamp() "
                    "RETURNING fence", (REC_WORKER, job["id"], PROD_WORKER)).fetchone()
                require(changed == (2,), "RECOVERY_DENIED")
                break
        require(time.monotonic() < deadline, "WINDOWS_LEASE_STILL_LIVE")
        time.sleep(0.75)
    _dedicated(conn)
