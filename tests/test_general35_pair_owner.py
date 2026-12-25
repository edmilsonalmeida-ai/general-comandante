"""First enrollment in a disposable cluster only. No host or provider access."""

import unittest
from unittest.mock import patch
from uuid import uuid4

import test_broker35_native as native
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core.colony_fontes44 import ColonyTools
from core.colony_pair35 import TOOL, Link, Task
from core.colony_postgres_broker import Authenticator, Binding, Broker
from core.colony_registry import ColonyRegistry
from general_executor.agent_pair35 import advance
from general_executor.worker35 import ROOT
from scripts import general35_pair_owner as owner
from scripts import general35_pair_review as gate


class Synthetic:
    def __init__(self):
        self.private = {role: Ed25519PrivateKey.generate() for role in gate.ACCOUNTS}
        self.records = {
            role: {
                "actor": "new35-" + uuid4().hex,
                "public": key.public_key().public_bytes_raw().hex(),
            }
            for role, key in self.private.items()
        }
        self.users = {"general": (800, 801), "micelio": (810, 811)}
        self.pin = gate.digest([gate.DOMAIN, gate.plan(self.records, self.users)])
        self.options = {
            "expected_pin": self.pin,
            "run_id": "999",
            "read_private": self.read,
            "invoke_private": self.invoke,
        }

    def read(self):
        return self.records, self.users

    def invoke(self, role, account, frame):
        return self.private[role].sign(frame)


class Verify(unittest.TestCase):
    def test_denied_before_invocation(self):
        f = Synthetic()
        for pin in ("", f.pin.upper(), "0" * 64, None):
            with self.assertRaises(PermissionError):
                owner._verify(
                    pin, "123", f.read, lambda *args: self.fail("worker reached")
                )
        f.users["general"] = (855, 858)
        with self.assertRaises(PermissionError):
            owner._verify(f.pin, "123", f.read, f.invoke)

    def test_challenges_cannot_be_replayed(self):
        f = Synthetic()
        cached = {}

        def cache(role, account, frame):
            result = f.invoke(role, account, frame)
            cached.setdefault(role, result)
            return result

        owner._verify(f.pin, "123", f.read, cache)
        with self.assertRaises(InvalidSignature):
            owner._verify(f.pin, "123", f.read, lambda r, *args: cached[r])
        with self.assertRaises(InvalidSignature):
            owner._verify(
                f.pin,
                "123",
                f.read,
                lambda role, ids, data: f.invoke("general", ids, data),
            )

    def test_replacement_after_verification_stops_adoption(self):
        first, second = Synthetic(), Synthetic()
        reads = iter([first.read(), second.read()])
        with self.assertRaises(PermissionError):
            owner._verify(first.pin, "123", lambda: next(reads), first.invoke)


class Transaction(native.PostgreSQLTests):
    """Parent test uses initdb on a private Unix socket, no network or shared data."""

    def check_channel(self, admin, connect):
        f = Synthetic()
        with connect() as restricted:
            restricted.autocommit = True
            with self.assertRaises(PermissionError):
                owner.enroll_first(
                    restricted,
                    **{
                        **f.options,
                        "read_private": lambda: self.fail("reached private channel"),
                    },
                )
        with (
            patch.object(
                owner, "_matches", side_effect=PermissionError("readback_drift")
            ),
            self.assertRaises(PermissionError),
        ):
            owner.enroll_first(admin, **f.options)
        self.assertEqual(admin.execute(owner.EMPTY).fetchone(), (True,))
        with (
            patch.object(owner, "monotonic", side_effect=[0, 115]),
            self.assertRaises(PermissionError),
        ):
            owner.enroll_first(admin, **f.options)
        self.assertEqual(admin.execute(owner.EMPTY).fetchone(), (True,))
        verified = owner.enroll_first(admin, **f.options)
        self.assertEqual(
            verified, {"members_verified": 2, "generation": 1, "sessions_proven": False}
        )
        with self.assertRaises(PermissionError):
            owner.enroll_first(admin, **f.options)
        with self.assertRaises(PermissionError):
            owner.enroll_first(admin, **Synthetic().options)
        self.assertEqual(
            verified,
            owner.inspect_first(admin, expected_pin=f.pin, read_private=f.read),
        )

        proposal = gate.plan(*f.read())
        registry = ColonyRegistry(proposal["manifest"], inventory_path=owner.INVENTORY)
        public = {
            row["actor"]: bytes.fromhex(row["public"]) for row in f.records.values()
        }
        auth = Authenticator(
            public,
            audience=gate.AUDIENCE,
            epoch=gate.EPOCH,
            generation=1,
            manifest_digest=registry.digest,
        )
        bindings = {
            e.agent_id: Binding(e.agent_id, "general35_" + e.role, e.runtime_binding)
            for e in registry.list_agents()
        }
        broker = Broker(connect, auth, registry, bindings)
        self.assertEqual(broker.seal, proposal["seal"])
        tools = ColonyTools(broker, allowed=frozenset({TOOL}))
        task = Task.load(
            f.records["general"]["actor"],
            f.records["micelio"]["actor"],
            str(uuid4()),
            broker.seal,
            ROOT,
        )

        def step(role):
            actor = f.records[role]["actor"]
            channel = Link(
                broker,
                tools,
                task,
                actor=actor,
                verified_runtime=bindings[actor].runtime_binding,
            )
            return advance(
                task,
                actor=actor,
                signer=f.private[role],
                challenge=channel.challenge,
                exchange=channel.exchange,
            )

        self.assertEqual(step("general"), "PENDING")
        self.assertEqual(step("micelio"), "PENDING")
        self.assertEqual(step("general"), "RESTORED")
        self.assertEqual(step("micelio"), "RESTORED")
        counts = admin.execute("""SELECT (SELECT count(*) FROM general_colony35.identity),
              (SELECT count(*) FROM general_colony35.broker_epoch),
              (SELECT count(*) FROM general_colony35.broker_member),
              (SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL),
              (SELECT count(*) FROM general_colony35.session WHERE closed_at IS NOT NULL),
              (SELECT count(*) FROM general_colony35.ack),
              (SELECT count(*) FROM general_colony35.message),
              (SELECT count(*) FROM general_colony35.memory),
              (SELECT count(*) FROM general_colony35.broker_receipt WHERE repeated)
            """).fetchone()
        self.assertEqual(counts, (2, 1, 2, 0, 4, 2, 2, 4, 0))
        admin.execute(
            "UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() WHERE principal='general35_micelio'"
        )
        with self.assertRaises(PermissionError):
            owner.inspect_first(admin, expected_pin=f.pin, read_private=f.read)
