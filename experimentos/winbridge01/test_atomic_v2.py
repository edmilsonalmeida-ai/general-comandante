"""Focused V2 regressions. Only the inherited disposable Unix-socket harness."""
import os
from pathlib import Path
from secrets import token_hex
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import authenticated_mcp
from broker_status import StatusGateway
from contract import request
from fixture_pins_v2 import fixture_pin
from lease_v2_candidate import LeaseAuthority, challenge, verify_proof
from receipt_context_v2 import sign_receipt
import test_broker35_native as native

HOST, WORKER = "fixture-host", "lab-atomic"
JOB = request("g26-atomic-v2", "independent_canary")


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.pin = self.key.public_key().public_bytes_raw()
        self.ctx = dict(host=HOST, worker=WORKER, epoch="fixture", seal=token_hex(32),
                        queue_instance=token_hex(32), generation=1, fence=1, lease_nonce=token_hex(32))

    def test_proof_binds_job_context_and_domain(self):
        proof = self.key.sign(challenge(JOB, self.ctx))
        verify_proof(JOB, self.ctx, self.pin, proof)
        other = request("g26-other-v2", "independent_canary")
        with self.assertRaises(PermissionError):
            verify_proof(other, self.ctx, self.pin, proof)
        for k, v in (("fence", 2), ("host", "other-host"), ("worker", "lab-alternate"),
                     ("epoch", "second"), ("seal", token_hex(32)), ("generation", 2),
                     ("queue_instance", token_hex(32)), ("lease_nonce", token_hex(32))):
            with self.subTest(k=k), self.assertRaises(PermissionError):
                verify_proof(JOB, {**self.ctx, k: v}, self.pin, proof)
        signed = sign_receipt(self.key, JOB, self.ctx)
        with self.assertRaises(PermissionError):
            verify_proof(JOB, self.ctx, self.pin, bytes.fromhex(signed["signature"]))

    def test_wrong_key_and_empty_proof_denied(self):
        other = Ed25519PrivateKey.generate()
        for bad in (None, b"", other.sign(challenge(JOB, self.ctx))):
            with self.assertRaises(PermissionError):
                verify_proof(JOB, self.ctx, self.pin, bad)

    def test_no_legacy_api_in_runtime(self):
        for name in ("ReceiptVerifier", "sign_receipt", "receipt_frame", "receipt_digest"):
            self.assertFalse(hasattr(authenticated_mcp, name))
        self.assertFalse(hasattr(StatusGateway, "read"))
        self.assertFalse(hasattr(LeaseAuthority, "reserve"))


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "private PostgreSQL required")
class AtomicOwner(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg
        admin.execute((native.ROOT / "sql/general_lab_queue.sql").read_text())
        admin.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
        key = Ed25519PrivateKey.generate()
        pin = key.public_key().public_bytes_raw()
        scope = dict(epoch="atomic", seal=token_hex(32), instance=token_hex(32), generation=1)
        auth = LeaseAuthority(**scope, host_pins={(HOST, WORKER): pin})
        admin.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                      (JOB["id"], JOB["request_digest"], JOB["operation"]))
        claim = admin.execute("SELECT * FROM general_lab_queue.claim(%s,120)", (WORKER,)).fetchone()
        self.assertEqual(claim[:4], (JOB["id"], JOB["request_digest"], JOB["operation"], 1))

        def reserve(conn=admin, signer=key.sign, authority=auth):
            return authority.reserve_and_mark(conn, JOB, host=HOST, worker=WORKER,
                                              fence=1, prove=signer)

        def inspect(expected_state, leases, receipts):
            with psycopg.connect(host=admin.info.host, port=admin.info.port, dbname="general_lab",
                                 user="postgres", connect_timeout=5, autocommit=True) as independent:
                self.assertEqual(independent.execute("""
                    SELECT state, (SELECT count(*) FROM general_lab_queue.lease_v2),
                           (SELECT count(*) FROM general_lab_queue.receipt_v2)
                    FROM general_lab_queue.job WHERE id=%s
                """, (JOB["id"],)).fetchone(), (expected_state, leases, receipts))

        with self.assertRaisesRegex(PermissionError, "PIN_OR_EPOCH_DENIED"):
            reserve()
        fixture_pin(admin, HOST, WORKER, pin, **scope)
        with admin.transaction(force_rollback=True):
            with self.assertRaisesRegex(PermissionError, "DEDICATED_IDLE_REQUIRED"):
                reserve()
        with connect() as nonowner:
            with self.assertRaisesRegex(PermissionError, "DEDICATED_IDLE_REQUIRED"):
                reserve(nonowner)
            nonowner.autocommit = True
            with self.assertRaisesRegex(PermissionError, "OWNER_OR_GRANTS_DENIED"):
                reserve(nonowner)
        wrong = Ed25519PrivateKey.generate()
        with self.assertRaisesRegex(PermissionError, "PROOF_DENIED"):
            reserve(signer=wrong.sign)
        injected = LeaseAuthority(**scope, host_pins={(HOST, WORKER): wrong.public_key().public_bytes_raw()})
        with self.assertRaisesRegex(PermissionError, "PIN_OR_EPOCH_DENIED"):
            reserve(signer=wrong.sign, authority=injected)
        stale = LeaseAuthority(**(scope | {"generation": 2}), host_pins={(HOST, WORKER): pin})
        with self.assertRaisesRegex(PermissionError, "PIN_OR_EPOCH_DENIED"):
            reserve(authority=stale)
        inspect("leased", 0, 0)

        # Temporary database roles only. Demonstrate a real inherited EXECUTE grant
        # is detected and blocks progress before either queue mutation.
        admin.execute("CREATE ROLE wb_test_group NOLOGIN")
        admin.execute("CREATE ROLE wb_test_actor NOLOGIN INHERIT")
        admin.execute("GRANT wb_test_group TO wb_test_actor")
        admin.execute("GRANT USAGE ON SCHEMA general_lab_queue TO wb_test_actor")
        for proc in ("mark_dispatched(text,text,bigint)", "complete(text,text,bigint,text)"):
            fn = "general_lab_queue." + proc
            def can_execute():
                return admin.execute("SELECT has_function_privilege('wb_test_actor',%s,'EXECUTE')",
                                     (fn,)).fetchone()[0]
            self.assertFalse(can_execute())
            admin.execute("GRANT EXECUTE ON FUNCTION " + fn + " TO wb_test_group")
            self.assertTrue(can_execute())
            with self.assertRaisesRegex(PermissionError, "OWNER_OR_GRANTS_DENIED"):
                reserve()
            admin.execute("REVOKE EXECUTE ON FUNCTION " + fn + " FROM wb_test_group")
            self.assertFalse(can_execute())
        admin.execute("GRANT UPDATE(state) ON general_lab_queue.job TO wb_test_group")
        with self.assertRaisesRegex(PermissionError, "OWNER_OR_GRANTS_DENIED"):
            reserve()
        admin.execute("REVOKE UPDATE(state) ON general_lab_queue.job FROM wb_test_group")
        inspect("leased", 0, 0)

        # Suppress the final UPDATE after the INSERT. Neither may survive.
        admin.execute("""
            CREATE FUNCTION public.wb_fixture_abort() RETURNS trigger LANGUAGE plpgsql
            AS $$ BEGIN RETURN NULL; END $$;
            CREATE TRIGGER wb_refuse BEFORE UPDATE ON general_lab_queue.job
            FOR EACH ROW EXECUTE FUNCTION public.wb_fixture_abort()
        """)
        with self.assertRaisesRegex(PermissionError, "MARK_DENIED"):
            reserve()
        inspect("leased", 0, 0)
        admin.execute("DROP TRIGGER wb_refuse ON general_lab_queue.job")
        ctx = reserve()
        inspect("dispatched", 1, 0)
        env = sign_receipt(key, JOB, ctx)
        with admin.transaction(force_rollback=True):
            with self.assertRaisesRegex(PermissionError, "DEDICATED_IDLE_REQUIRED"):
                auth.complete(admin, JOB, env)
        admin.execute("UPDATE general_lab_queue.executor_pin_v2 SET active=false")
        with self.assertRaisesRegex(PermissionError, "PIN_OR_EPOCH_DENIED"):
            auth.complete(admin, JOB, env)
        admin.execute("UPDATE general_lab_queue.executor_pin_v2 SET active=true")
        admin.execute("CREATE TRIGGER wb_refuse BEFORE UPDATE ON general_lab_queue.job "
                      "FOR EACH ROW EXECUTE FUNCTION public.wb_fixture_abort()")
        with self.assertRaisesRegex(PermissionError, "COMMIT_DENIED"):
            auth.complete(admin, JOB, env)
        inspect("dispatched", 1, 0)
        admin.execute("DROP TRIGGER wb_refuse ON general_lab_queue.job")
        self.assertEqual(auth.complete(admin, JOB, env), "V2_FIXTURE_COMMITTED")
        inspect("complete", 1, 1)
        print("WINBRIDGE_V2_ATOMIC_REGRESSION independent_read=true nested_denied=true "
              "rollback=2 inherited_grants_denied=true fixture_proof=true live_host=false")
