import sqlite3
import tempfile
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

    def test_verify_receipt_is_bound_to_evidence_and_interval(self):
        data = b"synthetic receipts only"
        self.assertEqual(self.c.record_verified("demo", "r1", 1, 4, data), sha256(data).hexdigest())
        self.c.record_verified("demo", "r1", 1, 4, data)
        resumed = Checkpoint(self.path)
        self.assertTrue(resumed.verify_receipt("demo", "r1", 1, 4, data))
        self.assertFalse(resumed.verify_receipt("demo", "r1", 1, 4, data+b"!"))
        self.assertFalse(resumed.verify_receipt("demo", "r1", 1, 5, data))
        self.assertFalse(resumed.verify_receipt("other", "r1", 1, 4, data))
        with self.assertRaises(ValueError):
            resumed.record_verified("demo", "r1", 1, 4, data+b"!")
        self.assertEqual(resumed.covered("demo"), 4)

    def test_legacy_schema_migration_never_upgrades_old_receipts_silently(self):
        path = str(Path(self.tmp.name)/"legacy.sqlite")
        db = sqlite3.connect(path)
        with db:
            db.execute("CREATE TABLE receipts (doc TEXT, receipt TEXT, first INTEGER, last INTEGER, PRIMARY KEY(doc,receipt))")
            db.execute("INSERT INTO receipts VALUES (?,?,?,?)", ("demo", "old", 1, 4))
        db.close()
        migrated = Checkpoint(path)
        self.assertEqual(migrated.covered("demo"), 4)
        self.assertFalse(migrated.verify_receipt("demo", "old", 1, 4, b"legacy"))
        with self.assertRaises(ValueError):
            migrated.record_verified("demo", "old", 1, 4, b"legacy")
        migrated.record_verified("demo", "new", 5, 8, b"new")
        self.assertTrue(Checkpoint(path).verify_receipt("demo", "new", 5, 8, b"new"))

if __name__=="__main__":
    unittest.main()
