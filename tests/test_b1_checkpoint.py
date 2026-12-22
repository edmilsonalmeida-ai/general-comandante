import tempfile
import sqlite3
from contextlib import closing
from hashlib import sha256
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from core.b1_checkpoint import Checkpoint

class TestCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/"b1.sqlite")
        self.c=Checkpoint(self.path)
    def test_regression(self):
        self.c.record("A036","full",1,277)
        self.c.record("A036","old",1,141)
        self.assertEqual(self.c.covered("A036"),277)
    def test_duplicate(self):
        self.c.record("A036","a",82,120)
        self.c.record("A036","a",82,120)
        self.c.record("A036","b",100,141)
        self.assertEqual(self.c.covered("A036"),60)
    def test_concurrency(self):
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda x:self.c.record("A036",str(x),x,x+49),[1,51]))
        self.assertEqual(self.c.covered("A036"),100)
    def test_restart(self):
        self.c.record("A036","a",1,81)
        self.assertEqual(Checkpoint(self.path).pending("A036",277),[(82,277)])
    def test_conflict(self):
        self.c.record("A036","a",1,81)
        with self.assertRaises(ValueError):
            self.c.record("A036","a",1,141)
        self.assertEqual(self.c.covered("A036"),81)
    def test_missing_evidence(self):
        with self.assertRaises(ValueError):
            self.c.record("A036","",1,277)
        self.assertEqual(self.c.pending("A036",277),[(1,277)])

    def test_verified_bytes_and_interval_survive_reopen(self):
        payload = b"synthetic evidence"
        self.assertEqual(self.c.record_verified("demo", "proof", 1, 3, payload),
                         sha256(payload).hexdigest())
        c = Checkpoint(self.path)
        self.assertTrue(c.verify_receipt("demo", "proof", 1, 3, payload))
        self.assertFalse(c.verify_receipt("demo", "proof", 1, 3, payload+b"!"))
        self.assertFalse(c.verify_receipt("demo", "proof", 1, 4, payload))
        self.assertFalse(c.verify_receipt("different", "proof", 1, 3, payload))
        self.assertFalse(c.verify_receipt("demo", "proof", True, 3, payload))
        with self.assertRaises(ValueError):
            c.record_verified("demo", "proof", 1, 3, payload+b"!")
        self.assertEqual(c.pending("demo", 5), [(4,5)])

    def test_legacy_writer_keeps_insert_shape_and_never_promotes_unverified(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO receipts VALUES (?,?,?,?)", ("demo","legacy",1,3))
        c = Checkpoint(self.path)
        self.assertEqual(c.covered("demo"), 3)
        self.assertFalse(c.verify_receipt("demo", "legacy", 1, 3, b"legacy"))
        with self.assertRaises(ValueError):
            c.record_verified("demo", "legacy", 1, 3, b"legacy")
        c.record_verified("demo", "new", 4, 5, b"new")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO receipts VALUES (?,?,?,?)", ("demo","legacy2",6,6))
        self.assertEqual(c.covered("demo"), 6)
        self.assertTrue(c.verify_receipt("demo", "new", 4, 5, b"new"))

    def test_orphaned_hash_requires_reconciliation(self):
        self.c.record_verified("demo", "proof", 1, 3, b"only evidence")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM receipts WHERE doc='demo' AND receipt='proof'")
        self.assertFalse(self.c.verify_receipt("demo", "proof", 1, 3, b"only evidence"))
        with self.assertRaises(ValueError):
            self.c.record_verified("demo", "proof", 1, 3, b"only evidence")

if __name__=="__main__":
    unittest.main()
