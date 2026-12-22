"""Synthetic GENERAL #35 fixtures. No provider, historical agent or real grant."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import unittest

from core.colony_registry import ColonyRegistry, inventory_roles
from core.learning_authority35 import LabAuthority, sign_lab
from core.learning_mailbox35 import LearningMailbox

INVENTORY = Path(__file__).resolve().parents[1] / "docs" / "missoes" / "role_inventory35.json"
A, B, C = "origin", "destination", "observer"
PLUGIN = "lab-local"


def manifest():
    return {"version": "fixture-1", "agents": [
        dict(agent_id=name, role=role, status="BOUND", runtime_binding="binding-" + name,
             memory_ref="memory-" + name, capabilities=[PLUGIN])
        for name, role in ((A, "engenharia"), (B, "micelio"), (C, "vigia"))
    ]}


def fixture(folder, role, inventory=None, *, generation=1, epoch='test-1', rotate_from=None):
    registry = ColonyRegistry(manifest() if inventory is None else inventory, inventory_path=INVENTORY)
    session = object()

    def verify(given, *, action, subject, authority, principal, manifest_version, **scope):
        if (given is not session or authority != "lab" or principal != "fixture-" + subject
                or manifest_version != registry.version):
            return False
        if action == "revoke":
            return role == "admin"
        if scope["runtime_binding"] != "binding-" + subject or scope["memory_ref"] != "memory-" + subject:
            return False
        if action in ("register", "grant"):
            return role == "admin"
        if action in ("enqueue", "reply"):
            return role == subject and scope["recipient_binding"] == "binding-" + scope["recipient"]
        return role == subject and action in ("read", "acknowledge")

    return LearningMailbox(folder / "mail.sqlite", verify, registry=registry,
                           manifest_pin=(registry.version, registry.digest, generation, epoch),
                           rotate_from=rotate_from), session


class InventoryTests(unittest.TestCase):
    def test_public_inventory_never_grants_access(self):
        self.assertEqual(inventory_roles(INVENTORY),
                         {"engenharia", "micelio", "general", "forrageiras", "ciencias",
                          "operacoes", "governanca", "vigia", "conselho"})
        with self.assertRaises(ValueError):
            ColonyRegistry.load_manifest(INVENTORY, inventory_path=INVENTORY)
        data = json.loads(INVENTORY.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "public.json"
            data["roles"][0]["agent_id"] = "unverified"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                inventory_roles(path)
            data["roles"][0]["agent_id"] = None
            data["policy"]["automatic_enrollment"] = True
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                inventory_roles(path)

    def test_private_manifest_requires_known_roles_and_active_bindings(self):
        data = manifest()
        data["agents"][0].update(status="DOCUMENTED", runtime_binding=None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            registry = ColonyRegistry.load_manifest(path, inventory_path=INVENTORY)
            self.assertEqual(registry.export_manifest(), data)
            with self.assertRaises(PermissionError):
                registry.context("register", A)
            with self.assertRaises(KeyError):
                registry.get("unknown")
            data["agents"][-1]["role"] = "unknown"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                ColonyRegistry.load_manifest(path, inventory_path=INVENTORY)
            self.assertEqual(registry.get(C).role, "vigia")

    def test_no_alias_or_partial_import(self):
        original = ColonyRegistry(manifest(), inventory_path=INVENTORY)
        for key in ("agent_id", "memory_ref", "runtime_binding"):
            bad = original.export_manifest()
            bad["agents"][-1][key] = bad["agents"][0][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                ColonyRegistry(bad, inventory_path=INVENTORY)
        self.assertEqual(original.export_manifest(), manifest())

    def test_invalid_entries_and_duplicate_json_keys(self):
        for invalid in (dict(status="OPERATIONAL"), dict(runtime_binding=None),
                        dict(status="BLOCKED"), dict(role=" "), dict(capabilities="read"),
                        dict(capabilities=[PLUGIN, PLUGIN]), dict(agent_id="a b"),
                        dict(capabilities=[None]), dict(memory_ref=""), dict(unexpected=True)):
            data = manifest()
            data["agents"][0].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ColonyRegistry(data, inventory_path=INVENTORY)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"version":"dup",' + json.dumps(manifest())[1:], encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
                ColonyRegistry.load_manifest(path, inventory_path=INVENTORY)

    def test_binding_requires_strict_host_approval_and_scoped_capability(self):
        registry = ColonyRegistry(manifest(), inventory_path=INVENTORY)
        with tempfile.TemporaryDirectory() as tmp:
            for verify in (None, lambda *args, **kwargs: 1):
                with self.assertRaises((TypeError, PermissionError)):
                    box = LearningMailbox(Path(tmp) / "refuse.sqlite", verify, registry=registry)
                    box.register(object(), A, "lab", "fixture-" + A)
        with self.assertRaises(PermissionError):
            registry.context("read", A, plugin="other")
        with self.assertRaises(PermissionError):
            registry.context("enqueue", A, recipient="unknown", plugin=PLUGIN)
        with self.assertRaises(PermissionError):
            registry.context("unexpected", A)


def signed_client(folder, role, key, inventory=None):
    """A test process gets only its own key and a narrowly scoped local policy."""
    registry = ColonyRegistry(manifest() if inventory is None else inventory, inventory_path=INVENTORY)
    runtime = "binding-" + role
    principal = "fixture-" + role
    actions = ("read", "acknowledge", "enqueue" if role == A else "reply")
    scopes = {(action, role, "lab", principal, PLUGIN, runtime) for action in actions}
    authority = LabAuthority({role: key}, {role: scopes}, audience="lab-p0", epoch="test-1")

    def sign(action, **scope):
        context = registry.context(action, role, plugin=PLUGIN, recipient=scope.get("recipient"))
        claims = dict(action=action, subject=role, authority="lab", principal=principal,
                      plugin=PLUGIN, manifest_generation=1, **scope, **context)
        return sign_lab(key, kid=role, runtime=runtime, audience="lab-p0", epoch="test-1",
                        kind="mailbox", claims=claims)

    return LearningMailbox(folder / "mail.sqlite", authority, registry=registry,
                           manifest_pin=(registry.version, registry.digest, 1, "test-1")), sign


def exchange(folder, stage, key):
    """The parent passes a temp path, phase and role key. Data travels through the mailbox."""
    case = unittest.TestCase()
    role = A if stage in ("send", "receive") else B
    box, sign = signed_client(folder, role, key)
    note = folder / "origin.json"
    saved = folder / "destination.json"
    with case.assertRaises(PermissionError):
        box.pending(sign("read"), C, PLUGIN)
    if stage == "send":
        request = "q-" + secrets.token_hex(12)
        payload = "task-" + secrets.token_hex(16)
        expected = hashlib.sha256(payload.encode()).hexdigest()
        note.write_text(json.dumps([request, expected]), encoding="utf-8")
        envelope = sign("enqueue", recipient=B, message=request, payload_ref=payload)
        case.assertTrue(box.enqueue(envelope, request, A, B, PLUGIN, payload))
    elif stage in ("reply-and-stop", "recover"):
        (delivery,) = box.deliveries(sign("read"), B, PLUGIN)
        case.assertIsNone(delivery.in_reply_to)
        case.assertEqual(delivery.sender, A)
        request = delivery.message
        result = hashlib.sha256(delivery.payload_ref.encode()).hexdigest()
        checkpoint = [request, hashlib.sha256(delivery.challenge.encode()).hexdigest()]
        envelope = sign("reply", recipient=A, request=request, challenge=delivery.challenge,
                        message="r-" + request, payload_ref=result)
        inserted = box.reply(envelope, B, request, delivery.challenge, "r-" + request, result)
        if stage == "reply-and-stop":
            case.assertIs(inserted, True)
            saved.write_text(json.dumps(checkpoint), encoding="utf-8")
            os._exit(75)  # Response committed. No ACK, no normal process cleanup.
        case.assertEqual(json.loads(saved.read_text(encoding="utf-8")), checkpoint)
        case.assertIs(inserted, False)
        with case.assertRaises(PermissionError):
            box.reply(envelope, B, request, delivery.challenge, "r-" + request, result)
        fields = dict(message=request, payload_ref=delivery.payload_ref,
                      challenge=delivery.challenge, receipt="ack-" + request)
        for expected in (True, False):
            case.assertIs(box.acknowledge(sign("acknowledge", **fields), B, request,
                                          delivery.challenge, fields["receipt"]), expected)
        case.assertEqual(box.pending(sign("read"), B, PLUGIN), [])
    elif stage == "receive":
        request, expected = json.loads(note.read_text(encoding="utf-8"))
        (reply,) = box.deliveries(sign("read"), A, PLUGIN)
        case.assertEqual((reply.in_reply_to, reply.sender, reply.payload_ref), (request, B, expected))
        receipt = "ack-" + reply.message
        envelope = sign("acknowledge", message=reply.message, payload_ref=reply.payload_ref,
                        challenge=reply.challenge, receipt=receipt)
        case.assertTrue(box.acknowledge(envelope, A, reply.message, reply.challenge, receipt))
        case.assertEqual(box.pending(sign("read"), A, PLUGIN), [])
    else:
        raise ValueError("Unknown test phase")


class ReplyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.admin, self.key = fixture(self.folder, "admin")
        for subject in (A, B, C):
            self.admin.register(self.key, subject, "lab", "fixture-" + subject)
            self.admin.grant(self.key, subject, PLUGIN, True)
        self.a, self.ka = fixture(self.folder, A)
        self.b, self.kb = fixture(self.folder, B)

    def request(self, message="M"):
        self.a.enqueue(self.ka, message, A, B, PLUGIN, "reference")
        return next(r for r in self.b.deliveries(self.kb, B, PLUGIN) if r.message == message)

    def test_existing_pending_message_survives_upgrade(self):
        path = self.folder / "legacy.sqlite"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE learning35_mail (
                message TEXT PRIMARY KEY, sender TEXT NOT NULL, recipient TEXT NOT NULL,
                plugin TEXT NOT NULL, payload_ref TEXT NOT NULL, challenge TEXT NOT NULL UNIQUE,
                receipt TEXT UNIQUE)""")
            db.execute("INSERT INTO learning35_mail VALUES (?,?,?,?,?,?,NULL)",
                       ("M", A, B, PLUGIN, "legacy-ref", "old-challenge"))
        db.close()
        admin = LearningMailbox(path, self.admin.authorize, registry=self.admin.registry,
                                manifest_pin=self.admin._pin, adopt_unsealed=True)
        for actor in (A, B):
            admin.register(self.key, actor, "lab", "fixture-" + actor)
            admin.grant(self.key, actor, PLUGIN, True)
        receiver = LearningMailbox(path, self.b.authorize, registry=self.b.registry, manifest_pin=self.b._pin)
        (request,) = receiver.deliveries(self.kb, B, PLUGIN)
        self.assertEqual(request[:4], ("M", PLUGIN, "legacy-ref", "old-challenge"))
        self.assertIsNone(request.in_reply_to)
        self.assertTrue(receiver.reply(self.kb, B, "M", request.challenge, "R", "result"))

    def test_self_send_impersonation_and_wrong_challenge(self):
        with self.assertRaises(ValueError):
            self.a.enqueue(self.ka, "self", A, A, PLUGIN, "ref")
        req = self.request()
        other = self.request("M2")
        c, kc = fixture(self.folder, C)
        for box, key, actor, proof in ((self.a, self.ka, B, req.challenge), (c, kc, C, req.challenge),
                                       (self.b, self.kb, B, other.challenge)):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                box.reply(key, actor, "M", proof, "R", "value")
        self.assertEqual(self.a.pending(self.ka, A, PLUGIN), [])

    def test_no_reassignment_and_no_orphan_on_conflict(self):
        req = self.request()
        other = self.request("M2")
        args = (self.kb, B, "M", req.challenge)
        self.assertTrue(self.b.reply(*args, "R", "value"))
        self.assertFalse(self.b.reply(*args, "R", "value"))
        for mid, result in (("R", "changed"), ("R2", "value")):
            with self.assertRaises(ValueError):
                self.b.reply(*args, mid, result)
        with self.assertRaises(ValueError):
            self.b.reply(self.kb, B, "M2", other.challenge, "R", "value")
        with self.assertRaises(ValueError):
            self.b.enqueue(self.kb, "R", B, A, PLUGIN, "value")
        (reply,) = self.a.deliveries(self.ka, A, PLUGIN)
        self.assertEqual((reply.message, reply.in_reply_to, reply.payload_ref), ("R", "M", "value"))
        self.assertEqual([reply[:4]], self.a.pending(self.ka, A, PLUGIN))

    def test_pause_either_direction_and_preserve_receipts(self):
        req = self.request()
        args = (self.kb, B, "M", req.challenge, "R", "ref")
        for subject in (A, B):
            self.admin.grant(self.key, subject, PLUGIN, False)
            with self.assertRaises(PermissionError):
                self.b.reply(*args)
            self.admin.grant(self.key, subject, PLUGIN, True)
        self.assertTrue(self.b.reply(*args))
        self.assertTrue(self.b.acknowledge(self.kb, B, "M", req.challenge, "ack-M"))
        box, key = fixture(self.folder, B)
        self.assertFalse(box.reply(key, *args[1:]))
        self.assertEqual(box.pending(key, B, PLUGIN), [])

    def test_removed_or_blocked_role_cannot_read_or_receive_and_can_be_revoked(self):
        self.request()
        data = manifest()
        data["agents"][1].update(status="BLOCKED", runtime_binding=None)
        # Same version label is not sufficient: revised content must rotate.
        with self.assertRaises(PermissionError):
            fixture(self.folder, B, data)
        with self.assertRaises(PermissionError):
            LearningMailbox(self.folder / "mail.sqlite", lambda **_: True)
        with self.assertRaises(PermissionError):
            fixture(self.folder, "admin", data, generation=2, rotate_from=self.admin._pin)
        admin, admin_key = fixture(self.folder, "admin", data, generation=2, epoch="test-2",
                                   rotate_from=self.admin._pin)
        with self.assertRaises(PermissionError):
            self.b.pending(self.kb, B, PLUGIN)
        with self.assertRaises(PermissionError):
            fixture(self.folder, B)
        with self.assertRaises(PermissionError):
            fixture(self.folder, "admin", generation=1, epoch="test-3", rotate_from=admin._pin)
        receiver, key = fixture(self.folder, B, data, generation=2, epoch="test-2")
        with self.assertRaises(PermissionError):
            receiver.pending(key, B, PLUGIN)
        admin.grant(admin_key, B, PLUGIN, False)
        sender, sender_key = fixture(self.folder, A, data, generation=2, epoch="test-2")
        self.assertEqual(sender.pending(sender_key, A, PLUGIN), [])
        with sqlite3.connect(self.folder / "mail.sqlite") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM learning35_grants").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM learning35_mail").fetchone(), (1,))

    def test_rotation_does_not_revive_pending_mail_from_removed_sender(self):
        req = self.request()
        data = manifest()
        data["agents"].pop(0)
        admin, key = fixture(self.folder, "admin", data, generation=2, epoch="test-2",
                             rotate_from=self.admin._pin)
        admin.grant(key, B, PLUGIN, True)
        box, receiver_key = fixture(self.folder, B, data, generation=2, epoch="test-2")
        self.assertEqual(box.pending(receiver_key, B, PLUGIN), [])
        with self.assertRaises(PermissionError):
            box.acknowledge(receiver_key, B, req.message, req.challenge, "ack-retired")

    def test_unsealed_policy_requires_explicit_adoption(self):
        old = self.folder / "unsealed.sqlite"
        with sqlite3.connect(old) as db:
            db.execute("CREATE TABLE learning35_grants (subject TEXT, plugin TEXT, PRIMARY KEY(subject, plugin))")
            db.execute("INSERT INTO learning35_grants VALUES (?,?)", (A, PLUGIN))
        with self.assertRaises(PermissionError):
            LearningMailbox(old, self.admin.authorize)
        with self.assertRaises(PermissionError):
            LearningMailbox(old, self.admin.authorize, registry=self.admin.registry, manifest_pin=self.admin._pin)
        LearningMailbox(old, self.admin.authorize, registry=self.admin.registry, manifest_pin=self.admin._pin,
                        adopt_unsealed=True)
        with sqlite3.connect(old) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM learning35_grants").fetchone(), (0,))

    def test_concurrent_replies_create_exactly_one_message(self):
        req = self.request()

        def respond(i):
            try:
                return self.b.reply(self.kb, B, "M", req.challenge, "R" + str(i), "result")
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(1, sum(pool.map(respond, range(8))))
        self.assertEqual(1, len(self.a.pending(self.ka, A, PLUGIN)))

    def test_envelope_is_bound_to_manifest_and_consumed_after_reopen(self):
        key = secrets.token_bytes(32)
        box, sign = signed_client(self.folder, A, key)
        envelope = sign("read")
        for field in ("version", "runtime_binding", "memory_ref"):
            data = manifest()
            if field == "version":
                data["version"] = "fixture-2"
            else:
                data["agents"][0][field] = "replacement"
            with self.subTest(field=field), self.assertRaises(PermissionError):
                signed_client(self.folder, A, key, data)
        self.assertEqual(box.pending(envelope, A, PLUGIN), [])
        reopened, _ = signed_client(self.folder, A, key)
        with self.assertRaises(PermissionError):
            reopened.pending(envelope, A, PLUGIN)

    def test_epoch_aba_denied_and_stale_generation_cannot_authorize(self):
        key = secrets.token_bytes(32)
        a, sign = signed_client(self.folder, A, key)
        unspent = sign("read")
        admin, _ = fixture(self.folder, "admin", generation=2, epoch="test-2",
                           rotate_from=self.admin._pin)
        with self.assertRaises(PermissionError):
            fixture(self.folder, "admin", generation=3, epoch="test-1", rotate_from=admin._pin)
        with self.assertRaises(PermissionError):
            a.pending(unspent, A, PLUGIN)
        registry = admin.registry
        runtime = "binding-" + A
        principal = "fixture-" + A
        authority = LabAuthority({A: key}, {A: {("read", A, "lab", principal, PLUGIN, runtime)}},
                                 audience="lab-p0", epoch="test-2")
        box = LearningMailbox(self.folder / "mail.sqlite", authority, registry=registry,
                              manifest_pin=admin._pin)
        base = dict(action="read", subject=A, authority="lab", principal=principal,
                    plugin=PLUGIN, **registry.context("read", A, plugin=PLUGIN))
        for generation in (1, 2):
            proof = sign_lab(key, kid=A, runtime=runtime, audience="lab-p0", epoch="test-2",
                             kind="mailbox", claims=dict(base, manifest_generation=generation))
            if generation == 1:
                with self.assertRaises(PermissionError):
                    box.pending(proof, A, PLUGIN)
            else:
                self.assertEqual(box.pending(proof, A, PLUGIN), [])

    def test_subject_runtime_must_match_the_inventory(self):
        key = secrets.token_bytes(32)
        registry = ColonyRegistry(manifest(), inventory_path=INVENTORY)
        scopes = {("read", A, "lab", "fixture-" + A, PLUGIN, "other-runtime")}
        authority = LabAuthority({A: key}, {A: scopes}, audience="lab-p0", epoch="test-1")
        box = LearningMailbox(self.folder / "mail.sqlite", authority, registry=registry,
                              manifest_pin=(registry.version, registry.digest, 1, "test-1"))
        context = registry.context("read", A, plugin=PLUGIN)
        claims = dict(action="read", subject=A, authority="lab", principal="fixture-" + A,
                      plugin=PLUGIN, manifest_generation=1, **context)
        envelope = sign_lab(key, kid=A, runtime="other-runtime", audience="lab-p0", epoch="test-1",
                            kind="mailbox", claims=claims)
        with self.assertRaises(PermissionError):
            box.pending(envelope, A, PLUGIN)

    def test_round_trip_after_interruption_before_ack(self):
        context = multiprocessing.get_context("spawn")
        keys = {role: secrets.token_bytes(32) for role in (A, B)}
        for phase in ("send", "reply-and-stop", "recover", "receive"):
            role = A if phase in ("send", "receive") else B
            proc = context.Process(target=exchange, args=(self.folder, phase, keys[role]))
            proc.start()
            try:
                proc.join(15)
                self.assertEqual(proc.exitcode, 75 if phase == "reply-and-stop" else 0, phase)
            finally:
                if proc.is_alive():
                    proc.kill()
                    proc.join(5)
                proc.close()
            if phase == "reply-and-stop":
                self.admin.grant(self.key, B, PLUGIN, False)
                self.assertEqual(self.b.pending(self.kb, B, PLUGIN), [])
                self.admin.grant(self.key, B, PLUGIN, True)


if __name__ == "__main__":
    unittest.main()
