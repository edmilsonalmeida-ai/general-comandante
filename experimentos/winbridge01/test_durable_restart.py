"""Native database restart: disposable fixture only, no external host or credentials."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from authenticated_mcp import ReceiptVerifier, receipt_digest, sign_receipt
from broker_status import project
from contract import request

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "disposable PostgreSQL required")
class DurableRestart(unittest.TestCase):
    def test_two_receipts_after_postgres_restart(self):
        import psycopg
        bins = Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="winbridge-restart-") as tmp:
            base = Path(tmp)
            data = base / "db"
            def pg(tool, *args):
                subprocess.run([str(bins / tool), *map(str,args)], check=True,
                               timeout=35, stdout=subprocess.DEVNULL)
            def start():
                pg("pg_ctl", "-D", data, "-l", base / "pg.log", "-o",
                   f"-k {base} -c listen_addresses='' -c unix_socket_permissions=0700",
                   "-w", "start")
            def db(database="general_lab"):
                return psycopg.connect(host=str(base), port=5432, user="postgres",
                                       dbname=database, autocommit=True, connect_timeout=5)
            pg("initdb", "-D", data, "-U", "postgres", "--auth-local=trust",
               "--auth-host=reject", "--no-locale", "-E", "UTF8")
            start()
            try:
                with db("postgres") as conn:
                    conn.execute("CREATE DATABASE general_lab")
                jobs = [request("g26-restart-d3", "d3_canary"),
                        request("g26-restart-other", "independent_canary")]
                worker = "lab-restart-fixture"
                key = Ed25519PrivateKey.generate()
                public = key.public_key().public_bytes_raw()
                with db() as conn:
                    conn.execute((ROOT / "sql/general_lab_queue.sql").read_text())
                    # Envelope storage is test-only, not a new deployed schema.
                    conn.execute("CREATE TABLE fixture_receipt(id text PRIMARY KEY, envelope jsonb NOT NULL)")
                    before = conn.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                    for job in jobs:
                        conn.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                                     (job["id"],job["request_digest"],job["operation"]))
                        ident,digest,op,fence,_ = conn.execute(
                            "SELECT * FROM general_lab_queue.claim(%s,60)",(worker,)).fetchone()
                        self.assertEqual((ident,digest,op,fence),
                            (job["id"],job["request_digest"],job["operation"],1))
                        self.assertTrue(conn.execute("SELECT general_lab_queue.mark_dispatched(%s,%s,%s)",
                                                    (ident,worker,fence)).fetchone()[0])
                        envelope = sign_receipt(key,job,worker,1,fence)
                        with conn.transaction():
                            conn.execute("INSERT INTO fixture_receipt VALUES (%s,%s::jsonb)",
                                         (ident,json.dumps(envelope)))
                            self.assertTrue(conn.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                                (ident,worker,fence,receipt_digest(envelope))).fetchone()[0])
                del key, envelope
                pg("pg_ctl","-D",data,"-m","fast","-w","stop")
                start()
                with db() as conn:
                    after = conn.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                    self.assertGreater(after,before)
                    verifier = ReceiptVerifier(worker=worker,public_key=public,generation=1)
                    for job in jobs:
                        row = conn.execute(
                            "SELECT id,request_digest,operation,state,fence,receipt_digest,worker "
                            "FROM general_lab_queue.job WHERE id=%s",(job["id"],)).fetchone()
                        envelope = conn.execute("SELECT envelope FROM fixture_receipt WHERE id=%s",
                                                (job["id"],)).fetchone()[0]
                        snap = project(job,row)
                        self.assertEqual(snap["fence"],1)
                        self.assertEqual(verifier.verify(job,envelope,snap),
                                         "PINNED_SIGNATURE_AND_QUEUE_DIGEST_MATCH")
                        state = conn.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                             (job["id"],job["request_digest"],job["operation"])).fetchone()[0]
                        self.assertEqual(state,"complete")
                    self.assertIsNone(conn.execute(
                        "SELECT * FROM general_lab_queue.claim(%s,60)",(worker,)).fetchone())
                    self.assertEqual(conn.execute("SELECT count(*) FROM fixture_receipt").fetchone()[0],2)
                print("WINBRIDGE_DB_RESTART_PASS cases=2 restart=postgres no_redispatch=true host_windows=false key_custody=false")
            finally:
                pg("pg_ctl","-D",data,"-m","fast","-w","stop")
