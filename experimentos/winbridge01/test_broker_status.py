"""Real signature and disposable database test; never connect to deployed LAB."""
import os
from uuid import uuid4
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core.colony_postgres_broker import Authenticator, Binding, Broker, sign
from core.colony_registry import ColonyRegistry
from contract import request
from broker_status import CAPABILITY, StatusGateway, project, reservation
import test_broker35_native as native
import test_broker35_authenticated as auth


class ProjectionTests(unittest.TestCase):
    def test_projection_denies_mismatch(self):
        job = request("g26-status", "independent_canary")
        row = (job["id"], job["request_digest"], job["operation"], "queued", 0, None)
        self.assertEqual(project(job, row)["state"], "queued")
        for bad in (None, row[:5], ("other", *row[1:]),
                    (*row[:4], True, None), (*row[:4], 1, None),
                    (*row[:3], "complete", 1, None),
                    (*row[:3], "queued", 0, "0"*64)):
            with self.subTest(bad=bad), self.assertRaises(PermissionError):
                project(job, bad)


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "private PostgreSQL required")
class NativeStatus(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg
        keys = {role: Ed25519PrivateKey.generate() for role in ("general", "micelio")}
        registry = ColonyRegistry({"version": "status-fixture", "agents": [
            dict(agent_id=r, role=r, status="BOUND", runtime_binding="test-"+r,
                 memory_ref="space-"+r, capabilities=["broker35", CAPABILITY])
            for r in keys]}, inventory_path=auth.INVENTORY)
        verifier = Authenticator({r:k.public_key().public_bytes_raw() for r,k in keys.items()},
                                 audience="status-fixture", epoch="one", generation=1,
                                 manifest_digest=registry.digest)
        broker = Broker(connect, verifier, registry, {
            r: Binding(r, "general35_"+r, "test-"+r) for r in keys})
        admin.execute((native.ROOT / "sql/general_lab_queue.sql").read_text())
        # Fixture-only role and privileges on the disposable socket/database.
        admin.execute("CREATE ROLE general_winbridge_reader LOGIN")
        admin.execute("GRANT USAGE ON SCHEMA general_lab_queue TO general_winbridge_reader")
        admin.execute("GRANT SELECT(id,request_digest,operation,state,fence,receipt_digest) "
                      "ON general_lab_queue.job TO general_winbridge_reader")
        admin.execute("INSERT INTO general_colony35.broker_epoch VALUES (1,%s,%s)",
                      (verifier.epoch, broker.seal))
        for r in keys:
            admin.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) "
                          "VALUES (%s,'postgres-role',%s)", (r, "general35_"+r))
            admin.execute("INSERT INTO general_colony35.broker_member(generation,agent_id,principal) "
                          "VALUES (1,%s,%s)", (r, "general35_"+r))
        # Reuse only the verified local Unix socket of the isolated harness.
        def read_connect():
            return psycopg.connect(host=admin.info.host, port=admin.info.port,
                                   dbname="general_lab", user="general_winbridge_reader")
        case = "independent_canary"
        job = request("g26-status", case)
        admin.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                      (job["id"], job["request_digest"], job["operation"]))
        gw = StatusGateway(broker, read_connect, authorized_jobs={("general", job["id"]): case})
        sessions = {r: uuid4() for r in keys}
        def packet(actor, query, chosen=case):
            return sign(keys[actor], broker.seal, actor, sessions[actor], "put_memory",
                        reservation(query, job["id"], chosen))
        for r in keys:
            broker.execute(sign(keys[r], broker.seal, r, sessions[r], "open"))
        req = packet("general", "first")
        out = gw.read(req, "first", job["id"], case)
        self.assertEqual(out["snapshot"]["state"], "queued")
        self.assertFalse(out["windows_execution_proven"])
        self.assertFalse(out["worker_authenticated"])
        with self.assertRaises(PermissionError):
            gw.read(packet("micelio", "other"), "other", job["id"], case)
        with self.assertRaises(PermissionError):
            gw.read(packet("general", "wrong", "d3_canary"), "wrong", job["id"], case)
        with self.assertRaises((PermissionError, psycopg.Error)):
            gw.read(req, "first", job["id"], case)
        # The fixture worker advances the existing queue via its native API.
        ident, digest, operation, fence, _ = admin.execute(
            "SELECT * FROM general_lab_queue.claim('lab-fixture',60)").fetchone()
        self.assertTrue(admin.execute("SELECT general_lab_queue.mark_dispatched(%s,%s,%s)",
                                     (ident, "lab-fixture", fence)).fetchone()[0])
        self.assertTrue(admin.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                                     (ident, "lab-fixture", fence, "a"*64)).fetchone()[0])
        out = gw.read(packet("general", "second"), "second", job["id"], case)
        self.assertEqual(out["snapshot"]["receipt_digest"], "a"*64)
        self.assertFalse(out["windows_execution_proven"])
        print("WINBRIDGE_BROKER_STATUS_NATIVE_PASS scope=disposable_postgres worker_authenticated=false")


if __name__ == "__main__":
    unittest.main()
