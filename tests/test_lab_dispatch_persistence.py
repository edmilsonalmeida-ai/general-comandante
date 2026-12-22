"""Offline cross-process test harness; it cannot open the canonical ledger."""
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory, gettempdir
import unittest
from contextlib import closing
from time import time
from uuid import uuid4

from general_executor.lab_dispatch_authority import Denied, Intent, LabAuthority, PAID, QUOTA


PREFIX = "general26-synthetic-"
LEAF = "fixture.sqlite3"
TARIFF = "offline-fixture"
OWNER = "fictional-runner"
PAYLOAD = b"isolated GENERAL LAB fixture"
ROOT = str(Path(__file__).resolve().parents[1])


class FileLabFixture(LabAuthority):
    # Tests only: exclusively an isolated temp directory with an explicit
    # fixture marker. Existing non-fixtures are rejected without writing.
    @classmethod
    def attach(cls, path, marker):
        path = Path(path)
        if (path.name != LEAF or not path.parent.name.startswith(PREFIX)
                or path.parent.parent != Path(gettempdir()).resolve()
                or not path.parent.is_dir() or not path.is_file()
                or path.resolve() != path or path.parent.stat().st_mode & 0o077):
            raise Denied("outside the isolated fixture path")
        ro = path.as_uri() + "?mode=ro"
        try:
            with closing(sqlite3.connect(ro, uri=True)) as db:
                if db.execute("SELECT marker, tariff FROM lab_fixture").fetchall() != [(marker, TARIFF)]:
                    raise Denied("fixture marker mismatch")
        except sqlite3.Error as exc:
            raise Denied("not a test fixture") from exc
        probe = cls.__new__(cls)
        probe._tariff = TARIFF
        probe._uri = path.as_uri() + "?mode=rw"
        return probe


def bootstrap(path, marker):
    existing = LabAuthority(settled_micro_usd=957, legacy_held_micro_usd=0,
                            quota_turns=1, fixture_tariff=TARIFF)
    try:
        with path.open("xb"):
            pass
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
            existing._keeper.backup(db)
            db.execute("CREATE TABLE lab_fixture (marker TEXT NOT NULL, tariff TEXT NOT NULL)")
            db.execute("INSERT INTO lab_fixture VALUES (?,?)", (marker, TARIFF))
    finally:
        existing.close()


def intent(key, mode=PAID):
    return Intent(key, OWNER, mode, hashlib.sha256(PAYLOAD).hexdigest(),
                  0 if mode == QUOTA else 1_100_000,
                  "quota-only" if mode == QUOTA else TARIFF)


def child(action, path, marker, key, mode):
    authority = FileLabFixture.attach(path, marker)
    if action == "read":
        with authority._tx() as db:
            cfg = db.execute("SELECT cap,historical,legacy_held,quota_turns FROM config").fetchall()
            calls = db.execute("SELECT id,mode,reserved,actual FROM calls ORDER BY id").fetchall()
        print(repr((cfg, calls)))
        return
    try:
        authority.reserve_before_transport_fixture(intent(key, mode), OWNER, PAYLOAD)
    except Denied as exc:
        print(str(exc))
    else:
        print("granted")


class PersistentAuthorityTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix=PREFIX)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.path = self.root / LEAF
        self.marker = uuid4().hex
        bootstrap(self.path, self.marker)

    def command(self, action, key="", mode=PAID):
        return [sys.executable, "-B", str(Path(__file__).resolve()), action,
                str(self.path), self.marker, key, mode]

    def child(self, action, key="", mode=PAID):
        result = subprocess.run(self.command(action, key, mode),
                                capture_output=True, text=True, check=True,
                                cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT}, timeout=20)
        return result.stdout.strip()

    def test_process_restart_preserves_holds_budget_and_quota(self):
        approver = FileLabFixture.attach(self.path, self.marker)
        for name, mode in (("a", PAID), ("b", PAID), ("c", PAID),
                           ("q1", QUOTA), ("q2", QUOTA)):
            req = intent(name, mode)
            approver.approve_fixture(req, req.digest(), int(time()) + 120)
        self.assertEqual("granted", self.child("reserve", "q1", QUOTA))
        self.assertEqual("local quota allowance exhausted", self.child("reserve", "q2", QUOTA))

        options = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT})
        with subprocess.Popen(self.command("reserve", "a"), **options) as a, \
             subprocess.Popen(self.command("reserve", "b"), **options) as b:
            self.assertNotEqual(a.pid, b.pid)
            observed = {}
            for key, process in (("a", a), ("b", b)):
                try:
                    out, err = process.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise
                self.assertEqual(0, process.returncode, err)
                observed[key] = out.strip()
        self.assertEqual(1, list(observed.values()).count("granted"))
        winner = next(k for k, v in observed.items() if v == "granted")
        loser = next(k for k, v in observed.items() if v != "granted")
        self.assertIn(observed[loser], {"budget unavailable or unresolved paid outcome",
                                        "ledger unavailable; no grant"})
        self.assertEqual("no redispatch", self.child("reserve", winner))
        self.assertEqual("budget unavailable or unresolved paid outcome", self.child("reserve", "c"))
        self.assertEqual(repr(([(2_000_000, 957, 0, 1)],
                               [(winner, PAID, 1_100_000, None), ("q1", QUOTA, 0, None)])),
                         self.child("read"))

    def test_reopen_rejects_nonfixture_canonical_filename_and_wrong_marker(self):
        before = self.path.read_bytes()
        with self.assertRaises(Denied):
            FileLabFixture.attach(self.path, "wrong-marker")
        self.assertEqual(before, self.path.read_bytes())
        # A synthetic negative sample only; never read the real canonical path.
        canonical_sample = self.root / "shared.sqlite3"
        canonical_sample.write_bytes(before)
        with self.assertRaises(Denied):
            FileLabFixture.attach(canonical_sample, self.marker)
        self.assertEqual(before, canonical_sample.read_bytes())
        with TemporaryDirectory(prefix=PREFIX) as directory:
            plain = Path(directory).resolve() / LEAF
            with closing(sqlite3.connect(plain)) as db, db:
                db.execute("CREATE TABLE ordinary(value TEXT)")
            original = plain.read_bytes()
            with self.assertRaises(Denied):
                FileLabFixture.attach(plain, self.marker)
            self.assertEqual(original, plain.read_bytes())


if __name__ == "__main__":
    child(*sys.argv[1:])
