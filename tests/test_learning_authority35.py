import multiprocessing
import tempfile
import unittest
from datetime import datetime, timezone
from secrets import token_bytes

from core.learning_authority35 import LabAuthority, sign_lab
from core.learning_mailbox35 import LearningMailbox
from core.micelio_ledger import LearningJournal

NOW = 1797933600
def clock():
    return NOW

def child_read(path, own_key, out):
    action = dict(action="read", subject="reader", authority="host", principal="reader-os",
                  plugin="github-read")
    scope = {("read", "reader", "host", "reader-os", "github-read", "runtime-reader")}
    host = LabAuthority({"reader": own_key}, {"reader": scope}, audience='lab-a', epoch='boot-1', clock=clock)
    envelope = sign_lab(own_key, kid="reader", runtime="runtime-reader", audience="lab-a", epoch="boot-1", kind="mailbox",
                        claims=action, now=NOW)
    answer = LearningMailbox(path, host).pending(envelope, "reader", "github-read")
    out.put(answer)


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = d.name + "/private.sqlite"
        self.root, self.reader = token_bytes(32), token_bytes(32)
        scopes = {
            "root": {("register", a, "host", p, None, "runtime-admin")
                     for a,p in (("sender", "sender-os"), ("reader", "reader-os"))}
            | {("grant", "reader", "host", "reader-os", "github-read", "runtime-admin"),
               ("revoke", "reader", "host", "reader-os", "github-read", "runtime-admin"),
               ("enqueue", "sender", "host", "sender-os", "github-read", "runtime-admin"),
               ("receipt", "reader", "local", "owner", "delivery", "runtime-reader")},
            "reader": {("read", "reader", "host", "reader-os", "github-read", "runtime-reader"),
                       ("acknowledge", "reader", "host", "reader-os", "github-read", "runtime-reader")}
        }
        self.authority = LabAuthority({"root":self.root, "reader":self.reader}, scopes, audience='lab-a', epoch='boot-1', clock=clock)
        self.m = LearningMailbox(self.path, self.authority)
        for a in ("sender", "reader"):
            self.m.register(self.sign("register", a), a, "host", a+"-os")
        self.m.grant(self.sign("grant", "reader", plugin="github-read"), "reader", "github-read", True)
        envelope = self.sign("enqueue", "sender", plugin="github-read", recipient="reader",
                             payload_ref="synthetic-reference", message="A1")
        self.m.enqueue(envelope, "A1", "sender", "reader", "github-read", "synthetic-reference")

    def sign(self, action, subject, **scope):
        reader = action in ("read", "acknowledge")
        return sign_lab(self.reader if reader else self.root,
                        kid="reader" if reader else "root",
                        runtime="runtime-reader" if reader else "runtime-admin",
                        audience="lab-a", epoch="boot-1", kind="mailbox", now=NOW, claims=dict(action=action, subject=subject,
                        authority="host", principal=subject+"-os", **scope))

    def test_process_continuity_and_replay_after_reopen(self):
        ctx = multiprocessing.get_context("spawn")
        out = ctx.Queue()
        self.addCleanup(out.close)
        child = ctx.Process(target=child_read, args=(self.path, self.reader, out))
        child.start()
        child.join(5)
        if child.is_alive():
            child.terminate()
            child.join(2)
            self.fail("Child timed out")
        self.assertEqual(0, child.exitcode)
        challenge = out.get(timeout=2)[0][3]
        ack = self.sign("acknowledge", "reader", plugin="github-read", message="A1",
                        payload_ref="synthetic-reference", challenge=challenge, receipt="R1")
        m = LearningMailbox(self.path, self.authority)
        self.assertTrue(m.acknowledge(ack, "reader", "A1", challenge, "R1"))
        with self.assertRaises(PermissionError):
            LearningMailbox(self.path, self.authority).acknowledge(ack, "reader", "A1", challenge, "R1")

    def test_false_scope_expiry_and_revocation(self):
        cmd = self.sign("read", "reader", plugin="github-read")
        with self.assertRaises(PermissionError):
            self.m.pending(cmd, "sender", "github-read")
        with self.assertRaises(PermissionError):
            self.m.pending((cmd[0], token_bytes(32)), "reader", "github-read")
        self.authority.clock = lambda: NOW+120
        with self.assertRaises(PermissionError):
            self.m.pending(cmd, "reader", "github-read")
        self.authority.clock = clock
        self.m.grant(self.sign("revoke", "reader", plugin="github-read"), "reader", "github-read", False)
        self.assertEqual([], self.m.pending(cmd, "reader", "github-read"))

    def test_cross_install_and_epoch_replay_rejected(self):
        envelope = self.sign("read", "reader", plugin="github-read")
        for audience, epoch in (("lab-b", "boot-1"), ("lab-a", "boot-2")):
            host = LabAuthority(self.authority.keys, self.authority.scopes,
                                audience=audience, epoch=epoch, clock=clock)
            with self.assertRaises(PermissionError):
                LearningMailbox(self.path, host).pending(envelope, "reader", "github-read")

    def test_signed_receipt_tampering(self):
        when = datetime.fromtimestamp(NOW-5, timezone.utc)
        claims = dict(recipient="reader", runtime="runtime-reader", lesson="L1", version=1,
                      stage="delivery", issuer="owner", evidence="audit:R1", event_time=when.isoformat(),
                      details={})
        envelope = sign_lab(self.root, kid="root", runtime="runtime-reader", audience="lab-a", epoch="boot-1", kind="receipt",
                            claims=claims, now=NOW)
        ledger = LearningJournal(self.path, self.authority.receipt_verifier({"audit:R1":envelope}.get))
        kwargs = {k:v for k,v in claims.items() if k not in ("details","event_time")}
        with self.assertRaises(ValueError):
            ledger.record(**(kwargs | {"lesson":"changed"}), event_time=when)
        self.assertTrue(ledger.record(**kwargs,event_time=when))


if __name__ == "__main__":
    unittest.main(verbosity=2)
