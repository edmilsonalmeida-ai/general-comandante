"""Authenticated PR #43 regressions. All ephemeral key material stays in process."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from core.colony_registry import ColonyRegistry, inventory_roles
from core.colony_postgres_broker import Authenticator, Binding, Broker, DISPATCH, SETUP, sign

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/missoes/role_inventory35.json"
HAS_ED = importlib.util.find_spec("cryptography") is not None


def fixture(connect, *, keys=None, generation=1):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    roles = sorted(inventory_roles(INVENTORY))
    if keys is None:
        keys = {r: Ed25519PrivateKey.generate() for r in roles}
    registry = ColonyRegistry(dict(version="v1", agents=[
        dict(agent_id=r, role=r, runtime_binding="test-"+r, memory_ref="space-"+r,
             status="BOUND", capabilities=["broker35"]) for r in roles]), inventory_path=INVENTORY)
    bindings = {r: Binding(r, "general35_"+r, "test-"+r) for r in roles}
    auth = Authenticator({r: k.public_key().public_bytes_raw() for r, k in keys.items()},
                         audience="test-lab", epoch="round-"+str(generation),
                         generation=generation, manifest_digest=registry.digest)
    return Broker(connect, auth, registry, bindings), keys


def result_for(p, data):
    raw = json.dumps(data)
    r = dict(receipt_id=str(uuid4()), agent_id=p["actor"], session_id=p["session"],
             action=p["action"], generation=p["generation"], repeated=False,
             request_sha256=p["request_sha256"], result_sha256=sha256(raw.encode()).hexdigest(),
             subject=p["args"].get("message_id", p["args"].get("key", p["session"])),
             recorded_at=datetime.now(timezone.utc).isoformat())
    return {"result_text": raw, "receipt": r}


@unittest.skipUnless(HAS_ED, "Install requirements-broker35.txt for signed requests")
class AuthTests(unittest.TestCase):
    def setUp(self):
        self.connect = MagicMock()
        self.conn = self.connect.return_value
        self.cur = self.conn.cursor.return_value.__enter__.return_value
        self.b, self.keys = fixture(self.connect)
        self.s = str(uuid4())
        self.msg = dict(message_id=str(uuid4()), peer="micelio", value="ref-1")

    def issue(self, op="read_messages", args=None, actor="general"):
        return sign(self.keys[actor], self.b.seal, actor, self.s, op, args)

    def test_all_roles_unique_and_no_agent_substitution(self):
        self.assertEqual(len(self.keys), 9)
        for actor in self.keys:
            p = self.b.prepare(self.issue(actor=actor))
            self.assertEqual(p["role"], "general35_"+actor)
            self.assertEqual(p["actor"], actor)
        request = sign(self.keys["micelio"], self.b.seal, "general", self.s, "read_memory")
        with self.assertRaises(PermissionError):
            self.b.execute(request)
        self.connect.assert_not_called()

    def test_change_after_signature(self):
        request = self.issue("send", self.msg)
        for field, value in [("actor", "vigia"), ("action", "reply"), ("session", str(uuid4())),
                             ("nonce", "0"*48), ("role", "general35_broker"), ("domain", "other"),
                             ("args", dict(self.msg, peer="vigia")), ("args", dict(self.msg, value="other"))]:
            altered = deepcopy(request)
            altered["frame"][field] = value
            with self.subTest(field=field), self.assertRaises(PermissionError):
                self.b.execute(altered)
        self.connect.assert_not_called()

    def test_expiry_future_bad_signature_and_wrong_epoch(self):
        request = self.issue()
        for t in [request["frame"]["issued"]-1, request["frame"]["expires"]]:
            with patch("core.colony_postgres_broker.time.time", return_value=t):
                with self.assertRaises(PermissionError):
                    self.b.execute(request)
        rotated, _ = fixture(self.connect, keys=self.keys, generation=2)
        with self.assertRaises(PermissionError):
            rotated.execute(request)
        with self.assertRaises(PermissionError):
            self.b.execute(dict(request, signature="0"*128))
        self.connect.assert_not_called()

    def test_manifest_and_key_pins(self):
        keys = dict(self.keys, vigia=self.keys["general"])
        with self.assertRaises(ValueError):
            fixture(self.connect, keys=keys)
        original = self.issue()
        changed, _ = fixture(self.connect)
        with self.assertRaises(PermissionError):
            changed.execute(original)
        self.b.auth.manifest_digest = "0"*64
        with self.assertRaises(PermissionError):
            self.b.execute(original)
        self.connect.assert_not_called()

    def test_mismatched_binding_with_real_policy(self):
        b = Broker(self.connect, self.b.auth, self.b.registry,
                   dict(self.b.bindings, general=Binding("general","general35_general","other")))
        with self.assertRaises(PermissionError):
            b.execute(self.issue())
        self.connect.assert_not_called()

    def test_structural_denials(self):
        for args in [dict(self.msg, peer="general"), dict(self.msg, value="not an opaque reference"),
                     dict(self.msg, value="a"*161), dict(self.msg, role="general35_broker"),
                     dict(self.msg, message_id="bad")]:
            with self.assertRaises(ValueError):
                self.issue("send", args)
        with self.assertRaises(ValueError):
            self.issue("put_memory", dict(key="memo", value="v", version=True))
        with self.assertRaises(PermissionError):
            self.b.execute(self.issue("send", dict(self.msg, peer="unknown")))
        self.connect.assert_not_called()

    def test_result_integrity_before_commit(self):
        req = self.issue()
        valid = result_for(self.b.prepare(req), [])
        cases = [dict(valid, result_text='[1]'), {}, dict(valid, data=[])]
        for key in valid["receipt"]:
            damaged = deepcopy(valid)
            del damaged["receipt"][key]
            cases.append(damaged)
        for field, v in [("generation", True), ("agent_id", "vigia"), ("subject", "another"),
                         ("recorded_at", "2026-12-22"), ("session_id", str(uuid4())),
                         ("request_sha256", "0"*64), ("result_sha256", "0"*64), ("repeated", 0)]:
            cases.append(dict(valid, receipt=dict(valid["receipt"], **{field: v})))
        for invalid in cases:
            self.cur.fetchone.return_value = (invalid,)
            with self.assertRaises(PermissionError):
                self.b.execute(req)
        self.assertEqual(self.conn.rollback.call_count, len(cases))
        self.assertEqual(self.conn.close.call_count, len(cases))
        self.conn.commit.assert_not_called()

    def test_cross_actor_result_even_with_matching_hash(self):
        p = self.b.prepare(self.issue())
        wrong = [dict(message_id=str(uuid4()), sender="vigia", recipient="micelio", reply_to=None,
                      payload={"ref":"private"}, acknowledged=False)]
        with self.assertRaises(PermissionError):
            self.b.validate_result(p, result_for(p, wrong))

    def test_legacy_wrappers_preserve_signed_parameter_scope(self):
        mid = self.msg["message_id"]
        req = self.issue("send", self.msg)
        with self.assertRaises(PermissionError):
            self.b.send(req, "general", self.s, "micelio", mid, {"ref":"substitute"})
        with self.assertRaises(PermissionError):
            self.b.acknowledge(req, "general", self.s, mid)
        self.connect.assert_not_called()
        self.cur.fetchone.return_value = (result_for(self.b.prepare(req), mid),)
        self.assertEqual(self.b.send(req, "general", self.s, "micelio", mid, {"ref":"ref-1"}), mid)
        self.assertEqual([c.args[0] for c in self.cur.execute.call_args_list], [*SETUP, DISPATCH])
        self.conn.commit.assert_called_once()
        self.conn.close.assert_called_once()

    def test_database_exception_rolls_back(self):
        self.cur.execute.side_effect = RuntimeError("synthetic database error")
        with self.assertRaises(RuntimeError):
            self.b.execute(self.issue())
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()
        self.conn.commit.assert_not_called()
