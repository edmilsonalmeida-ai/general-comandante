import multiprocessing
import unittest
from tempfile import TemporaryDirectory
from secrets import token_urlsafe

from core.learning_mailbox35 import LearningMailbox


def authorizer(admin, sender, worker):
    def allow(session, *, action, subject, authority, principal, **scope):
        if authority != "fixture-local":
            return False
        if action in ("register", "grant", "revoke"):
            return session == admin
        if action == "enqueue":
            return subject == "sender" and principal == "sender-principal" and session == sender
        return subject == "worker" and principal == "worker-principal" and session == worker
    return allow


def worker_process(path, proofs, out, ack):
    m = LearningMailbox(path, authorizer(*proofs))
    rows = m.pending(proofs[2], "worker")
    if ack:
        message, _, _, challenge = rows[0]
        out.put(m.acknowledge(proofs[2], "worker", message, challenge, "fixture:receipt"))
    else:
        out.put(rows)


class MailboxTests(unittest.TestCase):
    def setUp(self):
        space = TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.path = space.name + "/mail.sqlite"
        self.proofs = tuple(token_urlsafe(24) for _ in range(3))
        self.admin, self.sender, self.worker = self.proofs
        self.m = LearningMailbox(self.path, authorizer(*self.proofs))
        self.m.register(self.admin, "sender", "fixture-local", "sender-principal")
        self.m.register(self.admin, "worker", "fixture-local", "worker-principal")

    def test_authenticated_binding(self):
        with self.assertRaises(PermissionError):
            self.m.register(self.worker, "rogue", "fixture-local", "rogue-principal")
        with self.assertRaises(PermissionError):
            self.m.register(self.admin, "alias", "fixture-local", "worker-principal")
        with self.assertRaises(PermissionError):
            self.m.register(self.admin, "worker", "fixture-local", "new-principal")

    def enqueue(self, message="M1", payload="reference"):
        return self.m.enqueue(self.sender, message, "sender", "worker", "github-read", payload)

    def test_plugin_revocation_and_recovery(self):
        with self.assertRaises(PermissionError):
            self.enqueue()
        self.m.grant(self.admin, "worker", "github-read", True)
        self.assertTrue(self.enqueue())
        self.assertFalse(self.enqueue())
        with self.assertRaises(ValueError):
            self.enqueue(payload="different")
        challenge = self.m.pending(self.worker, "worker")[0][3]
        self.m.grant(self.admin, "worker", "github-read", False)
        self.assertEqual([], self.m.pending(self.worker, "worker"))
        with self.assertRaises(PermissionError):
            self.m.acknowledge(self.worker, "worker", "M1", challenge, "R1")
        self.m.grant(self.admin, "worker", "github-read", True)
        self.assertEqual(challenge, self.m.pending(self.worker, "worker")[0][3])

    def test_cross_process_read_then_acknowledge(self):
        self.m.grant(self.admin, "worker", "github-read", True)
        self.enqueue()
        # Independent processes each get a newly issued ephemeral LAB credential.
        ctx = multiprocessing.get_context("fork")
        out = ctx.Queue()
        self.addCleanup(out.close)
        for ack in (False, True):
            proofs = self.admin, self.sender, token_urlsafe(24)
            proc = ctx.Process(target=worker_process, args=(self.path, proofs, out, ack))
            proc.start()
            proc.join(5)
            if proc.is_alive():
                proc.terminate()
                proc.join(2)
                self.fail("Mailbox process timed out")
            self.assertEqual(0, proc.exitcode)
            result = out.get(timeout=2)
            if not ack:
                challenge = result[0][3]
            else:
                self.assertIs(result, True)
        self.assertEqual([], self.m.pending(self.worker, "worker"))
        self.assertFalse(self.m.acknowledge(self.worker, "worker", "M1", challenge, "fixture:receipt"))
        with self.assertRaises(ValueError):
            self.m.acknowledge(self.worker, "worker", "M1", challenge, "different")
        with self.assertRaises(PermissionError):
            self.m.pending(self.sender, "worker")

    def test_wrong_challenge_and_reused_receipt(self):
        self.m.grant(self.admin, "worker", "github-read", True)
        self.enqueue()
        self.enqueue("M2")
        m1, m2 = self.m.pending(self.worker, "worker")
        with self.assertRaises(PermissionError):
            self.m.acknowledge(self.worker, "worker", "M1", m2[3], "R1")
        self.assertTrue(self.m.acknowledge(self.worker, "worker", "M1", m1[3], "R1"))
        with self.assertRaises(ValueError):
            self.m.acknowledge(self.worker, "worker", "M2", m2[3], "R1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
