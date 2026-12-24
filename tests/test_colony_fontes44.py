"""Plugin admission smoke test with real signatures and isolated PostgreSQL."""

import os
import unittest
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch
from uuid import uuid4

import test_broker35_authenticated as auth
import test_broker35_native as native

from core.colony_fontes44 import ColonyTools, reservation
from core.colony_postgres_broker import Authenticator, Binding, Broker, canonical, sign
from core.colony_registry import ColonyRegistry
from general_executor.fontes44.servidor import NAMES
from general_executor.public_get44 import PublicGet

TOOL = "deepseek_preparar"
ARGS = {"desafio": "ciencia"}


def lab(connect):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    keys = {
        r: Ed25519PrivateKey.generate()
        for r in ("general", "micelio", "ciencias", "engenharia")
    }
    records = []
    bindings = {}
    for role in keys:
        # No permissions inherited from the role name. Only this isolated fixture has grants.
        caps = ["broker35"]
        if role != "engenharia":
            caps += ["fontes44." + n for n in NAMES]
        records.append(
            {
                "agent_id": role,
                "role": role,
                "status": "BOUND",
                "runtime_binding": "isolated-" + role,
                "memory_ref": "space-" + role,
                "capabilities": caps,
            }
        )
        bindings[role] = Binding(role, "general35_" + role, "isolated-" + role)
    registry = ColonyRegistry(
        {"version": "fixture", "agents": records}, inventory_path=auth.INVENTORY
    )
    verifier = Authenticator(
        {r: k.public_key().public_bytes_raw() for r, k in keys.items()},
        audience="isolated",
        epoch="first",
        generation=1,
        manifest_digest=registry.digest,
    )
    return Broker(connect, verifier, registry, bindings), keys


@unittest.skipUnless(auth.HAS_ED, "requires cryptography")
class HostTests(unittest.TestCase):
    def setUp(self):
        self.b, self.keys = lab(lambda: self.fail("unexpected DB access"))
        self.host = ColonyTools(self.b, allowed=frozenset(NAMES))
        self.sid = uuid4()

    def packet(self, actor="micelio", tool=TOOL, args=ARGS):
        return sign(
            self.keys[actor],
            self.b.seal,
            actor,
            self.sid,
            "put_memory",
            reservation("a", tool, args),
        )

    def test_fail_closed(self):
        p = self.packet()
        invalid = deepcopy(p)
        invalid["frame"]["actor"] = "general"
        for req, task, name, args in [
            (invalid, "a", TOOL, ARGS),
            (p, "b", TOOL, ARGS),
            (p, "a", TOOL, {}),
            (self.packet("engenharia"), "a", TOOL, ARGS),
            (p, "a", "capes_catalogo", {}),
            (
                sign(
                    self.keys["micelio"],
                    self.b.seal,
                    "micelio",
                    self.sid,
                    "read_memory",
                ),
                "a",
                TOOL,
                ARGS,
            ),
            ({}, "a", TOOL, ARGS),
        ]:
            with self.subTest(task=task, name=name), self.assertRaises(PermissionError):
                self.host.run(req, task, name, args)

    def test_no_host_permission(self):
        with self.assertRaises(PermissionError):
            ColonyTools(self.b).run(self.packet(), "a", TOOL, ARGS)
        with self.assertRaises(PermissionError):
            ColonyTools(self.b, allowed=frozenset(["datajud_tjmt"]))
        with self.assertRaises(PermissionError):
            ColonyTools(object(), allowed=frozenset(NAMES))

    def test_no_implicit_network(self):
        tool = "ibge_municipality_get"
        args = {"municipality": 5107040}
        with (
            patch.object(PublicGet, "fetch") as fetch,
            self.assertRaisesRegex(PermissionError, "live_disabled"),
        ):
            self.host.run(self.packet(tool=tool, args=args), "a", tool, args)
        fetch.assert_not_called()

    def test_receipt_and_replay(self):
        req = self.packet()
        p = self.b.prepare(req)
        result = {"key": "fontes44.a", "version": 1}
        for key, wrong in [
            ("repeated", True),
            ("subject", "different"),
            ("session_id", str(uuid4())),
            ("generation", 2),
            ("request_sha256", "0" * 64),
            ("agent_id", "ciencias"),
            ("action", "open"),
        ]:
            obj = self.b.validate_result(p, auth.result_for(p, result))
            obj["receipt"][key] = wrong
            with (
                patch.object(self.b, "execute", return_value=obj),
                patch("core.colony_fontes44.safe_call") as tool,
            ):
                with self.subTest(field=key), self.assertRaises(PermissionError):
                    self.host.run(req, "a", TOOL, ARGS)
                tool.assert_not_called()

    def test_previous_role_label_is_not_a_key(self):
        with self.assertRaises(PermissionError):
            self.host.run({"role": "micelio", "status": "BOUND"}, "a", TOOL, ARGS)
        with self.assertRaises(ValueError):
            reservation("a", "datajud_tjmt", {})


@unittest.skipUnless(
    os.environ.get("GENERAL35_TEST_PG_BIN"), "requires private PostgreSQL binaries"
)
class IsolatedPlugin(native.PostgreSQLTests):
    # Reuse the existing disposable database harness only. No external endpoint.
    def check_channel(self, admin, connect):
        import psycopg

        b, keys = lab(connect)
        with admin.transaction():
            admin.execute(
                "INSERT INTO general_colony35.broker_epoch VALUES (1,%s,%s)",
                (b.auth.epoch, b.seal),
            )
            for role in keys:
                admin.execute(
                    "INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",
                    (role, "general35_" + role),
                )
                admin.execute(
                    "INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,%s,%s)",
                    (role, "general35_" + role),
                )
        host = ColonyTools(b, allowed=frozenset(NAMES))
        sessions = {r: uuid4() for r in keys}

        def packet(role, op, args=None):
            return sign(keys[role], b.seal, role, sessions[role], op, args)

        for actor in keys:
            b.execute(packet(actor, "open"))

        def invoke(role, task="a"):
            return host.run(
                packet(role, "put_memory", reservation(task, TOOL, ARGS)),
                task,
                TOOL,
                ARGS,
            )

        g, m = "general", "micelio"
        first = invoke(g)
        self.assertFalse(first["result"]["result"]["dados"]["enviado"])
        self.assertEqual(
            first["output_sha256"], sha256(canonical(first["result"])).hexdigest()
        )
        self.assertFalse(first["admission"]["repeated"])
        self.assertEqual(invoke("ciencias")["admission"]["agent_id"], "ciencias")
        with self.assertRaises(PermissionError):
            invoke("engenharia")
        mid = str(uuid4())
        b.execute(
            packet(
                g,
                "send",
                {"peer": m, "message_id": mid, "value": first["output_sha256"]},
            )
        )
        self.assertEqual(
            b.execute(packet(m, "read_messages"))["data"][0]["payload"]["ref"],
            first["output_sha256"],
        )
        b.execute(packet(m, "ack", {"message_id": mid}))
        second = invoke(m)
        self.assertEqual(second["output_sha256"], first["output_sha256"])
        reply = str(uuid4())
        b.execute(
            packet(
                m,
                "reply",
                {
                    "peer": g,
                    "message_id": reply,
                    "reply_to": mid,
                    "value": second["output_sha256"],
                },
            )
        )
        b.execute(packet(g, "ack", {"message_id": reply}))
        for actor in (m, g):
            b.execute(packet(actor, "close"))
            with self.assertRaises(psycopg.Error):
                invoke(actor, "closed")
            sessions[actor] = uuid4()
            b.execute(packet(actor, "open"))
            self.assertEqual(
                b.execute(packet(actor, "read_memory"))["data"],
                [["fontes44.a", 1, {"ref": reservation("a", TOOL, ARGS)["value"]}]],
            )
            messages = b.execute(packet(actor, "read_messages"))["data"]
            self.assertEqual(len(messages), 2)
            self.assertTrue(all(x["acknowledged"] for x in messages))
            with self.assertRaisesRegex(PermissionError, "repeated"):
                invoke(actor)
        admin.execute(
            "UPDATE general_colony35.broker_member SET revoked_at=clock_timestamp() WHERE agent_id=%s",
            (m,),
        )
        with self.assertRaises(psycopg.Error):
            invoke(m, "revoked")
