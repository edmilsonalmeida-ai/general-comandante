"""Testes offline de provision_keys_v2.py e p2_handoff_real_v2.py (LAB_ONLY).

Usa PostgreSQL descartavel local (GENERAL35_TEST_PG_BIN) quando disponivel para
provar o fluxo completo: provisionamento -> produtor pinado interrompido ->
recuperacao V2 atomica -> readback READ ONLY -> recibo general.recibo.v1 valido.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from secrets import token_hex
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
WINBRIDGE = Path(__file__).resolve().parent
for p in (str(ROOT), str(WINBRIDGE), str(ROOT / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import general26_handoff_lab as h
from contract import request
import producer_lease_v2 as first
import provision_keys_v2 as prov
import p2_handoff_real_v2 as real_v2
from fixture_pins_v2 import fixture_pin
import test_broker35_native as native

CTX = dict(run="999999", attempt="1", commit="b" * 40, task=h.TASK)
WIN_BOOT = h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
CLOUD_BOOT = h.sha(b"distinct-cloud-ubuntu-boot-20261229")


class ProvisionKeysTests(unittest.TestCase):
    def test_generate_distinct_no_overwrite_and_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            p_file = Path(tmp) / "prod.key"
            r_file = Path(tmp) / "rec.key"
            p_info = prov.generate_keypair_to_file(p_file)
            r_info = prov.generate_keypair_to_file(r_file)
            self.assertNotEqual(p_info["public_key_hex"], r_info["public_key_hex"])
            self.assertEqual(prov.load_public_from_key_file(p_file)["public_key_hex"], p_info["public_key_hex"])
            with self.assertRaises(FileExistsError):
                prov.generate_keypair_to_file(p_file)

            res = prov.build_pin_sql(
                producer_pub_hex=p_info["public_key_hex"],
                recovery_pub_hex=r_info["public_key_hex"],
                epoch="lab-p2-20261229",
            )
            self.assertIn("INSERT INTO general_lab_queue.executor_pin_v2", res["sql"])
            self.assertIn(p_info["public_key_hex"], res["sql"])
            self.assertIn(r_info["public_key_hex"], res["sql"])
            # Nunca deve conter chave privada
            self.assertNotIn(p_file.read_text(encoding="ascii").strip(), res["sql"])

    def test_rejects_same_or_zero_keys(self):
        pub = "a" * 64
        with self.assertRaises(ValueError):
            prov.build_pin_sql(producer_pub_hex=pub, recovery_pub_hex=pub)
        with self.assertRaises(ValueError):
            prov.build_pin_sql(producer_pub_hex="0" * 64, recovery_pub_hex=pub)


@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"), "disposable PostgreSQL required")
class RealHandoffV2OfflineIntegration(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg

        admin.execute((native.ROOT / "sql/general_lab_queue.sql").read_text())
        admin.execute((WINBRIDGE / "receipt_v2_candidate.sql").read_text())
        admin.execute((WINBRIDGE / "grant_v2_runtime_candidate.sql").read_text())

        admin.execute((WINBRIDGE / "producer_once_v2.sql").read_text())
        with tempfile.TemporaryDirectory(prefix="p2-real-v2-test-") as tmp:
            tpath = Path(tmp)
            p_file = tpath / "producer.ed25519.key"
            r_file = tpath / "recovery.ed25519.key"
            p_info = prov.generate_keypair_to_file(p_file)
            r_info = prov.generate_keypair_to_file(r_file)
            p_pub = bytes.fromhex(p_info["public_key_hex"])
            r_key = real_v2.load_private_key_file(r_file)
            r_pub = bytes.fromhex(r_info["public_key_hex"])

            epoch = "lab-p2-20261229"
            seal = token_hex(32)
            qi = token_hex(32)
            generation = 1
            fixture_pin(admin, real_v2.PROD_HOST, real_v2.PROD_WORKER, p_pub, epoch=epoch, seal=seal, instance=qi, generation=generation)
            fixture_pin(admin, real_v2.REC_HOST, real_v2.REC_WORKER, r_pub, epoch=epoch, seal=seal, instance=qi, generation=generation)

            cp_dir = tpath / "checkpoint"
            ack_dir = tpath / "ack"
            stamp = h.sha(h.canon(dict(h.checkpoint(CTX, WIN_BOOT), key=h.sha(p_pub))))
            job = request("g26-handoff-" + stamp, "independent_canary")
            auth = real_v2.LeaseAuthority(epoch=epoch, seal=seal, instance=qi, generation=generation,
                host_pins={(first.PROD_HOST, first.PROD_WORKER): p_pub,
                           (first.REC_HOST, first.REC_WORKER): r_pub})
            # A missing producer cannot be supplied by the recovery host.
            with self.assertRaisesRegex(PermissionError, "NO_WINDOWS_RESERVATION"):
                first.take_over(admin, job, auth, "0"*64)
            admin.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                          ("g26-other-canary", "a"*64, "synthetic_readback"))
            admin.execute("INSERT INTO general_p2_once.permit(id,request_digest,expires_at) "
                          "VALUES (%s,%s,clock_timestamp()+interval '5 minutes')",
                          (job["id"], job["request_digest"]))
            admin.execute("ALTER ROLE general_lab_p2_once LOGIN")
            with psycopg.connect(host=admin.info.host, user=first.ROLE, dbname="general_lab",
                                 autocommit=True) as limited:
                for query in ("SELECT * FROM general_lab_queue.job",
                              "SELECT * FROM general_p2_once.permit",
                              "SELECT * FROM general_lab_queue.claim('lab-test',15)"):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        limited.execute(query)
                ctx = dict(host=first.PROD_HOST, worker=first.PROD_WORKER, epoch=epoch, seal=seal,
                           queue_instance=qi, generation=1, fence=1, lease_nonce=token_hex(32))
                for bad_id, context in ((job["id"], dict(ctx, fence=2)), ("g26-other-canary", ctx)):
                    with self.assertRaises(psycopg.errors.RaiseException):
                        limited.execute("SELECT general_p2_once.reserve(%s,%s,%s::jsonb,%s)",
                                        (bad_id, job["request_digest"], json.dumps(context), bytes(64)))
            # The test subprocess supplies only a newly-created private Unix socket.
            env = {"P2_EPOCH":epoch, "P2_SEAL":seal, "P2_QUEUE_INSTANCE":qi, "P2_GENERATION":"1",
                   "P2_PRODUCER_PUBLIC":p_pub.hex(), "GENERAL_LAB_PGHOST":admin.info.host}
            with patch.dict(os.environ, env, clear=True), patch.object(real_v2, "__file__", __file__):
                prod_res = real_v2.produce_pinned(cp_dir, p_file, ctx=CTX, boot=WIN_BOOT)
            self.assertEqual(prod_res["checkpoint_sha256"], stamp)
            digest = prod_res["producer_lease_sha256"]
            self.assertEqual(admin.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname=%s",
                                           (first.ROLE,)).fetchone(), (False,))
            with self.assertRaises(psycopg.OperationalError):
                psycopg.connect(host=admin.info.host, user=first.ROLE, dbname="general_lab")
            self.assertEqual(admin.execute("SELECT fence,worker,state FROM general_lab_queue.job "
                "WHERE id=%s", (job["id"],)).fetchone(), (1, first.PROD_WORKER, "leased"))
            with self.assertRaisesRegex(PermissionError, "WINDOWS_PROOF_MISMATCH"):
                first.take_over(admin, job, auth, "0"*64)
            original = admin.execute("SELECT proof FROM general_lab_queue.lease_v2 WHERE id=%s AND fence=1",
                                     (job["id"],)).fetchone()[0]
            update = "UPDATE general_lab_queue.lease_v2 SET proof=%s WHERE id=%s AND fence=1"
            admin.execute(update, (bytes(64), job["id"]))
            with self.assertRaisesRegex(PermissionError, "PROOF_DENIED"):
                first.take_over(admin, job, auth, h.sha(bytes(64)))
            admin.execute(update, (original, job["id"]))
            self.assertEqual(prod_res["status"], "PRODUCER_INTERRUPTED")
            self.assertEqual(prod_res["producer_public_hex"], p_info["public_key_hex"])

            # Reader independente com papel general_lab_v2_reader (somente leitura)
            reader = psycopg.connect(host=admin.info.host, port=admin.info.port, dbname="general_lab", user="general_lab_v2_reader", autocommit=True)
            try:
                # Contraprova: reader NAO pode escrever em receipt_v2
                with self.assertRaises((psycopg.errors.ReadOnlySqlTransaction, psycopg.errors.InsufficientPrivilege)):
                    reader.execute("DELETE FROM general_lab_queue.receipt_v2")

                recibo = real_v2.recover_commit_and_readback(
                    owner_conn=admin,
                    reader_conn=reader,
                    folder=cp_dir,
                    out=ack_dir,
                    handoff_ctx=CTX,
                    expected_checkpoint_sha256=prod_res["checkpoint_sha256"],
                    expected_lease_sha256=digest,
                    recovery_boot=CLOUD_BOOT,
                    producer_public=p_pub,
                    recovery_key=r_key,
                    epoch=epoch,
                    seal=seal,
                    queue_instance=qi,
                    generation=generation,
                    run_meta={"run_id": 999999, "commit_sha": "b" * 40, "runner": "fixture-test"},
                )
            finally:
                reader.close()

            self.assertEqual(recibo["schema_version"], "general.recibo.v1")
            self.assertEqual(recibo["verdict"], "PASS")
            self.assertEqual(recibo["scope"], "LAB_ONLY")
            self.assertFalse(recibo["gates"]["OPERATIONAL_GO"])
            self.assertEqual(recibo["gates"]["WRITE_ESCOLAR"], "NO_GO")
            self.assertEqual(recibo["budget"]["paid_usd"], 0)
            self.assertEqual(recibo["budget"]["provider_calls"], 0)
            self.assertEqual(recibo["evidence_digests"]["checkpoint_sha256"], prod_res["checkpoint_sha256"])

            self.assertEqual(recibo["evidence_digests"]["producer_lease_sha256"], digest)
            self.assertEqual(admin.execute("SELECT state,fence FROM general_lab_queue.job "
                "WHERE id='g26-other-canary'").fetchone(), ("queued", 0))
            self.assertEqual(admin.execute("SELECT fence FROM general_lab_queue.lease_v2 "
                "WHERE id=%s ORDER BY fence", (job["id"],)).fetchall(), [(1,), (2,)])
            with self.assertRaisesRegex(PermissionError, "NO_WINDOWS_RESERVATION"):
                first.take_over(admin, job, auth, digest)

            # Contraprova: mesma chave produtor/recuperador falha fechado
            with self.assertRaisesRegex(PermissionError, "DISTINCT_KEYS_REQUIRED"):
                real_v2.recover_commit_and_readback(
                    owner_conn=admin,
                    reader_conn=admin,
                    folder=cp_dir,
                    out=tpath / "ack2",
                    handoff_ctx=CTX,
                    expected_checkpoint_sha256=prod_res["checkpoint_sha256"],
                    expected_lease_sha256=digest,
                    recovery_boot=CLOUD_BOOT,
                    producer_public=r_pub,
                    recovery_key=r_key,
                    epoch=epoch,
                    seal=seal,
                    queue_instance=qi,
                    generation=generation,
                )


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        import psycopg
        sock = Path(os.environ["GENERAL_LAB_PGHOST"])
        if (os.name != "posix" or not sock.is_absolute() or not sock.name.startswith("general35-")
                or not (sock / ".s.PGSQL.5432").is_socket()):
            raise SystemExit("private fixture required")
        with patch.object(first, "connect_once", lambda: psycopg.connect(
                host=str(sock), port=5432, dbname="general_lab", user=first.ROLE, autocommit=True)):
            raise SystemExit(real_v2.main())
    unittest.main()
