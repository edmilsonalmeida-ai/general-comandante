"""V2 recovery in a real disposable PostgreSQL process, never the deployed host."""
import os
from pathlib import Path
import subprocess
import tempfile
from secrets import token_hex
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from broker_status import project
from contract import request
from lease_v2_candidate import LeaseAuthority, verify_proof
from fixture_pins_v2 import fixture_pin
from receipt_context_v2 import sign_receipt, verify, digest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "disposable PostgreSQL required")
class RestartV2(unittest.TestCase):
    def test_restart_committed_and_uncertain_v2(self):
        import psycopg
        bins = Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="winbridge-v2-restart-") as tmp:
            base = Path(tmp)
            data = base / "db"

            def pg(tool, *args):
                subprocess.run([str(bins / tool), *map(str,args)], check=True,
                               timeout=35, stdout=subprocess.DEVNULL)

            def start():
                pg("pg_ctl","-D",data,"-l",base/"pg.log","-o",
                   f"-k {base} -c listen_addresses='' -c unix_socket_permissions=0700",
                   "-w","start")

            def db(database="general_lab"):
                return psycopg.connect(host=str(base),port=5432,user="postgres",
                                       dbname=database,autocommit=True,connect_timeout=5)

            pg("initdb","-D",data,"-U","postgres","--auth-local=trust",
               "--auth-host=reject","--no-locale","-E","UTF8")
            start()
            try:
                with db("postgres") as conn:
                    conn.execute("CREATE DATABASE general_lab")
                jobs = [request("g26-v2-restart-a","d3_canary"),
                        request("g26-v2-restart-b","independent_canary")]
                uncertain = request("g26-v2-uncertain","independent_canary")
                host, worker = "host-restart-fixture", "lab-restart-fixture"
                key = Ed25519PrivateKey.generate()
                public = key.public_key().public_bytes_raw()
                scope = dict(epoch="restart-epoch", seal=token_hex(32),
                             instance=token_hex(32), generation=1)
                authority = LeaseAuthority(**scope, host_pins={(host, worker): public})
                expected = {}
                with db() as conn:
                    conn.execute((ROOT/"sql/general_lab_queue.sql").read_text())
                    conn.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
                    fixture_pin(conn, host, worker, public, **scope)
                    before = conn.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                    for job in jobs+[uncertain]:
                        conn.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                                     (job["id"],job["request_digest"],job["operation"]))
                        ident,d,op,fence,_ = conn.execute(
                            "SELECT * FROM general_lab_queue.claim(%s,60)",(worker,)).fetchone()
                        self.assertEqual((ident,d,op,fence),
                                         (job["id"],job["request_digest"],job["operation"],1))
                        ctx = authority.reserve_and_mark(conn, job, host=host, worker=worker,
                                                         fence=fence, prove=key.sign)
                        env = sign_receipt(key,job,ctx)
                        if job != uncertain:
                            self.assertEqual(authority.complete(conn,job,env),"V2_FIXTURE_COMMITTED")
                        expected[ident] = (ctx,digest(env))
                        if job == uncertain:
                            # Deterministic fixture clock simulation: expire only the
                            # disposable row, without touching the real queue or clock.
                            conn.execute("UPDATE general_lab_queue.job SET lease_until=clock_timestamp()-interval '1 second' WHERE id=%s",(ident,))
                            stale_envelope = env
                del key, env, authority
                pg("pg_ctl","-D",data,"-m","fast","-w","stop")
                start()
                with db() as conn:
                    after = conn.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
                    self.assertGreater(after,before)
                    stored = conn.execute("SELECT public_key FROM general_lab_queue.executor_pin_v2 "
                                          "WHERE host=%s AND worker=%s AND active", (host, worker)).fetchone()
                    self.assertEqual(stored, (public,))
                    authority = LeaseAuthority(**scope, host_pins={(host, worker): public})
                    for job in jobs:
                        row = conn.execute("SELECT id,request_digest,operation,state,fence,receipt_digest,worker "
                                           "FROM general_lab_queue.job WHERE id=%s",(job["id"],)).fetchone()
                        snap = project(job,row)
                        ctx,env,proof = conn.execute("SELECT l.context,r.envelope,l.proof FROM general_lab_queue.lease_v2 l "
                                               "JOIN general_lab_queue.receipt_v2 r ON r.id=l.id AND r.context=l.context "
                                               "WHERE l.id=%s AND l.fence=1",(job["id"],)).fetchone()
                        verify_proof(job, ctx, public, proof)
                        self.assertEqual((ctx,digest(env)),expected[job["id"]])
                        self.assertEqual(snap["fence"],1)
                        self.assertEqual(verify(job,ctx,public,env,
                            {k:snap[k] for k in ("id","request_digest","state","receipt_digest")} | {"context":ctx}),
                            "V2_CONTEXT_SIGNATURE_MATCH_ONLY")
                        with self.assertRaises(PermissionError):
                            authority.complete(conn,job,env)
                        self.assertEqual(conn.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                            (job["id"],job["request_digest"],job["operation"])).fetchone(),("complete",))
                    self.assertEqual(conn.execute("SELECT general_lab_queue.sweep()").fetchone(),(1,))
                    self.assertEqual(conn.execute("SELECT state FROM general_lab_queue.job WHERE id=%s",
                                                  (uncertain["id"],)).fetchone(),("uncertain",))
                    with self.assertRaises(PermissionError):
                        authority.complete(conn,uncertain,stale_envelope)
                    self.assertIsNone(conn.execute("SELECT * FROM general_lab_queue.claim(%s,60)",(worker,)).fetchone())
                    self.assertEqual(conn.execute("SELECT count(*) FROM general_lab_queue.lease_v2").fetchone(),(3,))
                    self.assertEqual(conn.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(),(2,))
                print("WINBRIDGE_RESTART_V2_PASS committed=2 uncertain=1 postgres_restart=true no_redispatch=true host_authenticated=false")
            finally:
                pg("pg_ctl","-D",data,"-m","fast","-w","stop")
