"""Synthetic tests of the cycle-1 API, including the four scenarios from the archive."""

import hashlib
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from core.learning_journal35 import LearningJournal
from core.micelio_ledger import MicelioLedger, Receipt, STAGES


def proof(key, hours=0, runtime="run1", issuer="lab"):
    when = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hours)
    return Receipt(runtime, issuer, key, when)


class TestMicelioLedger(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "lab.sqlite"
        self.verify = Mock(return_value=True)
        self.m = MicelioLedger(self.path, self.verify, retention_delay=86400)
        self.key = ("ENG-CODE", "L-ISO-001", 1)

    def deliver(self, payload="isolamento", **changes):
        args = dict(source_ref="lab/source", receipt=proof("d"))
        return self.m.deliver(*self.key, payload, **(args | changes))

    def assess(self, score=100, critical=True, answers="synthetic-answer"):
        return self.m.assess(*self.key, "q1", score, critical, answers, receipt=proof("a", 1))

    def practice(self, lesson="L-ISO-001"):
        return self.m.practice("ENG-CODE", "M1", "github", "synthetic-result", lesson,
                               version="1.0", receipt=proof("p", 2))

    def retain(self, assessment="q2", hours=25, runtime="run2"):
        return self.m.assess(*self.key, assessment, 90, True, "second-answer", retention=True,
                             receipt=proof("t", hours, runtime))

    def review(self, issuer="council", runtime="audit", verdict="PASS"):
        return self.m.review(*self.key, verdict, "synthetic-notes",
                             receipt=proof("r", 26, runtime, issuer))

    def test_deliver_idempotent(self):
        first = self.deliver()
        self.assertIs(LearningJournal, MicelioLedger)
        self.assertEqual(first, self.deliver())
        self.assertEqual(first, hashlib.sha256(b"isolamento").hexdigest())
        self.assertEqual(self.m.coverage("ENG-CODE"), {("L-ISO-001", 1): ("delivery",)})
        self.verify.assert_called_once()
        self.assertEqual(self.verify.call_args.kwargs["details"],
                         {"payload_hash": first, "source_ref": "lab/source"})

    def test_assess_requires_delivery(self):
        with self.assertRaises(ValueError):
            self.assess()
        self.verify.assert_not_called()

    def test_assess_after_delivery(self):
        self.deliver()
        digest = self.assess(80)
        row = self.m.details(*self.key)["comprehension"]
        self.assertEqual((row["assessment_id"], row["score"], row["critical_pass"],
                          row["answers_hash"]), ("q1", 80, True, digest))

    def test_practice_and_independent_review(self):
        self.deliver()
        self.assess()
        self.practice()
        with self.assertRaises(ValueError):
            self.review()
        self.retain()
        for issuer, runtime in [("ENG-CODE", "audit"), ("council", "run2"),
                                ("run1", "audit"), ("lab", "audit"), ("council", "ENG-CODE")]:
            with self.subTest(issuer=issuer, runtime=runtime), self.assertRaises(ValueError):
                self.review(issuer, runtime)
        with self.assertRaises(ValueError):
            self.review(verdict="BLOCKED")
        self.review()
        reopened = LearningJournal(self.path, self.verify, retention_delay=86400)
        self.assertEqual(tuple(reopened.receipts(*self.key)), STAGES)
        self.assertEqual(reopened.details(*self.key)["review"]["verdict"], "PASS")
        self.assertEqual(reopened.coverage("ENG-CODE"), {("L-ISO-001", 1): STAGES})
        for raw in (b"isolamento", b"synthetic-answer", b"synthetic-result", b"synthetic-notes"):
            self.assertNotIn(raw, self.path.read_bytes())

    def test_conflict_cannot_return_an_unstored_hash(self):
        original = self.deliver()
        with self.assertRaises(ValueError):
            self.deliver("different")
        with self.assertRaises(ValueError):
            self.deliver(source_ref="other")
        self.assess()
        with self.assertRaises(ValueError):
            self.assess(score=95)
        with self.assertRaises(ValueError):
            self.assess(answers="different")
        self.assertEqual(self.m.details(*self.key)["delivery"]["payload_hash"], original)
        self.assertEqual(self.m.details(*self.key)["comprehension"]["score"], 100)

    def test_critical_failure_and_bad_score_block_progress(self):
        self.deliver()
        for score, flag in [(79, True), (101, True), (100, False), (100, 1),
                            (100, "false"), (float("nan"), True), (True, True)]:
            with self.subTest(score=score, flag=flag), self.assertRaises(ValueError):
                self.assess(score, flag)
        with self.assertRaises(ValueError):
            self.assess(answers="  ")
        with self.assertRaises(ValueError):
            self.practice()
        self.assess()
        with self.assertRaises(ValueError):
            self.practice("L-OTHER")
        self.practice()

    def test_retention_requires_new_assessment_session_and_elapsed_time(self):
        self.deliver()
        self.assess()
        self.practice()
        with self.assertRaises(ValueError):
            self.retain(assessment="q1")
        with self.assertRaises(ValueError):
            self.retain(hours=24)
        with self.assertRaises(ValueError):
            self.retain(runtime="run1")
        self.retain()

    def test_external_proof_is_required_and_cannot_bypass_details(self):
        with self.assertRaises(TypeError):
            MicelioLedger(self.path, None)
        self.verify.return_value = False
        with self.assertRaises(ValueError):
            self.deliver()
        self.assertEqual({}, self.m.coverage("ENG-CODE"))
        self.verify.return_value = True
        self.deliver()
        with self.assertRaises(ValueError):
            self.m.record(recipient="ENG-CODE", runtime="run1", lesson="L-ISO-001", version=1,
                          stage="comprehension", issuer="lab", evidence="a", event_time=proof("a", 1).event_time)

    def test_mission_cannot_be_counted_twice_across_versions(self):
        self.deliver()
        self.assess()
        self.practice()
        self.m.deliver("ENG-CODE", "L-ISO-001", 2, "changed", source_ref="lab/v2", receipt=proof("d2"))
        self.m.assess("ENG-CODE", "L-ISO-001", 2, "q3", 90, True, "new", receipt=proof("a2", 1))
        with self.assertRaises(ValueError):
            self.m.practice("ENG-CODE", "M1", "github", "other", "L-ISO-001",
                            version=2, receipt=proof("p2", 2))
        with self.assertRaises(ValueError):
            self.m.deliver("ENG-CODE", "L-ISO-001", "1.1", "b", source_ref="s", receipt=proof("d3"))

    def test_concurrent_conflicting_contents_have_one_winner(self):
        def write(payload):
            try:
                return self.deliver(payload)
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(write, ["one", "two"] * 5))
        self.assertEqual(5, results.count(None))
        self.assertEqual({self.m.details(*self.key)["delivery"]["payload_hash"]},
                         set(results) - {None})

    def test_reopen_original_pr_schema_preserves_prior_receipts(self):
        old = self.path.with_name("old.db")
        with sqlite3.connect(old) as db:
            db.execute("""CREATE TABLE learning35_verified_events (
                recipient TEXT, runtime TEXT, lesson TEXT, version INTEGER, stage TEXT, issuer TEXT,
                evidence TEXT UNIQUE, event_time TEXT, observed TEXT,
                PRIMARY KEY (recipient, lesson, version, stage))""")
            db.execute("""INSERT INTO learning35_verified_events VALUES
                ('ENG-CODE','run1','L-ISO-001',1,'delivery','lab','old','2025-01-01','2025-01-02')""")
        db.close()
        migrated = MicelioLedger(old, self.verify)
        self.assertEqual("old", migrated.receipts(*self.key)["delivery"][2])
        self.assertEqual({"delivery": {}}, migrated.details(*self.key))
        self.verify.assert_not_called()

    def test_original_unverified_ledger_is_never_imported(self):
        path = self.path.with_name("unverified.db")
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE deliveries (agent_id TEXT)")
        db.close()
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "revalidation"):
            MicelioLedger(path, self.verify)
        self.assertEqual(before, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
