"""Disposable synthetic accounting only. No network, host or real ledger."""
import hashlib
import json
import multiprocessing
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

if __package__:
    from . import rastro01 as r
else:
    import rastro01 as r


def tag(s):
    return hashlib.sha256(("fixture/" + s).encode()).hexdigest()


def plan(run="a"):
    rows = [dict(provider_ref=tag(f"old-{i}"), model="deepseek-flash", input=x,
                 output=y, estimate_micro=c)
            for i, (x, y, c) in enumerate([(106, 22, 59), (638, 151, 373), (1046, 176, 525)])]
    return dict(run=tag(run), binding=tag("binding"), account=tag("account"),
                project=tag("project"), key_ref=tag("opaque-alias"), historical_ledger=tag("ledger"),
                statement=tag("before"), history=rows, stages=5, prior_held_micro=0,
                request_sha256=r.BODY_SHA256,
                max_input_tokens=100, bound_evidence=tag("bound"), utc=1000,
                balance=dict(currency="USD", total_nusd=10_000_000,
                             granted_nusd=2000, topped_up_nusd=9_998_000))


def receipt():
    return dict(run=tag("a"), binding=tag("binding"), request_sha256=r.BODY_SHA256,
                provider_ref=tag("fourth"), model="DeepSeek-V4.1-Flash-1214",
                input=10, output=1, hit=4, miss=6, total=11, created_utc=1001,
                received_utc=1002, raw_sha256=tag("raw"))


def statement():
    before = plan()
    rows = []
    for source, debit in zip(before["history"] + [receipt()], (58_200, 372_600, 525_000, 3024)):
        row = {k: source[k] for k in ("provider_ref", "model", "input", "output")}
        row.update({k: before[k] for k in ("account", "project", "key_ref")})
        hit = source.get("hit", 0)
        row.update(hit=hit, miss=row["input"] - hit, debit_nusd=debit,
                   granted_nusd=debit if not hit else 2000,
                   topped_up_nusd=0 if not hit else debit - 2000)
        rows.append(row)
    return dict(statement=tag("after"), historical_ledger=tag("ledger"), utc=1003,
                balance=dict(currency="USD", total_nusd=9_996_976,
                             granted_nusd=0, topped_up_nusd=9_996_976), rows=rows)


def crash_after_reservation(path):
    db = sqlite3.connect(path, isolation_level=None)
    r.append(db, seq=1, previous=r.ROOT, record=plan())
    os._exit(7)  # bypass normal connection cleanup in this disposable child


class Accounting(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic.sqlite3"
        with self.connection() as db:
            r.install_empty_lab(db)

    def connection(self, readonly=False):
        mode = "?mode=ro" if readonly else ""
        return closing(sqlite3.connect(self.path.as_uri() + mode, uri=True, isolation_level=None))

    def write(self, record, seq=1, previous=r.ROOT):
        with self.connection() as db:
            return r.append(db, seq=seq, previous=previous, record=record)

    def read(self, head):
        with self.connection(readonly=True) as db:
            result = r.recover(db, expected_head=head)
        self.assertEqual(result["held_micro"], 10_000)
        self.assertEqual(result["provider_calls"], 0)
        for key in ("billing_reconciled", "retry_allowed", "source_authenticated", "live_authorized"):
            self.assertIs(result[key], False)
        return result

    def test_two_concurrent_distinct_runs_consume_one_slot(self):
        barrier = Barrier(2)

        def compete(run):
            barrier.wait(timeout=10)
            try:
                return self.write(plan(run))
            except r.Stop as e:
                self.assertEqual(str(e), "STALE_OR_ALREADY_USED")
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [x for x in pool.map(compete, ("A", "B")) if x]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.read(winners[0])["state"], "RESERVED_FROZEN")

    def test_abrupt_process_exit_preserves_slot_and_hold(self):
        process = multiprocessing.get_context("spawn").Process(
            target=crash_after_reservation, args=(self.path,))
        process.start()
        process.join(timeout=15)
        self.assertEqual(process.exitcode, 7)
        expected = r.digest(r.ROOT, r.canonical(plan()))
        self.assertEqual(self.read(expected)["state"], "RESERVED_FROZEN")
        with self.assertRaises(r.Stop):
            self.write(plan("different"))

    def test_timeout_blocked_after_reopen(self):
        h1 = self.write(plan())
        h2 = self.write({"uncertain": "TIMEOUT"}, 2, h1)
        for record, seq, previous in ((plan(), 1, r.ROOT), (receipt(), 2, h1),
                                      (statement(), 3, h2)):
            with self.assertRaises(r.Stop):
                self.write(record, seq, previous)
        self.assertEqual(self.read(h2)["state"], "UNCERTAIN_FROZEN")

    def test_budget_credit_and_legacy_drift(self):
        for k, v in (("max_input_tokens", 33_330), ("max_input_tokens", True),
                     ("request_sha256", tag("different")), ("bound_evidence", ""),
                     ("binding", None), ("history", plan()["history"][:2]),
                     ("stages", 4), ("prior_held_micro", 1)):
            with self.subTest(k=k), self.assertRaises(r.Stop):
                self.write({**plan(), k: v})
        for k in ("currency", "insufficient", "duplicate", "tokens", "cost"):
            data = plan()
            if k == "currency":
                data["balance"]["currency"] = "CNY"
            elif k == "insufficient":
                for field in ("total_nusd", "topped_up_nusd"):
                    data["balance"][field] -= 1
            elif k == "duplicate":
                data["history"][2]["provider_ref"] = data["history"][1]["provider_ref"]
            elif k == "tokens":
                data["history"][0]["input"] += 1
            else:
                data["history"][1]["estimate_micro"] = 372
            with self.subTest(k=k), self.assertRaises(r.Stop):
                self.write(data)
        self.write({**plan(), "max_input_tokens": 33_329})

    def test_malformed_receipt_and_legacy_replay_keep_hold(self):
        h1 = self.write(plan())
        for k, v in (("hit", 3), ("miss", 1.0), ("total", True), ("model", "other"),
                     ("provider_ref", tag("old-0")), ("created_utc", 900),
                     ("received_utc", 1000), ("raw_sha256", ""), ("output", 2),
                     ("run", tag("other")), ("binding", tag("other")),
                     ("request_sha256", tag("other")), ("unexpected", "extra")):
            with self.subTest(k=k), self.assertRaises(r.Stop):
                self.write({**receipt(), k: v}, 2, h1)
        self.assertEqual(self.read(h1)["state"], "RESERVED_FROZEN")
        h2 = self.write(receipt(), 2, h1)
        self.assertEqual(self.read(h2)["state"], "RECEIPT_ONLY")

    def test_missing_duplicate_unattributed_and_conflicting_evidence(self):
        h2 = self.write(receipt(), 2, self.write(plan()))
        for k in ("account", "project", "key_ref", "provider_ref", "model", "input",
                  "output", "granted_nusd", "debit_nusd", "miss", "hit"):
            data = statement()
            row = data["rows"][0]
            row[k] = tag("other") if type(row[k]) is str else row[k] + 1
            with self.subTest(k=k), self.assertRaises(r.Stop):
                self.write(data, 3, h2)
        for k in ("missing", "duplicate", "balance", "cache", "ledger", "rate"):
            data = statement()
            if k == "missing":
                data["rows"].pop(0)
            elif k == "duplicate":
                data["rows"][0] = data["rows"][1]
            elif k == "balance":
                data["balance"] = plan()["balance"]
            elif k == "cache":
                data["rows"][3].update(hit=3, miss=7)
            elif k == "ledger":
                data["historical_ledger"] = tag("other")
            else:
                data["rows"][0].update(debit_nusd=60_000, granted_nusd=60_000)
            with self.subTest(k=k), self.assertRaises(r.Stop):
                self.write(data, 3, h2)
        self.assertEqual(self.read(h2)["state"], "RECEIPT_ONLY")

    def test_recover_distinct_costs_funding_and_redaction(self):
        h2 = self.write(receipt(), 2, self.write(plan()))
        data = statement()
        data["rows"].reverse()
        h3 = self.write(data, 3, h2)
        output = self.read(h3)
        self.assertEqual(output["state"], "MATCHED_CONTENT_ONLY")
        self.assertEqual(output["historical_estimate_micro"], 957)
        self.assertEqual(output["estimate_micro"], 5)
        self.assertEqual(output["reported_debit_nusd"], 958_824)
        self.assertEqual(output["reported_granted_nusd"], 957_800)
        self.assertEqual(output["reported_topped_up_nusd"], 1024)
        self.assertNotRegex(json.dumps(output), r"[a-f0-9]{64}")
        with self.assertRaises(r.Stop):
            self.write(plan("new"))

    def test_checkpoint_tamper_and_no_reinitialization(self):
        h1 = self.write(plan())
        h2 = self.write(receipt(), 2, h1)
        with self.assertRaises(r.Stop):
            self.read(h1)
        with self.connection() as db:
            with self.assertRaises(r.Stop):
                r.install_empty_lab(db)
            db.execute("UPDATE rastro01_lab SET payload='{}' WHERE seq=2")
        with self.assertRaises(r.Stop):
            self.read(h2)

    def test_bad_record_is_rejected_before_any_insert(self):
        with self.connection() as db:
            with self.assertRaises(r.Stop):
                r.append(db, seq=1, previous=r.ROOT, record={**plan(), "raw": "unwanted"})
            self.assertEqual(db.total_changes, 0)
            db.execute("CREATE TEMP TABLE unrelated(value TEXT)")
            with self.assertRaises(r.Stop):
                r.append(db, seq=1, previous=r.ROOT, record=plan())

    def test_foreign_schema_or_weak_durability_refused(self):
        with self.connection() as db:
            db.execute("PRAGMA synchronous=OFF")
            with self.assertRaises(r.Stop):
                r.append(db, seq=1, previous=r.ROOT, record=plan())
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE calls(example TEXT)")
            with self.assertRaises(r.Stop):
                r.append(db, seq=1, previous=r.ROOT, record=plan())
            self.assertEqual(db.execute("SELECT * FROM rastro01_lab").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
