from contextlib import ExitStack, closing
import tempfile
import sqlite3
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

    def test_rejects_invalid_cap(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'ledger.db'
            with closing(sqlite3.connect(p)) as db, db:
                db.execute('CREATE TABLE config (id INTEGER, cap INTEGER)')
                db.execute('INSERT INTO config VALUES (1, 0)')
            with self.assertRaisesRegex(sqlite3.DatabaseError, 'missing or invalid budget cap'):
                status(p)
