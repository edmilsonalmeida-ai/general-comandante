"""Opt-in, disposable native PostgreSQL. No caller-supplied URL or cloud credentials."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from uuid import uuid4

from test_broker35_authenticated import fixture, ROOT
from core.colony_postgres_broker import sign, SETUP, DISPATCH, canonical
from core.colony_lifecycle_reconcile35 import reconcile_session


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "Set GENERAL35_TEST_PG_BIN for private initdb")
class PostgreSQLTests(unittest.TestCase):
    def test_roundtrip_and_revocation(self):
        import psycopg
        bins = Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="general35-") as path:
            data = Path(path) / "db"
            def pg(tool, *args):
                subprocess.run([bins / tool, *args], check=True, timeout=35, stdout=subprocess.DEVNULL)

            pg("initdb", "-D", data, "-U", "postgres", "--auth-local=trust", "--auth-host=reject",
               "--no-locale", "-E", "UTF8")
            pg("pg_ctl", "-D", data, "-l", Path(path) / "pg.log",
               "-o", f"-k {path} -c listen_addresses='' -c unix_socket_permissions=0700", "-w", "start")
            try:
                def db(user, database="general_lab", **kw):
                    return psycopg.connect(host=path, port=5432, dbname=database, user=user,
                                           connect_timeout=5, **kw)

                with db("postgres", "postgres", autocommit=True) as admin:
                    admin.execute("CREATE DATABASE general_lab")
                with db("postgres", autocommit=True) as admin:
                    admin.execute((ROOT / "tests/fixtures/colony35_p0.sql").read_text())
                    admin.execute((ROOT / "sql/general35_send_message.sql").read_text())
                    admin.execute((ROOT / "sql/general35_rotation_guard.sql").read_text())
                    admin.execute((ROOT / "sql/general35_rotation_audit.sql").read_text())
                    self.check_channel(admin, lambda: db("general35_host", application_name="test35"))
            finally:
                pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")

    def check_channel(self, admin, connect):
        import psycopg
        broker, keys = fixture(connect)
        def enroll(gen, target=None, omit=()):
            target = target or broker
            with admin.transaction():
                admin.execute("INSERT INTO general_colony35.broker_epoch VALUES (%s,%s,%s)",
                              (gen, target.auth.epoch, target.seal))
                for r in keys:
                    if r in omit:
                        continue
                    if gen == 1:
                        admin.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) "
                                      "VALUES (%s,'postgres-role',%s)", (r, "general35_"+r))
                    admin.execute("INSERT INTO general_colony35.broker_member(generation,agent_id,principal) "
                                  "VALUES (%s,%s,%s)", (gen, r, "general35_"+r))

        enroll(1)
        sessions = {r: str(uuid4()) for r in keys}
        def request(actor, op, **args):
            return sign(keys[actor], broker.seal, actor, sessions[actor], op, args)

        def run(actor, op, **args):
            return broker.execute(request(actor, op, **args))

        g, m = "general", "micelio"
        for actor in keys:
            run(actor, "open")
            run(actor, "put_memory", key="lesson", version=1, value=actor)
        req, rep = str(uuid4()), str(uuid4())
        run(g, "send", peer=m, message_id=req, value="question")
        with self.assertRaisesRegex(psycopg.Error, "Invalid acknowledgement"):
            run(g, "ack", message_id=req)
        self.assertEqual(run("vigia", "read_messages")["data"], [])
        reply = dict(message_id=rep, peer=g, value="answer", reply_to=req)
        run(m, "reply", **reply)
        run(m, "close")
        with self.assertRaisesRegex(psycopg.Error, "Inactive session"):
            run(m, "read_memory")
        sessions[m] = str(uuid4())
        run(m, "open")
        self.assertTrue(run(m, "reply", **reply)["receipt"]["repeated"])
        with self.assertRaisesRegex(psycopg.Error, "Message conflict"):
            run(m, "reply", **dict(reply, message_id=str(uuid4())))
        run(m, "ack", message_id=req)
        run(g, "ack", message_id=rep)
        rows = run(g, "read_messages")["data"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(x["acknowledged"] for x in rows))
        old = request(m, "read_memory")
        broker.execute(old)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            broker.execute(old)
        previous = broker
        broker, _ = fixture(connect, keys=keys, generation=2)
        enroll(2)
        archived = admin.execute("SELECT receipt_count,receipt_digest FROM general_colony35.rotation_receipt_seal WHERE generation=1 AND next_generation=2").fetchone()
        self.assertEqual(archived[0], admin.execute("SELECT count(*) FROM general_colony35.broker_receipt WHERE generation=1").fetchone()[0])
        old_rows = admin.execute("SELECT to_jsonb(r)::text FROM general_colony35.broker_receipt r WHERE generation=1 ORDER BY receipt_id").fetchall()
        independent_digest = sha256("".join(sha256(row[0].encode("utf-8")).hexdigest() for row in old_rows).encode("ascii")).hexdigest()
        self.assertEqual(archived[1], independent_digest)
        self.assertFalse(admin.execute("SELECT has_table_privilege(\'general35_host\', \'general_colony35.rotation_receipt_seal\', \'SELECT\')").fetchone()[0])
        with self.assertRaisesRegex(psycopg.Error, "Inactive manifest"):
            previous.execute(old)
        for actor in keys:
            sessions[actor] = str(uuid4())
            run(actor, "open")
            self.assertEqual(run(actor, "read_memory")["data"], [["lesson", 1, {"ref": actor}]])
        run(m, "put_memory", key="lesson", version=2, value="next")
        self.assertEqual(len(run(m, "read_memory")["data"]), 2)
        self.assertEqual(run(m, "read_messages")["data"], [])

        # The relay may submit two signed actions in one transaction. The new
        # opened_at must follow the close, even if the transaction began earlier.
        prior = sessions[g]
        with connect() as db:
            for statement in SETUP:
                db.execute(statement)
            for op in ("close", "open"):
                if op == "open":
                    sessions[g] = str(uuid4())
                param = broker.prepare(request(g, op))
                reply = db.execute(DISPATCH, (canonical(param).decode(),)).fetchone()[0]
                broker.validate_result(param, reply)
        self.assertTrue(admin.execute(
            "SELECT b.opened_at >= a.closed_at FROM general_colony35.session a, "
            "general_colony35.session b WHERE a.session_id=%s AND b.session_id=%s",
            (prior, sessions[g])).fetchone()[0])
        self.assertEqual(run(g, "read_memory")["data"], [["lesson", 1, {"ref": g}]])

        # Model committed transactions whose responses never reach the caller.
        original = sessions[g]
        lost_close = request(g, "close")
        close_digest = broker.prepare(lost_close)["request_sha256"]
        broker.execute(lost_close)
        sessions[g] = str(uuid4())
        lost_open = request(g, "open")
        open_digest = broker.prepare(lost_open)["request_sha256"]
        broker.execute(lost_open)
        receipts = run(g, "read_receipts")["data"]
        for session, action, digest in ((original, "close", close_digest),
                                         (sessions[g], "open", open_digest)):
            with self.subTest(action=action):
                receipt = reconcile_session(receipts, actor=g, generation=2,
                                            session=session, action=action,
                                            request_sha256=digest)
                self.assertIsNotNone(receipt)
                self.assertEqual(receipt["action"], action)
                self.assertEqual(receipt["session_id"], session)

        # Ordinary rotation must wait for an in-flight send to commit and
        # then discover the pending ACK under a fresh read-committed snapshot.
        pending_id = str(uuid4())
        candidate, _ = fixture(connect, keys=keys, generation=3)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with connect() as held:
                for statement in SETUP:
                    held.execute(statement)
                param = broker.prepare(request(g, "send", peer="vigia",
                                               message_id=pending_id, value="undelivered"))
                result = held.execute(DISPATCH, (canonical(param).decode(),)).fetchone()[0]
                broker.validate_result(param, result)
                rotate = pool.submit(enroll, 3, candidate)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    if held.execute("SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted "
                                    "AND mode='RowExclusiveLock' "
                                    "AND relation='general_colony35.broker_epoch'::regclass)").fetchone()[0]:
                        break
                    time.sleep(.02)
                else:
                    self.fail("No concurrent rotation waiter observed")
            with self.assertRaisesRegex(psycopg.Error,
                                        "Ordinary rotation blocked by pending acknowledgements"):
                rotate.result(timeout=5)
        self.assertEqual(admin.execute(
            "SELECT max(generation) FROM general_colony35.broker_epoch").fetchone()[0], 2)
        self.assertTrue(any(row["message_id"] == pending_id
                            for row in run("vigia", "read_messages")["data"]))
        with self.assertRaisesRegex(psycopg.Error,
                                    "Ordinary rotation blocked by pending acknowledgements"):
            enroll(3, candidate)

        # Revoking the pending recipient records quarantine without ACK or replay.
        with admin.transaction(force_rollback=True):
            admin.execute("UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() "
                          "WHERE generation=2 AND agent_id=%s", ("vigia",))
            self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.revocation_quarantine "
                         "WHERE generation=2 AND agent_id=%s AND message_id=%s", ("vigia", pending_id)).fetchone()[0], 1)
            self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.ack WHERE message_id=%s", (pending_id,)).fetchone()[0], 0)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.revocation_quarantine").fetchone()[0], 0)
        with self.assertRaisesRegex(psycopg.Error, "Ordinary rotation blocked by pending acknowledgements"):
            enroll(3, candidate)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.rotation_receipt_seal WHERE generation=2").fetchone()[0], 0)

        # Emergency revocation must still be possible while an unrelated
        # message is awaiting acknowledgement.
        # Confirm a real waiter before releasing the revocation transaction.
        with ThreadPoolExecutor(max_workers=1) as pool:
            with admin.transaction():
                admin.execute("UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() "
                              "WHERE generation=2 AND agent_id=%s", (m,))
                pending = pool.submit(run, m, "read_memory")
                deadline = time.monotonic()+3
                while time.monotonic() < deadline:
                    if admin.execute("SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted "
                                     "AND relation='general_colony35.broker_member'::regclass)").fetchone()[0]:
                        break
                    time.sleep(.02)
                else:
                    self.fail("No concurrent broker lock observed")
            with self.assertRaisesRegex(psycopg.Error, "Inactive identity"):
                pending.result(timeout=5)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.message").fetchone()[0], 3)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.ack").fetchone()[0], 2)

        run("vigia", "ack", message_id=pending_id)
        enroll(3, candidate, omit=(m,))
        self.assertEqual(admin.execute("SELECT receipt_count FROM general_colony35.rotation_receipt_seal WHERE generation=2 AND next_generation=3").fetchone()[0], admin.execute("SELECT count(*) FROM general_colony35.broker_receipt WHERE generation=2").fetchone()[0])
        broker = candidate
        sessions["vigia"] = str(uuid4())
        run("vigia", "open")
        self.assertEqual(run("vigia", "read_messages")["data"], [])
        sessions[m] = str(uuid4())
        with self.assertRaisesRegex(psycopg.Error, "Inactive identity"):
            run(m, "open")
        self.assertEqual(admin.execute(
            "SELECT count(*) FROM general_colony35.message m "
            "LEFT JOIN general_colony35.ack a USING(message_id) "
            "WHERE m.message_id=%s AND a.message_id IS NOT NULL", (pending_id,)).fetchone()[0], 1)
        self.assertEqual(admin.execute(
            "SELECT max(generation) FROM general_colony35.broker_epoch").fetchone()[0], 3)
        with self.assertRaisesRegex(psycopg.Error,
                                    "Ordinary rotation must advance the LAB generation"):
            enroll(2, candidate)


        # Committed quarantine survives the revocation transaction and does not
        # manufacture an ACK, restore a member or authorize rotation.
        sessions[g] = str(uuid4())
        run(g, "open")
        last_pending = str(uuid4())
        run("vigia", "send", peer=g, message_id=last_pending, value="quarantine-fixture")
        admin.execute("UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() "
                      "WHERE generation=3 AND agent_id=%s", (g,))
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.revocation_quarantine "
                         "WHERE generation=3 AND agent_id=%s AND message_id=%s", (g, last_pending)).fetchone()[0], 1)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.ack WHERE message_id=%s", (last_pending,)).fetchone()[0], 0)
        with self.assertRaisesRegex(psycopg.Error, "Inactive identity"):
            run(g, "read_messages")
        successor, _ = fixture(connect, keys=keys, generation=4)
        with self.assertRaisesRegex(psycopg.Error, "Ordinary rotation blocked by pending acknowledgements"):
            enroll(4, successor, omit=(g,m))
        self.assertEqual(admin.execute("SELECT count(*) FROM general_colony35.rotation_receipt_seal WHERE generation=3").fetchone()[0], 0)
