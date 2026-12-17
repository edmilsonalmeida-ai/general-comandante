from contextlib import ExitStack
import tempfile
import unittest
from pathlib import Path
from general_executor.budget import Budget

class BudgetTests(unittest.TestCase):
    def test_persistence_and_limit(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as cleanup:
            p=Path(d)/"ledger.db"
            a=Budget(p)
            cleanup.callback(a.db.close)
            a.reserve("first",1500000)
            b=Budget(p)
            cleanup.callback(b.db.close)
            with self.assertRaises(ValueError):
                b.reserve("second",600000)
            a.settle("first",1000000,"receipt")
            b.reserve("second",1000000)
            with self.assertRaises(ValueError):
                a.reserve("third",1)
    def test_duplicate_and_invalid_receipt(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as cleanup:
            a=Budget(Path(d)/"ledger.db")
            cleanup.callback(a.db.close)
            a.reserve("x",2000000)
            with self.assertRaises(ValueError):
                a.settle("x",2000001,"receipt")
            with self.assertRaises(ValueError):
                a.reserve("y",1)
            a.settle("x",1,"receipt")
            with self.assertRaises(Exception):
                a.reserve("x",1)
            with self.assertRaises(ValueError):
                a.reserve("z",0)

if __name__=="__main__":
    unittest.main()
