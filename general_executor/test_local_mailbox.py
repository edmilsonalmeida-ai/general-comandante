import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from general_executor.local_mailbox import Mailbox
from general_executor.shared_request import validate


class MailboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'general.db'
        self.box = Mailbox(self.path)
        self.req = {'id':'GENERAL-LOCAL-L4-001','origin':'general','operation':'synthetic_roundtrip','scope':'LAB'}
        self.digest = validate(self.req)

    def test_no_execution_without_approval(self):
        self.assertEqual(self.box.submit(self.req), 'PENDING_APPROVAL')
        self.assertIsNone(self.box.step())
        with self.assertRaises(ValueError):
            self.box.approve(self.req['id'], 'wrong')
        self.assertIsNone(self.box.step())

    def test_roundtrip_restart_idempotent(self):
        self.box.submit(self.req)
        self.box.approve(self.req['id'], self.digest)
        restored = Mailbox(self.path)
        receipt = restored.step()
        self.assertEqual(receipt['provider_calls'], 0)
        self.assertFalse(receipt['agent_homologation'])
        self.assertEqual(self.box.status(self.req['id'])['receipt'], receipt)
        self.assertEqual(restored.submit(self.req), 'COMPLETED')
        self.assertIsNone(restored.step())

    def test_concurrent_workers(self):
        self.box.submit(self.req)
        self.box.approve(self.req['id'], self.digest)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: Mailbox(self.path).step(), range(8)))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_reject_cross_domain_and_commands(self):
        for change in ({'origin':'coordia'}, {'operation':'deepseek'}, {'command':'whoami'}, {'scope':'REAL'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.box.submit(dict(self.req, **change))

    def test_approval_cannot_repeat(self):
        self.box.submit(self.req)
        self.box.approve(self.req['id'], self.digest)
        with self.assertRaises(ValueError):
            self.box.approve(self.req['id'], self.digest)

    def test_separate_database(self):
        self.box.submit(self.req)
        other = Mailbox(Path(self.tmp.name) / 'other.db')
        self.assertIsNone(other.status(self.req['id']))
        self.assertIsNone(other.step())
