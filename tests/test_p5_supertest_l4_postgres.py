"""P5 SQL on a disposable local PostgreSQL cluster; never connects to Neon."""
import contextlib
import glob
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "experimentos" / "general26" / "p5_supertest_l4_candidate"
if str(CANDIDATE) not in sys.path:
    sys.path.insert(0, str(CANDIDATE))
import p5_authority as auth
import p5_runner as runner


def pg_bin():
    candidates = [os.environ.get("GENERAL35_TEST_PG_BIN"), os.environ.get("PG_BINDIR")]
    candidates += sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True)
    found = shutil.which("pg_ctl")
    if found:
        candidates.append(str(Path(found).parent))
    for c in candidates:
        if c and all((Path(c) / n).is_file() for n in ("initdb", "pg_ctl", "psql", "postgres")):
            return Path(c)
    return None


PG = pg_bin()
E = {
    "permit_id": "g26-p5-once-" + "1" * 64,
    "envelope_sha256": "2" * 64,
    "owner_gate_sha256": "3" * 64,
    "run_id": "52599900001",
    "source_sha": "a" * 40,
    "plan_sha256": "4" * 64,
}


def lit(v):
    if v is None:
        return "NULL"
    if type(v) is int:
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class SQLError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.sqlstate = None
        self.diag = None
        primary = message.split("ERROR:", 1)[-1].strip().splitlines()[0]
        self.diag = type("Diag", (), {"message_primary": primary})()


class Session:
    def __init__(self, cls, user):
        self.proc = subprocess.Popen(
            [str(PG / "psql"), "-X", "-q", "-A", "-t", "-h", str(cls.base),
             "-p", "55439", "-U", user, "-d", "general_lab", "-v", "ON_ERROR_STOP=0"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, env=cls.env,
        )
        self.buffer = ""
        self.counter = 0

    def run(self, sql, timeout=15):
        self.counter += 1
        marker = "__P5_END_%d__" % self.counter
        try:
            self.proc.stdin.write(sql.rstrip() + "\n;\n\\echo " + marker + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            raise SQLError("ERROR: connection closed") from None
        deadline = time.monotonic() + timeout
        lines = []
        fd = self.proc.stdout.fileno()
        while True:
            while "\n" in self.buffer:
                line, self.buffer = self.buffer.split("\n", 1)
                if line == marker:
                    text = "\n".join(lines)
                    if "ERROR:" in text or "FATAL:" in text:
                        raise SQLError(text)
                    return text.strip()
                lines.append(line)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("local PostgreSQL query timed out")
            ready, _, _ = select.select([fd], [], [], remaining)
            if ready:
                chunk = os.read(fd, 65536)
                if not chunk:
                    raise SQLError("\n".join(lines) or "ERROR: connection closed")
                self.buffer += chunk.decode("utf-8", errors="replace")

    def fn(self, name, *args):
        out = self.run("SELECT general_p5_once.%s(%s);" % (name, ",".join(lit(a) for a in args)))
        return json.loads(out)

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=5)
        for f in (self.proc.stdin, self.proc.stdout):
            with contextlib.suppress(Exception):
                f.close()


class PsqlConnection:
    """Minimal adapter so the real NeonDurableAuthority methods execute against local SQL."""
    def __init__(self, session):
        self.session = session

    def cursor(self):
        return PsqlCursor(self.session)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.session.kill()


class PsqlCursor:
    def __init__(self, session):
        self.session = session
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params):
        parts = sql.split("%s")
        assert len(parts) == len(params) + 1
        query = parts[0] + "".join(lit(p) + tail for p, tail in zip(params, parts[1:]))
        self.result = json.loads(self.session.run(query + ";"))

    def fetchone(self):
        return (self.result,)


@unittest.skipUnless(PG is not None and os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
                     "disposable local PostgreSQL binaries unavailable")
class TestP5DisposablePostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="p5pg-", dir="/tmp")
        cls.base = Path(cls.tmp.name)
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
        cls.started = False
        cls.addClassCleanup(cls.cleanup)
        subprocess.run(
            [str(PG / "initdb"), "-D", str(cls.base / "data"), "-U", "postgres",
             "--no-locale", "-E", "UTF8", "--auth=trust"],
            check=True, capture_output=True, text=True, env=cls.env, timeout=30,
        )
        subprocess.run(
            [str(PG / "pg_ctl"), "-D", str(cls.base / "data"), "-l", str(cls.base / "log"),
             "-o", "-h '' -k %s -p 55439 -c fsync=off" % cls.base, "-w", "start"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=cls.env, timeout=30,
        )
        cls.started = True
        p = subprocess.run(
            [str(PG / "psql"), "-X", "-v", "ON_ERROR_STOP=1", "-h", str(cls.base), "-p", "55439",
             "-U", "postgres", "-d", "postgres",
             "-c", "CREATE ROLE general_lab_owner LOGIN CREATEROLE;",
             "-c", "CREATE ROLE p5_outsider LOGIN;",
             "-c", "CREATE DATABASE general_lab OWNER general_lab_owner;"],
            check=True, capture_output=True, text=True, env=cls.env, timeout=15,
        )

    @classmethod
    def cleanup(cls):
        for s in getattr(cls, "_all", []):
            s.kill()
        if cls.started:
            subprocess.run([str(PG / "pg_ctl"), "-D", str(cls.base / "data"), "-m", "immediate", "-w", "stop"],
                           capture_output=True, env=cls.env, timeout=15)
        cls.tmp.cleanup()

    def setUp(self):
        self.sessions = []
        self.addCleanup(self.close_sessions)
        self.admin = self.connect("postgres")
        self.envelope = dict(E)
        self.admin.run(
            "DROP SCHEMA IF EXISTS general_p5_once CASCADE;\n"
            "DROP ROLE IF EXISTS general_lab_p5_once;"
        )
        self.install(self.envelope)

    def close_sessions(self):
        for s in self.sessions:
            s.kill()
        self.sessions = []

    def connect(self, user):
        s = Session(type(self), user)
        self.sessions.append(s)
        return s

    def install(self, envelope):
        owner = self.connect("general_lab_owner")
        owner.run("\\i " + str(CANDIDATE / "p5_once_schema.sql"))
        self.insert_permit(envelope)
        self.admin.run("ALTER ROLE general_lab_p5_once LOGIN;")

    def insert_permit(self, e, expired=False):
        expiry = "2000-01-01T00:00:00Z" if expired else "2026-12-31T04:59:00Z"
        self.admin.run(
            "INSERT INTO general_p5_once.permit (permit_id,envelope_sha256,owner_gate_sha256,run_id,"
            "source_sha,plan_sha256,legacy_hold_micro,prior_exposure_micro,run_cap_micro,"
            "aggregate_cap_micro,expires_at) VALUES (%s,210000,0,50000,2000000,%s);"
            % (",".join(lit(e[k]) for k in ("permit_id", "envelope_sha256", "owner_gate_sha256",
                                            "run_id", "source_sha", "plan_sha256")), lit(expiry))
        )

    def admit(self, s, **over):
        e = dict(self.envelope, **over)
        return s.fn("admit_and_reserve", *(e[k] for k in (
            "permit_id", "envelope_sha256", "owner_gate_sha256", "run_id", "source_sha", "plan_sha256")))

    def fence_args(self, fence):
        return (self.envelope["permit_id"], self.envelope["envelope_sha256"], fence)

    def evidence(self, s, fence, i):
        text = json.dumps({"step": i}, separators=(",", ":"))
        return s.fn("record_call_evidence", *self.fence_args(fence), i, text, sha(text))

    def settle(self, s, fence):
        text = '{"complete":true}'
        return s.fn("settle_run", *self.fence_args(fence), 100, 21, sha(text), text, sha(text))

    def state(self):
        return json.loads(self.admin.run(
            "SELECT json_build_object("
            "'reservations',(SELECT count(*) FROM general_p5_once.reservation),"
            "'reserved',(SELECT reserved_micro FROM general_p5_once.reservation),"
            "'legacy',(SELECT legacy_hold_micro FROM general_p5_once.reservation),"
            "'status',(SELECT status FROM general_p5_once.reservation),"
            "'consumed',(SELECT consumed_at IS NOT NULL FROM general_p5_once.permit),"
            "'login',(SELECT rolcanlogin FROM pg_roles WHERE rolname='general_lab_p5_once'),"
            "'evidence',(SELECT count(*) FROM general_p5_once.call_evidence));"
        ))

    def denied(self, fn, expected=None):
        with self.assertRaises(SQLError) as ctx:
            fn()
        if expected:
            self.assertIn(expected, str(ctx.exception))

    def retained(self, status, evidence=None):
        st = self.state()
        self.assertEqual(st["reservations"], 1)
        self.assertEqual(st["reserved"], 50000)
        self.assertEqual(st["legacy"], 210000)
        self.assertEqual(st["status"], status)
        self.assertTrue(st["consumed"])
        if evidence is not None:
            self.assertEqual(st["evidence"], evidence)

    def test_admission_consumes_once_and_settles(self):
        s = self.connect("general_lab_p5_once")
        self.denied(lambda: self.admit(s, envelope_sha256="9" * 64), "P5_ONCE_PERMIT_DENIED")
        self.assertFalse(self.state()["consumed"])
        a = self.admit(s)
        fence = a["session_fence"]
        self.retained("RESERVED", 0)
        self.assertFalse(self.state()["login"])
        self.denied(lambda: self.admit(s), "P5_ONCE_ALREADY_RESERVED")
        self.denied(lambda: self.connect("general_lab_p5_once").run("SELECT 1;"), "not permitted to log in")

        before = self.admin.run("SELECT row_to_json(r) FROM general_p5_once.reservation r;")
        f = s.fn("confirm_fence", *self.fence_args(fence))
        self.assertEqual(f["status"], "RESERVED")
        self.assertEqual(f["evidence_count"], 0)
        self.assertTrue(f["login_revoked"])
        self.assertEqual(before, self.admin.run("SELECT row_to_json(r) FROM general_p5_once.reservation r;"))
        self.denied(lambda: s.fn("confirm_fence", *self.fence_args("0" * 64)), "DURABLE_FENCE_INVALID")
        self.denied(lambda: s.fn("record_call_evidence", *self.fence_args("0" * 64), 0, "{}", sha("{}")),
                    "P5_ONCE_EVIDENCE_DENIED")
        self.denied(lambda: self.evidence(s, fence, 1), "P5_ONCE_EVIDENCE_ORDER_DENIED")
        self.denied(lambda: self.settle(s, fence), "P5_ONCE_EVIDENCE_INCOMPLETE")
        owner = self.connect("general_lab_owner")
        self.denied(lambda: owner.fn("owner_close_after_audit", "audit:synthetic", 100), "P5_ONCE_CLOSE_DENIED")

        for i in range(21):
            self.evidence(s, fence, i)
        self.assertEqual(s.fn("confirm_fence", *self.fence_args(fence))["evidence_count"], 21)
        self.assertEqual(self.settle(s, fence)["status"], "SETTLED_PENDING_AUDIT")
        self.retained("SETTLED_PENDING_AUDIT", 21)
        self.denied(lambda: s.fn("confirm_fence", *self.fence_args(fence)), "DURABLE_FENCE_INVALID")
        self.denied(lambda: self.settle(s, fence), "P5_ONCE_SETTLE_DENIED")
        self.denied(lambda: s.fn("mark_uncertain", self.envelope["permit_id"],
                                 self.envelope["envelope_sha256"], 21), "P5_ONCE_UNCERTAIN_DENIED")
        owner.fn("owner_close_after_audit", "audit:synthetic", 100)
        self.retained("CLOSED_AFTER_AUDIT", 21)
        self.denied(lambda: owner.fn("owner_close_after_audit", "audit:synthetic", 100), "P5_ONCE_CLOSE_DENIED")
        self.denied(lambda: self.admit(s), "P5_ONCE_ALREADY_RESERVED")

    def test_concurrent_admission_has_one_winner(self):
        # Only this disposable fixture permits two pre-authenticated sessions,
        # exercising the database lock beneath the normal connection limit of 1.
        self.admin.run("ALTER ROLE general_lab_p5_once CONNECTION LIMIT 3;")
        first = self.connect("general_lab_p5_once")
        second = self.connect("general_lab_p5_once")
        pid1 = int(first.run("SELECT pg_backend_pid();"))
        pid2 = int(second.run("SELECT pg_backend_pid();"))
        self.assertNotEqual(pid1, pid2)

        first.run("BEGIN;")
        winner = self.admit(first)
        result = {}

        def compete():
            try:
                result["value"] = self.admit(second)
            except SQLError as exc:
                result["error"] = str(exc)

        thread = threading.Thread(target=compete)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            waiting = False
            while time.monotonic() < deadline:
                if self.admin.run(
                    "SELECT count(*) FROM pg_stat_activity WHERE pid=%d AND wait_event_type='Lock';" % pid2
                ) == "1":
                    waiting = True
                    break
                time.sleep(0.02)
            self.assertTrue(waiting, "second admission did not wait on the first")
        finally:
            first.run("COMMIT;")
            thread.join(timeout=15)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("value", result)
        self.assertIn("P5_ONCE", result.get("error", ""))
        self.retained("RESERVED", 0)
        fence = winner["session_fence"]
        self.denied(lambda: second.fn("confirm_fence", *self.fence_args(fence)), "DURABLE_FENCE_INVALID")
        self.denied(lambda: self.evidence(second, fence, 0), "P5_ONCE_EVIDENCE_DENIED")
        self.assertEqual(first.fn("confirm_fence", *self.fence_args(fence))["status"], "RESERVED")

    def test_crash_and_restart_retain_reservation(self):
        s = self.connect("general_lab_p5_once")
        fence = self.admit(s)["session_fence"]
        self.evidence(s, fence, 0)
        pid = int(s.run("SELECT pg_backend_pid();"))
        s.run("BEGIN;")
        self.evidence(s, fence, 1)
        s.kill()
        self.admin.run("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE pid=%d;" % pid)
        self.retained("RESERVED", 1)

        self.close_sessions()
        subprocess.run([str(PG / "pg_ctl"), "-D", str(self.base / "data"), "-m", "immediate", "-w", "stop"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, timeout=15)
        subprocess.run([str(PG / "pg_ctl"), "-D", str(self.base / "data"), "-l", str(self.base / "log"),
                        "-o", "-h '' -k %s -p 55439 -c fsync=off" % self.base, "-w", "start"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, timeout=15)
        self.admin = self.connect("postgres")
        self.retained("RESERVED", 1)
        self.denied(lambda: self.connect("general_lab_p5_once").run("SELECT 1;"), "not permitted to log in")

        # A test-only reconnection cannot take over the crashed session's fence.
        self.admin.run("ALTER ROLE general_lab_p5_once LOGIN;")
        again = self.connect("general_lab_p5_once")
        self.denied(lambda: self.admit(again), "P5_ONCE_ALREADY_RESERVED")
        self.denied(lambda: again.fn("confirm_fence", *self.fence_args(fence)), "DURABLE_FENCE_INVALID")
        again.fn("mark_uncertain", self.envelope["permit_id"], self.envelope["envelope_sha256"], 2)
        self.retained("UNCERTAIN_FROZEN", 1)
        self.denied(lambda: again.fn("confirm_fence", *self.fence_args(fence)), "DURABLE_FENCE_INVALID")
        self.denied(lambda: self.settle(again, fence), "P5_ONCE_EVIDENCE_INCOMPLETE")
        owner = self.connect("general_lab_owner")
        owner.fn("owner_close_after_audit", "audit:crash-synthetic", 0)
        self.retained("CLOSED_AFTER_AUDIT", 1)
        self.denied(lambda: self.admit(again), "P5_ONCE_ALREADY_RESERVED")

    def test_least_privilege_and_expired_permit(self):
        s = self.connect("general_lab_p5_once")
        outsider = self.connect("p5_outsider")
        for table in ("permit", "reservation", "call_evidence"):
            self.denied(lambda table=table: s.run("SELECT * FROM general_p5_once.%s;" % table), "permission denied")
            self.denied(lambda table=table: s.run("DELETE FROM general_p5_once.%s;" % table), "permission denied")
        self.denied(lambda: s.run("UPDATE general_p5_once.reservation SET reserved_micro=0;"), "permission denied")
        self.denied(lambda: s.fn("owner_close_after_audit", "audit:synthetic", 0), "permission denied")
        self.denied(lambda: outsider.fn("confirm_fence", *self.fence_args("0" * 64)), "permission denied")
        self.denied(lambda: self.admit(outsider), "permission denied")
        self.denied(lambda: s.run("CREATE TABLE general_p5_once.forbidden(i int);"), "permission denied")
        self.denied(lambda: s.run("ALTER ROLE general_lab_p5_once SUPERUSER;"), "permission denied")

        self.admin.run("UPDATE general_p5_once.permit SET expires_at='2000-01-01T00:00:00Z';")
        self.denied(lambda: self.admit(s), "P5_ONCE_PERMIT_DENIED")
        self.assertEqual(self.state()["reservations"], 0)
        self.assertFalse(self.state()["consumed"])

        # Reinstalling the schema must fail rather than replace existing objects.
        with self.assertRaises(SQLError):
            self.connect("general_lab_owner").run("\\i " + str(CANDIDATE / "p5_once_schema.sql"))

    def _runner_authority(self):
        d = object.__new__(runner.NeonDurableAuthority)
        d._session_fence = None
        d._conn = PsqlConnection(self.connect("general_lab_p5_once"))
        return d

    def _reset_for_runner(self):
        from tests import test_p5_supertest_l4 as t
        current_admin = self.admin
        for s in list(self.sessions):
            if s is not current_admin:
                s.kill()
        self.sessions = [current_admin]
        self.admin.run("DROP SCHEMA general_p5_once CASCADE; DROP ROLE general_lab_p5_once;")
        self.envelope = t.make_envelope()
        self.install(self.envelope)
        return t

    def test_runner_uses_real_sql_for_complete_run(self):
        t = self._reset_for_runner()
        d = self._runner_authority()
        calls = []

        def post(provider, body):
            raw = t.make_any_response(provider, body, seq=len(calls) + 1)[0]
            calls.append(provider)
            return raw

        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(auth, "PAID_ROUTE_ENABLED", True):
            receipt = runner.run(t.make_env(), now_fn=lambda: t.VALID_NOW, post_fn=post,
                                 durable_authority=d, report_fn=lambda m, o: None, receipt_dir=tmp)
        self.assertEqual(len(calls), 21)
        self.assertTrue(receipt)
        self.retained("SETTLED_PENDING_AUDIT", 21)

    def test_runner_freezes_before_paid_post_when_sql_fence_is_lost(self):
        t = self._reset_for_runner()
        d = self._runner_authority()
        calls = []
        original = d.confirm_fence

        def lose(envelope):
            d._session_fence = "0" * 64
            return original(envelope)

        d.confirm_fence = lose

        def post(provider, body):
            calls.append(provider)
            return t.make_any_response(provider, body, seq=len(calls))[0]

        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(auth, "PAID_ROUTE_ENABLED", True):
            with self.assertRaises(auth.Stop) as ctx:
                runner.run(t.make_env(), now_fn=lambda: t.VALID_NOW, post_fn=post,
                           durable_authority=d, report_fn=lambda m, o: None, receipt_dir=tmp)
        self.assertEqual(ctx.exception.args[0], "DURABLE_FENCE_INVALID")
        self.assertNotIn("deepseek", calls)
        self.retained("UNCERTAIN_FROZEN")


if __name__ == "__main__":
    unittest.main()
