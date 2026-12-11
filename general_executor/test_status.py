from contextlib import ExitStack
import tempfile
import unittest
from pathlib import Path
from general_executor.budget import Budget
from general_executor.status import status

class StatusTests(unittest.TestCase):
    def test_status(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as cleanup:
            p=Path(d)/"ledger.db"
            b=Budget(p)
            cleanup.callback(b.db.close)
            b.reserve("a",500000)
            self.assertEqual(status(p)["available_micro_usd"],1500000)
            b.settle("a",200000,"receipt")
            self.assertEqual(status(p)["available_micro_usd"],1800000)
            self.assertEqual(status(p)["spent_micro_usd"],200000)
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d, ExitStack() as cleanup:
            p=Path(d)/"missing.db"
            with self.assertRaises(Exception):
                status(p)
            self.assertFalse(p.exists())
