"""Run the complete host protocol against a disposable Unix-socket cluster."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import test_broker35_native as native
from test_colony_pair35 import WORKER, provision

from scripts import general35_pair_owner as owner
from scripts import general35_pair_review as review
from scripts import general35_session_lab as lab


class Gates(unittest.TestCase):
    def test_unknown_endpoint_rejected_before_login(self):
        for endpoint in ("localhost", "wrong.neon.tech", ""):
            with self.assertRaises(lab.Stop):
                lab.connect_host(endpoint, "not-a-password")

    def test_transport_preserves_input(self):
        import base64

        request = b'{"case":7}\n'
        p = subprocess.run(
            [sys.executable, "-I", "-B", "-c", lab.SHIM],
            input=base64.b64encode(
                b"import sys;sys.stdout.buffer.write(sys.stdin.buffer.readline())"
            )
            + b"\n"
            + request,
            check=True,
            capture_output=True,
            timeout=5,
        )
        self.assertEqual(p.stdout, request)
        instance = lab.WindowsPair.__new__(lab.WindowsPair)
        for role in ("inventory", "general", "micelio"):
            source = instance.source(role)
            self.assertLess(len(source), 60001)
            compile(base64.b64decode(source), "<test>", "exec")
        with self.assertRaises(lab.Stop):
            instance.source("other")

    def test_no_credentials_in_worker(self):
        self.assertNotIn("PGPASSWORD", lab.STEP_WORKER + lab.BOOT)
        self.assertNotIn("create=True", lab.STEP_WORKER)
        self.assertNotIn("enroll", lab.BOOT)
        self.assertEqual(sum(map(len, lab.ACTIONS)), 33)


class LiveProtocolFixture(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        with tempfile.TemporaryDirectory() as tmp, connect() as conn:
            conn.autocommit = True
            root = Path(tmp)
            pins, users = {}, {}
            for n, role in enumerate(("general", "micelio")):
                actor, pub = provision(root, role)
                pins[role] = {"actor": actor, "public": pub.hex()}
                users[role] = (800 + n, 900 + n)
            pin = review.digest([review.DOMAIN, review.plan(pins, users)])
            with self.assertRaises(lab.Stop):
                lab.host_broker(connect, pins, users)
            with patch.object(lab, "COMMITMENT", pin):
                broker = lab.host_broker(lambda: lab.Lease(conn), pins, users)
            with self.assertRaises(lab.Stop):
                lab.before(conn, broker)
            lab.exclusive(conn)
            with connect() as other:
                other.autocommit = True
                with self.assertRaises(lab.Stop):
                    lab.exclusive(other)

            def prove(role, account, frame):
                from cryptography.hazmat.primitives.asymmetric.ed25519 import (
                    Ed25519PrivateKey,
                )

                raw = (root / role / "worker35.key").read_bytes()
                return Ed25519PrivateKey.from_private_bytes(raw[-32:]).sign(frame)

            owner.enroll_first(
                admin,
                expected_pin=pin,
                run_id="42",
                read_private=lambda: (pins, users),
                invoke_private=prove,
            )
            pids = []

            @contextmanager
            def channel(role):
                with subprocess.Popen(
                    [*WORKER, "step", role, "."],
                    cwd=root / role,
                    env={},
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ) as p:
                    try:
                        pids.append(p.pid)

                        def send(frame):
                            p.stdin.write(frame)
                            p.stdin.flush()

                        yield p.stdout.readline, send
                        self.assertEqual(p.wait(10), 0)
                    finally:
                        if p.poll() is None:
                            p.kill()

            out = lab.cycle(conn, broker, pins, channel)
            self.assertEqual(len(set(pids)), 5)
            self.assertEqual(out["receipts"], 33)
            self.assertEqual(out["memory_restored_by"], 2)
            self.assertEqual(out["offline_preparations"], 2)
            self.assertNotIn(pins["general"]["actor"], json.dumps(out))
            self.assertNotIn(pins["micelio"]["actor"], json.dumps(out))
            with self.assertRaisesRegex(lab.Stop, "reconcile"):
                lab.cycle(conn, broker, pins, channel)
            self.assertEqual(len(pids), 5)
            self.assertEqual(
                admin.execute(
                    "SELECT count(*) FROM general_colony35.memory"
                ).fetchone(),
                (4,),
            )
            self.assertEqual(
                admin.execute(
                    "SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL"
                ).fetchone(),
                (0,),
            )
            sql = "SELECT encode(sha256(convert_to(string_agg(receipt_id::text,'' ORDER BY receipt_id),'UTF8')),'hex') FROM general_colony35.broker_receipt"
            self.assertEqual(admin.execute(sql).fetchone()[0], out["receipt_digest"])
