import unittest
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from core.colony_postgres_broker import canonical
from core.colony_lifecycle_reconcile35 import reconcile_session


class LifecycleReconciliation(unittest.TestCase):
    def setUp(self):
        self.query = dict(actor="general", generation=3, session=str(uuid4()),
                          action="open", request_sha256="a"*64)
        self.row = dict(receipt_id=str(uuid4()), agent_id=self.query["actor"],
                        generation=3, session_id=self.query["session"], action="open",
                        subject=self.query["session"], request_sha256="a"*64,
                        result_sha256=sha256(canonical(self.query["session"])).hexdigest(),
                        repeated=False, recorded_at=datetime.now(timezone.utc).isoformat())

    def lookup(self, *rows):
        return reconcile_session(list(rows), **self.query)

    def test_committed_open_response_lost(self):
        self.assertEqual(self.lookup(self.row), self.row)
        self.assertIsNot(self.lookup(self.row), self.row)

    def test_committed_close_response_lost(self):
        self.query["action"] = self.row["action"] = "close"
        self.assertEqual(self.lookup(self.row), self.row)

    def test_omission_or_different_request_is_unknown(self):
        self.assertIsNone(self.lookup())
        self.assertIsNone(self.lookup(dict(self.row, request_sha256="b"*64)))

    def test_denies_mismatch(self):
        for mutation in [dict(agent_id="micelio"), dict(generation=2), dict(action="close"),
                         dict(repeated=True), dict(subject=str(uuid4())),
                         dict(result_sha256="b"*64), dict(session_id=str(uuid4())),
                         dict(recorded_at="2026-12-22")]:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.lookup(dict(self.row, **mutation))

    def test_denies_duplicate_effect_claim(self):
        with self.assertRaises(ValueError):
            self.lookup(self.row, dict(self.row, receipt_id=str(uuid4())))
