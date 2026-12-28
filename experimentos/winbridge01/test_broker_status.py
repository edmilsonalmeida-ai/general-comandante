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
        row = (job["id"], job["request_digest"], job["operation"], "queued", 0, None, None)
        self.assertEqual(project(job, row)["state"], "queued")
        for bad in (None, row[:6], ("other", *row[1:]),
                    (*row[:4], True, None, None), (*row[:4], 1, None, None),
                    (*row[:3], "complete", 1, None, "lab-worker"),
                    (*row[:3], "queued", 0, "0"*64, None), (*row[:3], "complete", 1, "0"*64, None)):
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
        admin.execute("GRANT SELECT(id,request_digest,operation,state,fence,receipt_digest,worker) "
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

        # Native SDK integration, persisted V2 only. All authority below is disposable.
        import asyncio
        import json
        from secrets import token_hex
        from pathlib import Path
        from authenticated_mcp import NAME, server
        from authenticated_mcp import sign_receipt as legacy_sign, receipt_digest as legacy_digest
        from receipt_context_v2 import sign_receipt, digest
        from mcp.shared.memory import create_connected_server_and_client_session
        admin.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
        admin.execute("GRANT SELECT ON general_lab_queue.receipt_v2, general_lab_queue.lease_v2 TO general_winbridge_reader")
        worker_key = Ed25519PrivateKey.generate()
        worker, host, instance = "lab-fixture-signer", "host-fixture", token_hex(32)
        jobs = [request("g26-mcp-d3", "d3_canary"),
                request("g26-mcp-independent", "independent_canary")]
        old = request("g26-legacy", "independent_canary")
        grants = {("general", j["id"]): j["case"] for j in jobs+[old]}
        pins = {(host,worker): worker_key.public_key().public_bytes_raw()}
        from lease_v2_candidate import LeaseAuthority
        authority = LeaseAuthority(epoch=broker.auth.epoch,seal=broker.seal,instance=instance,
                                   generation=broker.auth.generation,host_pins=pins)
        signed_receipts = {}
        for j in jobs+[old]:
            admin.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                          (j["id"], j["request_digest"], j["operation"]))
            ident, d, op, fence, _ = admin.execute(
                "SELECT * FROM general_lab_queue.claim(%s,60)", (worker,)).fetchone()
            self.assertEqual((ident,d,op), (j["id"],j["request_digest"],j["operation"]))
            ctx = authority.reserve(admin,j,host=host,worker=worker,fence=fence)
            with self.assertRaises(psycopg.errors.UniqueViolation):
                authority.reserve(admin,j,host=host,worker=worker,fence=fence)
            self.assertTrue(admin.execute("SELECT general_lab_queue.mark_dispatched(%s,%s,%s)",
                                         (ident,worker,fence)).fetchone()[0])
            with self.assertRaises(PermissionError):
                authority.reserve(admin,j,host=host,worker=worker,fence=fence)
            if j == old:
                envelope = legacy_sign(worker_key,j,worker,1,fence)
                self.assertTrue(admin.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                    (ident,worker,fence,legacy_digest(envelope))).fetchone()[0])
                # Even the trusted-owner fixture cannot insert V1 into the V2 schema.
                with self.assertRaises(psycopg.errors.CheckViolation):
                    admin.execute("INSERT INTO general_lab_queue.receipt_v2 VALUES (%s,%s::jsonb,%s::jsonb)",
                                  (ident,json.dumps(ctx),json.dumps(envelope)))
                continue
            envelope = sign_receipt(worker_key,j,ctx)
            signed_receipts[ident] = envelope
            forged = sign_receipt(worker_key,j,dict(ctx,lease_nonce=token_hex(32)))
            with self.assertRaises(PermissionError):
                authority.complete(admin,j,forged)
            self.assertEqual(admin.execute("SELECT state FROM general_lab_queue.job WHERE id=%s",(ident,)).fetchone(),("dispatched",))
            self.assertEqual(authority.complete(admin,j,envelope),"V2_FIXTURE_COMMITTED")
            with self.assertRaises(PermissionError):
                authority.complete(admin,j,envelope)

        def make_args(j, label, actor="general"):
            signed = sign(keys[actor],broker.seal,actor,sessions[actor],"put_memory",
                          reservation(label,j["id"],j["case"]))
            return dict(signed=signed,query_id=label,job_id=j["id"],case=j["case"])

        async def roundtrip(label, *, negatives=False, selected_instance=instance, selected_pins=pins):
            private = StatusGateway(broker,read_connect,authorized_jobs=grants)
            async with create_connected_server_and_client_session(
                    server(private,queue_instance=selected_instance,host_pins=selected_pins)) as client:
                self.assertEqual({t.name for t in (await client.list_tools()).tools},{NAME})
                for i,j in enumerate(jobs):
                    args = make_args(j,label+str(i))
                    result = await client.call_tool(NAME,args)
                    if selected_instance != instance or selected_pins != pins:
                        self.assertTrue(result.isError)
                        continue
                    self.assertFalse(result.isError,str(result))
                    data = result.structuredContent
                    self.assertTrue(data["admission_authenticated"])
                    self.assertEqual(data["worker_receipt_status"],"V2_CONTEXT_SIGNATURE_MATCH_ONLY")
                    self.assertEqual(data["snapshot"]["receipt_digest"],digest(signed_receipts[j["id"]]))
                    self.assertEqual(data["snapshot"]["worker"],worker)
                    self.assertFalse(data["windows_execution_proven"])
                    self.assertFalse(data["dispatched"])
                    if negatives:
                        self.assertTrue((await client.call_tool(NAME,args)).isError)
                        self.assertTrue((await client.call_tool(NAME,make_args(j,"other"+str(i),"micelio"))).isError)
                        injected = dict(make_args(j,"inject"+str(i)),worker_receipt=signed_receipts[j["id"]])
                        self.assertTrue((await client.call_tool(NAME,injected)).isError)
                if negatives:
                    self.assertTrue((await client.call_tool(NAME,make_args(old,"legacy-denied"))).isError)

        asyncio.run(roundtrip("initial",negatives=True))
        asyncio.run(roundtrip("wrong-instance",selected_instance=token_hex(32)))
        asyncio.run(roundtrip("wrong-pin",selected_pins={(host,worker):Ed25519PrivateKey.generate().public_key().public_bytes_raw()}))
        broker.execute(sign(keys["general"],broker.seal,"general",sessions["general"],"close"))
        sessions["general"] = uuid4()
        broker.execute(sign(keys["general"],broker.seal,"general",sessions["general"],"open"))
        asyncio.run(roundtrip("reopened"))
        self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone()[0],2)
        self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.job "
                                      "WHERE id IN ('g26-mcp-d3','g26-mcp-independent') "
                                      "AND state='complete' AND fence=1").fetchone()[0],2)
        print("WINBRIDGE_AUTH_MCP_V2_PASS cases=2 reconnect=1 negatives=12 no_v1_fallback=true windows=false")
        print("WINBRIDGE_LEASE_V2_FIXTURE_PASS pre_effect=2 atomic_completion=2 host_authenticated=false")


if __name__ == "__main__":
    unittest.main()
