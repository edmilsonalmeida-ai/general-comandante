import tempfile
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

if __name__=="__main__":
    unittest.main()
