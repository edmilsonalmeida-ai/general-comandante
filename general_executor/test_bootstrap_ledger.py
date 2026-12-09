from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from general_executor.bootstrap_ledger import bootstrap


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.db"

    def test_bootstrap_does_not_attest_reconciliation(self):
        value = bootstrap(self.path)
        self.assertEqual(value, {
            "ok": True, "created": True, "reconciliation_verified": False,
            "cap_micro_usd": 2000000, "spent_micro_usd": 0, "reserved_micro_usd": 0,
            "available_micro_usd": 2000000,
        })

    @unittest.skipUnless(os.name == "posix", "POSIX file mode")
    def test_published_file_is_private(self):
        self.assertTrue(bootstrap(self.path)["ok"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_preserves_settled_and_open_transactions(self):
        self.assertTrue(bootstrap(self.path)["ok"])
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("INSERT INTO calls VALUES ('paid', 20, 15, 'receipt')")
            conn.execute("INSERT INTO calls VALUES ('uncertain', 100, NULL, NULL)")
        before = self.path.read_bytes()
        value = bootstrap(self.path)
        self.assertTrue(value["ok"])
        self.assertFalse(value["created"])
        self.assertEqual(value["spent_micro_usd"], 15)
        self.assertEqual(value["reserved_micro_usd"], 100)
        self.assertEqual(value["available_micro_usd"], 1999885)
        self.assertEqual(self.path.read_bytes(), before)

    def test_same_target_concurrent_publish_is_atomic(self):
        workers = 6
        barrier = Barrier(workers)
        original = os.link

        def collide(src, dst):
            barrier.wait(timeout=10)
            return original(src, dst)

        with patch("general_executor.bootstrap_ledger.os.link", side_effect=collide):
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(bootstrap, [self.path] * workers))
        self.assertTrue(all(r["ok"] for r in results))
        self.assertEqual(sum(r["created"] for r in results), 1)
        self.assertFalse(any(r["reconciliation_verified"] for r in results))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_malformed_preexisting_database_is_not_repaired(self):
        self.path.touch()
        self.assertEqual(bootstrap(self.path)["error"], "ledger_unavailable_or_invalid")
        self.assertEqual(self.path.read_bytes(), b"")

    def test_no_fallback_when_atomic_publish_is_not_supported(self):
        with patch("general_executor.bootstrap_ledger.os.link", side_effect=OSError("unsupported")):
            self.assertFalse(bootstrap(self.path)["ok"])
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])
