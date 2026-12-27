"""One isolated PostgreSQL cluster on a temporary socket. No LAB endpoints."""
import json
import os
import subprocess
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from core import p2_retention_pg35 as pg
from scripts.general35_session_lab import exclusive

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "needs disposable PostgreSQL")
class TestNativeReader(unittest.TestCase):
    def test_distinct_roles_nonce_exact_jsonb_and_lease(self):
        import psycopg
        import test_d2_reconcile35 as fixture
        t = fixture.TestReconcile()
        t.setUp()
        self.addCleanup(t.doCleanups)
        bins = Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="d2-read-") as path:
            data = Path(path) / "pg"

            def ctl(tool, *args):
                subprocess.run([bins / tool, *args], check=True, timeout=45, stdout=subprocess.DEVNULL)

            def connect(user, database="general_lab"):
                return psycopg.connect(host=path, port=5432, user=user, dbname=database,
                                       autocommit=True, connect_timeout=5, prepare_threshold=None)

            ctl("initdb", "-D", data, "-U", "postgres", "--auth-local=trust", "--auth-host=reject",
                "--no-locale", "-E", "UTF8")
            ctl("pg_ctl", "-D", data, "-l", Path(path) / "pg.log", "-o",
                f"-k {path} -c listen_addresses='' -c unix_socket_permissions=0700", "-w", "start")
            try:
                with connect("postgres", "postgres") as db:
                    db.execute("CREATE DATABASE general_lab")
                with connect("postgres") as admin:
                    for f in ("tests/fixtures/colony35_p0.sql", "sql/general35_send_message.sql"):
                        admin.execute((ROOT / f).read_text())
                    admin.execute("SET TIME ZONE 'UTC'")
                    self.populate(admin, t)
                    pins = tuple(admin.execute(pg.SETS).fetchall())
                    with connect("general35_host") as db, patch.object(pg, "RAW_SETS", pins):
                        self.check_reader(admin, db, t)
            finally:
                ctl("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")

    def populate(self, admin, t):
        admin.execute("SET search_path TO general_colony35, pg_catalog")
        ring = t.c.ring
        admin.execute("INSERT INTO broker_epoch VALUES (1,%s,%s),(2,%s,%s)",
                      (pg.EPOCH1, "c"*64, pg.EPOCH2, ring.seal))
        prefix = t.q1["space"] + "/"
        for role in pg.ROLES:
            actor = ring.member(role)
            principal = "general35_" + role
            admin.execute("INSERT INTO identity VALUES (%s,'postgres-role',%s)", (actor, principal))
            for gen in ((1, 2) if role in ("general", "micelio") else (2,)):
                admin.execute("INSERT INTO broker_member VALUES (%s,%s,%s)", (gen, actor, principal))
                sid = uuid4()
                admin.execute("INSERT INTO session VALUES (%s,%s,now(),now(),%s)", (sid, actor, gen))
                if gen == 2:
                    rows = [[m["key"], m["version"], {"ref": m["ref"]}]
                            for m in t.before["memories"] if m["agent_id"] == actor]
                elif role == "general":
                    rows = t.read_result["data"][1:] + [
                        ["old." + str(i), 1, {"ref": "sha256:" + "b"*64}] for i in range(4)]
                else:
                    rows = []
                for key, ver, payload in rows:
                    admin.execute("INSERT INTO memory VALUES (%s,%s,%s,%s::jsonb,%s)",
                                  (actor, prefix + key, ver, json.dumps(payload), sid))
        actor = ring.member("general")
        admin.execute("INSERT INTO session VALUES (%s,%s,now(),NULL,2)", (t.c.sessions["general"], actor))
        raw, = admin.execute(pg.RAW, (actor, prefix)).fetchone()
        t.read_result["receipt"]["result_sha256"] = sha256(raw.encode()).hexdigest()
        for q, result in ((t.q0, t.open_result), (t.q1, t.read_result)):
            admin.execute("INSERT INTO broker_receipt SELECT * FROM "
                          "jsonb_populate_record(NULL::broker_receipt,%s::jsonb)",
                          (json.dumps(dict(result["receipt"], nonce=q["nonce"])),))

    def check_reader(self, admin, db, t):
        db.execute("SET default_transaction_read_only = on")
        pid, ok = db.execute(pg.HOST).fetchone()
        self.assertTrue(ok)
        with self.assertRaises(PermissionError):
            pg.check_lease(db, pid)
        exclusive(db)

        def snapshot():
            with db.transaction():
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                db.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
                db.execute("SET LOCAL TIME ZONE 'UTC'")
                pg.check_lease(db, pid)
                result = pg._snapshot(db, t.c, t.orig)
                pg.check_lease(db, pid)
                return result

        current, read, nonce, allowed = snapshot()
        self.assertEqual((nonce, allowed), (t.q1["nonce"], t.pins))
        self.assertEqual(len(read["data"]), 10)
        self.assertEqual(len(current["memories"]), 36)
        self.assertEqual(pg.proof.verify_read(t.c, "general", t.q1, read, allowed)[1], 2)
        admin.execute("UPDATE broker_receipt SET nonce=%s WHERE action='read_memory'", ("a"*48,))
        with self.assertRaises(PermissionError):
            snapshot()
        # Check the nonce guard independently of the raw receipt set guard.
        with patch.object(pg, "RAW_SETS", tuple(admin.execute(pg.SETS).fetchall())):
            with self.assertRaises(PermissionError):
                snapshot()
        db.execute("SELECT pg_advisory_unlock(350026,350035)")
        with self.assertRaises(PermissionError):
            pg.check_lease(db, pid)
