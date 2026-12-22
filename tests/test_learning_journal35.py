from core.learning_journal35 import LearningJournal, STAGES
from datetime import datetime, timezone
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = self.temp.name + "/lab.sqlite3"
        self.j = LearningJournal(self.path, lambda **k: True, retention_delay=10800)
        self.key = dict(recipient="member", runtime="runner", lesson="L1", version=1)

    def record(self, stage="delivery", issuer="authority", evidence="R1", event_time=None, **key):
        event_time = event_time or datetime(2025, 1, 1, STAGES.index(stage) * 2, tzinfo=timezone.utc)
        return self.j.record(event_time=event_time, **(self.key | key), stage=stage, issuer=issuer, evidence=evidence)

    def test_restart_and_duplicate(self):
        self.assertTrue(self.record())
        self.j = LearningJournal(self.path, lambda **k: self.fail("reverified duplicate"))
        self.assertFalse(self.record())
        self.assertEqual(["delivery"], list(self.j.receipts("member", "L1", 1)))

    def test_conflicting_payload(self):
        self.record()
        with self.assertRaises(ValueError):
            self.record(evidence="R2")

    def test_receipt_reuse(self):
        self.record()
        with self.assertRaises(ValueError):
            self.record(recipient="other", issuer="different")

    def test_sequence_and_independent_review(self):
        with self.assertRaises(ValueError):
            self.record("practice")
        for i, stage in enumerate(STAGES[:-1]):
            self.assertTrue(self.record(stage, evidence=f"step{i}", runtime="later" if stage == "retention" else "runner"))
        with self.assertRaises(ValueError):
            self.record("review", "member")
        with self.assertRaises(ValueError):
            self.record("review", runtime="later")
        self.assertTrue(self.record("review", runtime="auditor"))
        self.assertEqual(list(STAGES), list(self.j.receipts("member", "L1", 1)))

    def test_retention_requires_fresh_runtime_and_same_recipient(self):
        self.record()
        self.record("comprehension", evidence="C")
        self.record("practice", evidence="P")
        with self.assertRaises(ValueError):
            self.record("retention", evidence="T")
        with self.assertRaises(ValueError):
            self.record("retention", evidence="T", runtime="fresh", recipient="another")
        with self.assertRaises(ValueError):
            self.record("retention", evidence="T", runtime="fresh", event_time=datetime(2025, 1, 1, 4, tzinfo=timezone.utc))
        self.assertTrue(self.record("retention", evidence="T", runtime="fresh"))
        self.assertEqual("fresh", self.j.receipts("member", "L1", 1)["retention"][0])

    def test_coverage_separates_members_and_versions_without_receipt_details(self):
        self.record()
        self.record("comprehension", evidence="R-comprehension")
        self.record(lesson="L1", version=2, evidence="R-v2")
        self.record(recipient="other", evidence="R-other")
        self.assertEqual(
            {("L1", 1): ("delivery", "comprehension"), ("L1", 2): ("delivery",)},
            self.j.coverage("member"),
        )
        self.assertEqual({}, self.j.coverage("unseen"))
        with self.assertRaises(ValueError):
            self.j.coverage("bad recipient")

    def test_invalid_read(self):
        with self.assertRaises(ValueError):
            self.j.receipts("member", "L1", True)
        with self.assertRaises(ValueError):
            self.j.receipts("member name", "L1", 1)

    def test_unverified(self):
        self.j = LearningJournal(self.path, lambda **k: 1)
        with self.assertRaises(ValueError):
            self.record()
        self.assertEqual({}, self.j.receipts("member", "L1", 1))

    def test_version_change(self):
        self.record()
        self.assertEqual({}, self.j.receipts("member", "L1", 2))
        with self.assertRaises(ValueError):
            self.record(version=True)

    def test_concurrent_duplicate(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(1, sum(pool.map(lambda _: self.record(), range(20))))

if __name__ == "__main__":
    unittest.main(verbosity=2)
