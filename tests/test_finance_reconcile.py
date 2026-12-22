import contextlib
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from general_executor import finance_reconcile as f

R = ("deepseek", "fake-r1", 59)

class AuditTests(unittest.TestCase):
    def test_matching_snapshot_never_enables_live(self):
        r = f.reconcile([R], [], [R], [R])
        self.assertTrue(r["matched_evidence"])
        self.assertFalse(r["live_authorized"])
        self.assertEqual(r["provider_debits_micro_usd"], 59)

    def test_provider_duplicate_never_dropped(self):
        r = f.reconcile([R], [], [], [R, R])
        self.assertFalse(r["matched_evidence"])
        self.assertEqual(r["provider_debits_micro_usd"], 118)

    def test_amount_conflict(self):
        r = f.reconcile([R], [], [], [("deepseek", R[1], 60)])
        self.assertEqual(r["conflicts"], 1)
        self.assertFalse(r["matched_evidence"])

    def test_missing_and_unknown(self):
        self.assertEqual(f.reconcile([R], [], [], [])["missing_provider_receipts"], 1)
        self.assertEqual(f.reconcile([], [], [], [R])["missing_local_receipts"], 1)
        self.assertFalse(f.reconcile([], [], [], [])["matched_evidence"])

    def test_retains_uncertain_reserve(self):
        r = f.reconcile([R], [1000], [], [R])
        self.assertEqual(r["reserved_micro_usd"], 1000)
        self.assertFalse(r["matched_evidence"])

    def test_maximum(self):
        row = ("fake", "cap", f.CAP)
        self.assertTrue(f.reconcile([row], [], [], [row])["matched_evidence"])
        row = ("fake", "cap", f.CAP + 1)
        self.assertFalse(f.reconcile([row], [], [], [row])["matched_evidence"])

    def test_reads_actual_executor_schema_without_changing_db(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ledger.db"
            with contextlib.closing(sqlite3.connect(p)) as db, db:
                db.executescript("CREATE TABLE config(id,cap); INSERT INTO config VALUES(1,2000000); CREATE TABLE calls(id,reserved,actual,receipt);")
                db.execute("INSERT INTO calls VALUES(?,?,?,?)", ("x", 100, 59, json.dumps({
                    "provider": "deepseek", "reply": {"identifier": "fake-r1", "text": "NOT FOR REPORT"},
                    "cost_micro_usd": 59, "cost_basis": "conservative_token_tariff"})))
                db.execute("INSERT INTO calls VALUES('y',1000,NULL,NULL)")
            before = hashlib.sha256(p.read_bytes()).digest()
            self.assertEqual(f.snapshot(p), ([R], [1000]))
            self.assertEqual(hashlib.sha256(p.read_bytes()).digest(), before)

    def test_missing_database_not_created_or_disclosed(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "not-here.db"
            with patch("sys.argv", ["audit", "--ledger", str(p), "--legacy", "l", "--provider", "v"]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(f.main(), 1)
            self.assertFalse(p.exists())
            self.assertNotIn(str(p), out.getvalue())

    def test_reject_ambiguous_receipt_identifiers(self):
        for invalid in ("   ", "\x00", " synthetic-1", "synthetic-1 ", "line\nfeed"):
            with self.subTest(invalid=repr(invalid)):
                with self.assertRaises(ValueError):
                    f.identifier(invalid)
        self.assertEqual(f.identifier("synthetic-1"), "synthetic-1")

    def test_reject_unexpected_export_content(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "legacy.jsonl"
            p.write_text('{"provider":"fake","provider_id":"foo","cost_micro_usd":null,"secret":"bad"}\n')
            with self.assertRaises(ValueError):
                f.read_export(p)

    def test_duplicate_keys_in_nested_ledger_receipt_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            dbfile = Path(td) / "ledger.db"
            export = Path(td) / "export.jsonl"
            export.write_text('{"provider":"deepseek","provider_id":"fake-r1","cost_micro_usd":59}\n', encoding="utf-8")
            with contextlib.closing(sqlite3.connect(dbfile)) as db, db:
                db.executescript("CREATE TABLE config(id,cap); INSERT INTO config VALUES(1,2000000); CREATE TABLE calls(reserved,actual,receipt);")
                raw = ('{"provider":"deepseek","reply":{"identifier":"private-original",'
                       '"identifier":"fake-r1"},"cost_micro_usd":59,'
                       '"cost_basis":"conservative_token_tariff"}')
                db.execute("INSERT INTO calls VALUES(?,?,?)", (100,59,raw))
            with self.assertRaises(ValueError):
                f.snapshot(dbfile)
            command = ["audit", "--ledger", str(dbfile), "--legacy", str(export), "--provider", str(export)]
            with patch("sys.argv", command), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(f.main(), 1)
            self.assertEqual(json.loads(output.getvalue()), {
                "matched_evidence": False, "live_authorized": False,
                "error": "evidence_unavailable_or_invalid"})

    def test_duplicate_keys_in_jsonl_export_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "provider.jsonl"
            p.write_text('{"provider":"fake","provider_id":"report","provider_id":"same","cost_micro_usd":59}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                f.read_export(p)

if __name__ == "__main__":
    unittest.main()
