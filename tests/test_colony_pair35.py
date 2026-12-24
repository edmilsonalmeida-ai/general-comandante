"""LAB only. Temporary keys and new subjects; no network, no historical enrollment."""

import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import test_broker35_authenticated as fixture
import test_broker35_native as native

from core.colony_fontes44 import ColonyTools
from core.colony_pair35 import TOOL, Link, Task, check_memory, check_messages
from core.colony_pipe35 import drive
from core.colony_postgres_broker import Authenticator, Binding, Broker, sign
from core.colony_registry import ColonyRegistry
from general_executor.agent_pair35 import advance
from general_executor.worker35 import ROLES, ROOT

WORKER = [
    sys.executable,
    "-I",
    "-B",
    "-c",
    (
        "import sys;sys.path.insert(0,sys.argv.pop(1));"
        "from general_executor.worker35 import main;main(*sys.argv[1:])"
    ),
    str(fixture.ROOT),
]
POSIX = os.name == "posix" and os.getuid() != 0 and fixture.HAS_ED


def provision(root, role):
    home = root / role
    home.mkdir(mode=0o700)
    p = subprocess.run(
        [*WORKER, "provision", role, str(home)],
        env={},
        cwd=home,
        capture_output=True,
        timeout=12,
        check=True,
    )
    record = json.loads(p.stdout)
    if record.keys() != {"candidate", "role", "public"} or record["role"] != role:
        raise ValueError("bad_candidate")
    return record["candidate"], bytes.fromhex(record["public"])


def isolated(connect, records):
    # Disposable database ONLY. Production must never take pins from the client.
    bindings, pins, rows = {}, {}, []
    for role, (actor, key) in records.items():
        runtime = "fixture-runtime-" + role
        bindings[actor] = Binding(actor, "general35_" + role, runtime)
        pins[actor] = key
        rows.append(
            {
                "agent_id": actor,
                "role": role,
                "status": "BOUND",
                "runtime_binding": runtime,
                "memory_ref": "sandbox-" + uuid4().hex,
                "capabilities": ["broker35", "fontes44." + TOOL],
            }
        )
    manifest = ColonyRegistry(
        {"version": "fixture", "agents": rows}, inventory_path=fixture.INVENTORY
    )
    verifier = Authenticator(
        pins,
        audience="disposable",
        generation=1,
        epoch=uuid4().hex,
        manifest_digest=manifest.digest,
    )
    b = Broker(connect, verifier, manifest, bindings)
    job = Task.load(
        records["general"][0], records["micelio"][0], str(uuid4()), b.seal, ROOT
    )
    return b, ColonyTools(b, allowed=frozenset({TOOL})), job


@unittest.skipUnless(fixture.HAS_ED, "requires cryptography")
class PairTests(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        self.keys = {r: Ed25519PrivateKey.generate() for r in ROLES}
        records = {
            r: ("new35-" + uuid4().hex, k.public_key().public_bytes_raw())
            for r, k in self.keys.items()
        }
        self.b, self.tools, self.t = isolated(lambda: self.fail("DB reached"), records)
        self.channel = Link(
            self.b,
            self.tools,
            self.t,
            actor=self.t.coordinator,
            verified_runtime="fixture-runtime-general",
        )

    def test_refuse_shared_identity_and_wrong_runtime(self):
        t = self.t
        with self.assertRaises(ValueError):
            Task.load(t.coordinator, t.coordinator, t.mission, t.seal, ROOT)
        with self.assertRaises(PermissionError):
            Link(
                self.b,
                self.tools,
                t,
                actor=t.coordinator,
                verified_runtime="fixture-runtime-micelio",
            )
        with self.assertRaises(PermissionError):
            t.plan("general")
        with self.assertRaises(PermissionError):
            Link(
                self.b,
                self.tools,
                Task.load(t.reviewer, t.coordinator, t.mission, t.seal, ROOT),
                actor=t.coordinator,
                verified_runtime="fixture-runtime-general",
            )

    def test_foreign_signer_stale_open_replay_and_out_of_order(self):
        t, link = self.t, self.channel

        def req(op, args=None, role="general", session=None):
            return sign(
                self.keys[role],
                t.seal,
                t.coordinator,
                session or link.challenge,
                op,
                args,
            )

        for p in [
            req("open", role="micelio"),
            req("open", session=uuid4()),
            req("read_memory"),
        ]:
            with self.assertRaises(PermissionError):
                link.exchange(p)
        first = req("open")
        with patch.object(self.b, "execute", return_value={"data": link.challenge}):
            link.exchange(first)
        for p in [
            first,
            req("put_memory", t.checkpoint),
            req("send", t.plan(t.coordinator)["send"]),
            req("read_receipts"),
            req("put_memory", t.call),
            req("ack", t.plan(t.coordinator)["ack"]),
        ]:
            with self.assertRaises(PermissionError):
                link.exchange(p)

    def test_incomplete_reservation_requires_reconciliation(self):
        t = self.t

        def result(p):
            data = {
                "read_memory": [[t.call["key"], 1, {"ref": t.call["value"]}]],
                "read_messages": [],
                "open": p["session"],
                "close": p["session"],
            }[p["action"]]
            return self.b.validate_result(p, fixture.result_for(p, data))

        with (
            patch.object(self.b, "_execute", side_effect=result),
            patch.object(self.tools, "run") as dispatch,
        ):
            status = advance(
                t,
                actor=t.coordinator,
                signer=self.keys["general"],
                challenge=self.channel.challenge,
                exchange=self.channel.exchange,
            )
            self.assertEqual(status, "RECONCILE")
            dispatch.assert_not_called()

    def test_detect_tampered_memory_and_wrong_sender(self):
        t = self.t
        with self.assertRaises(PermissionError):
            check_memory(t, [[t.call["key"], 1, {"ref": "changed"}]])
        with self.assertRaises(PermissionError):
            check_messages(
                t,
                [
                    {
                        "message_id": t.question,
                        "sender": t.reviewer,
                        "recipient": t.coordinator,
                        "reply_to": None,
                        "payload": {"ref": "sha256:" + t.batch},
                        "acknowledged": False,
                    }
                ],
            )

    @unittest.skipUnless(POSIX, "requires unprivileged POSIX worker")
    def test_provision_once_without_key_disclosure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, k = provision(root, "general")
            m, v = provision(root, "micelio")
            self.assertNotEqual(a, m)
            self.assertNotEqual(k, v)
            home = root / "general"
            for op, role in [("provision", "general"), ("step", "micelio")]:
                p = subprocess.run(
                    [*WORKER, op, role, str(home)],
                    env={},
                    cwd=home,
                    input=b"",
                    check=False,
                    capture_output=True,
                    timeout=12,
                )
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(p.stdout, b"")
            home.chmod(0o755)
            p = subprocess.run(
                [*WORKER, "step", "general", str(home)],
                env={},
                cwd=home,
                input=b"",
                check=False,
                capture_output=True,
                timeout=12,
            )
            self.assertIn(b"private_directory_required", p.stderr)


@unittest.skipUnless(POSIX, "requires unprivileged POSIX worker")
class NewWorkers(native.PostgreSQLTests):
    def check_channel(self, admin, connect):
        import psycopg

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = {r: provision(root, r) for r in ROLES}
            b, tools, t = isolated(connect, records)
            with admin.transaction():
                admin.execute(
                    "INSERT INTO general_colony35.broker_epoch VALUES (1,%s,%s)",
                    (b.auth.epoch, b.seal),
                )
                for actor, binding in b.bindings.items():
                    admin.execute(
                        "INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",
                        (actor, binding.role),
                    )
                    admin.execute(
                        "INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,%s,%s)",
                        (actor, binding.role),
                    )
            challenges = set()
            pids = set()

            def step(role, crash=False):
                actor = records[role][0]
                link = Link(
                    b, tools, t, actor=actor, verified_runtime="fixture-runtime-" + role
                )
                self.assertNotIn(link.challenge, challenges)
                challenges.add(link.challenge)
                with subprocess.Popen(
                    [*WORKER, "step", role, str(root / role)],
                    env={},
                    cwd=root / role,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=0,
                ) as p:
                    pids.add(p.pid)

                    def send(line):
                        if (
                            crash
                            and json.loads(line).get("receipt", {}).get("action")
                            == "close"
                        ):
                            # PostgreSQL committed the close; the worker never receives the response.
                            p.kill()
                            self.assertEqual(p.wait(5), -signal.SIGKILL)
                            raise InterruptedError("after_close")
                        p.stdin.write(line)

                    def receive(n):
                        if not select.select([p.stdout], [], [], 10)[0]:
                            raise TimeoutError
                        return p.stdout.readline(n)

                    try:
                        outcome = drive(link, receive, send)
                        self.assertEqual(p.wait(5), 0)
                        return outcome
                    finally:
                        if p.poll() is None:
                            p.kill()
                            p.wait(5)

            with patch.object(tools, "run", wraps=tools.run) as run:
                self.assertEqual(step("micelio"), "WAITING")
                self.assertEqual(step("general"), "PENDING")
                with self.assertRaisesRegex(InterruptedError, "after_close"):
                    step("micelio", crash=True)
                self.assertEqual(step("general"), "RESTORED")
                self.assertEqual(step("micelio"), "RESTORED")
                self.assertEqual(run.call_count, 2)
            self.assertEqual(len(pids), 5)
            self.assertEqual(len(challenges), 5)

            def count(sql):
                return admin.execute(
                    "SELECT count(*) FROM general_colony35." + sql
                ).fetchone()[0]

            self.assertEqual(count("session"), 5)
            self.assertEqual(count("session WHERE closed_at IS NULL"), 0)
            self.assertEqual(count("ack"), 2)
            self.assertEqual(count("message"), 2)
            self.assertEqual(count("memory"), 4)
            self.assertEqual(count("broker_receipt WHERE repeated"), 0)
            self.assertEqual(count("broker_receipt WHERE action='close'"), 5)
            receipts = count("broker_receipt")
            admin.execute(
                "UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() WHERE agent_id=%s",
                (t.reviewer,),
            )
            with self.assertRaisesRegex(psycopg.Error, "Inactive identity"):
                step("micelio")
            self.assertEqual(count("broker_receipt"), receipts)
            print(
                json.dumps(
                    {
                        "scope": "NEW_WORKER_FIXTURE",
                        "historical_binding": False,
                        "distinct_signers": 2,
                        "sessions_closed": 5,
                        "acks": 2,
                        "post_restart_reads": 2,
                        "database_receipts": receipts,
                        "offline_preparations": 2,
                        "paid_calls": 0,
                        "revoked_denied": True,
                    }
                )
            )
