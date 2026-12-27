"""Negative and packaging tests only. No real credentials, requests or LAB data."""
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from core import p2_retention_pg35 as pg
from core.ring9_runtime import digest

ROOT = Path(__file__).resolve().parents[1]


class TestPendingProof(unittest.TestCase):
    def setUp(self):
        import test_d2_reconcile35 as fixture
        self.t = t = fixture.TestReconcile()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.pair = [(t.open_result["receipt"], t.q0["nonce"]), (t.read_result["receipt"], t.q1["nonce"])]
        self.pin = digest(sorted([r for r, _ in self.pair], key=lambda r: r["receipt_id"]))
        self.report = dict(status="D2_LOCAL_INSPECTION_ONLY", journal_state="ACTIVE",
                           chain_sha256=t.chain, journal_sha256=t.file_digest,
                           file_identity_sha256=t.id_digest, claims=2, settled=1,
                           pending=True, last_settled="open", issued=0, d1_chain_verified=True,
                           d1_receipt_set_verified=True, d1_unchanged=True, explicit_acl=True,
                           writes=0, pg_readback_verified=False, recovery_authorized=False)

    def test_exact_pair_only(self):
        db = Mock()
        t = self.t

        def check(pair):
            db.execute.return_value.fetchall.return_value = pair
            return pg._pair(db, t.c, t.orig)

        self.assertEqual(check(self.pair), self.pair[1])
        for rogue in (self.pair[:1], self.pair * 2, self.pair[::-1]):
            with self.assertRaises(PermissionError):
                check(rogue)
        for i in (0, 1):
            for field in ("nonce", "repeated", "request_sha256", "action"):
                bad = deepcopy(self.pair)
                if field == "nonce":
                    bad[i] = bad[i][0], "a"*48
                else:
                    bad[i][0][field] = True if field == "repeated" else "wrong"
                with self.subTest(i=i, field=field), self.assertRaises(PermissionError):
                    check(bad)
        bad = deepcopy(self.pair)
        bad[0][0]["result_sha256"] = "f"*64
        with self.assertRaises(PermissionError):
            check(bad)

    def test_exact_raw_and_legacy_provenance(self):
        t = self.t
        rows = t.read_result["data"] + [["extra."+str(i), 1, {"ref": "sha256:"+"c"*64}] for i in range(7)]
        raw = json.dumps(rows)
        history = list(zip([2] + [1]*6 + [2]*3, rows))

        def inspect(data, origin):
            db = Mock()
            db.execute.return_value.fetchone.return_value = (data,)
            db.execute.return_value.fetchall.return_value = origin
            return pg._memory(db, "test", t.q1["space"], {"result_sha256": sha256(raw.encode()).hexdigest()})

        self.assertEqual(inspect(raw, history)[1], t.pins)
        swapped = list(history)
        swapped[1], swapped[7] = (2, rows[1]), (1, rows[7])
        for data, origin in ((raw+" ", history), (raw, history[:-1]), (raw, history[::-1]), (raw, swapped)):
            with self.assertRaises(PermissionError):
                inspect(data, origin)

    def compare(self, *, lost_at=None, changed=False, digest_pin=None):
        t = self.t
        locks = 0

        @contextmanager
        def guard():
            yield self.report, t.c, t.orig
            if changed:
                raise PermissionError("changed on exit")

        def execute(query):
            nonlocal locks
            if query == pg.HOST:
                row = (12, True)
            elif query == pg.rb.LOCK_QUERY:
                locks += 1
                row = (locks != lost_at,)
            elif query == "SHOW transaction_isolation":
                row = ("repeatable read",)
            else:
                self.assertTrue(query.startswith(("SET LOCAL ", "SET TRANSACTION ")))
                row = None
            cursor = Mock()
            cursor.fetchone.return_value = row
            return cursor

        db = MagicMock(autocommit=True)
        db.execute.side_effect = execute
        fixture = (t.after, t.read_result, t.q1["nonce"], t.pins)
        with patch.object(pg.inspector, "_private_snapshot", guard), \
             patch.object(pg, "_snapshot", return_value=fixture), \
             patch.object(pg, "PAIR_DIGEST", digest_pin or self.pin):
            result = pg.compare(db, 12)
            db.execute.assert_any_call("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            self.assertEqual(locks, 6)
            return result

    def test_guard_spans_both_snapshots_no_authority(self):
        report = self.compare()
        self.assertTrue(report["pg_readback_verified"])
        self.assertEqual(report["matched_committed_receipts"], 2)
        self.assertFalse(any(report[k] for k in ("writes", "provider_calls", "session_closed",
                                                 "new_challenges", "recovery_authorized", "replay", "operational_go")))
        for val in [self.t.q1["nonce"], self.t.c.sessions["general"], "opaque-old"]:
            self.assertNotIn(val, json.dumps(report))

    def test_lost_lease_file_change_or_digest_rejected(self):
        for n in range(1, 7):
            with self.subTest(n=n), self.assertRaises(PermissionError):
                self.compare(lost_at=n)
        with self.assertRaises(PermissionError):
            self.compare(changed=True)
        with self.assertRaises(PermissionError):
            self.compare(digest_pin="0"*64)
        for key, value in (("claims", 3), ("pending", 1), ("issued", 1), ("explicit_acl", False),
                           ("file_identity_sha256", "7"*64), ("journal_sha256", "7"*64)):
            with patch.dict(self.report, {key: value}), self.assertRaises(PermissionError):
                self.compare()


class TestWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = (ROOT / ".github/workflows/general35-p2-d2-proof-lab.yml").read_text()
        cls.ns = {"__name__": "test"}
        exec(textwrap.dedent(cls.src.split("        run: |\n")[1]), cls.ns)

    def test_restricted_manual_only_zip_and_env_denial(self):
        wf = self.ns
        self.assertIn("on:\n  workflow_dispatch:\npermissions: {}", self.src)
        for s in ("environment: lab", "github.run_attempt == '1'", "github.actor == github.repository_owner",
                  "github.ref == 'refs/heads/main'", "github.repository_id == '1389293938'"):
            self.assertIn(s, self.src)
        hashes = b"".join(bytes.fromhex(x) for x in wf["PINS"].values())
        self.assertEqual(wf["PACKAGE_PIN"], sha256(hashes).hexdigest())
        sha = "a"*40

        def build(changed=False):
            raw = io.BytesIO()
            with zipfile.ZipFile(raw, "w") as src:
                for name in wf["PINS"]:
                    data = (ROOT / name).read_bytes()
                    if changed and name == "core/p2_retention_pg35.py":
                        data += b"\n"
                    src.writestr("general-comandante-" + sha + "/" + name, data)
            return raw.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "proof.zip"
            pin = wf["package"](build(), sha, dest)
            with self.assertRaises(PermissionError):
                wf["package"](build(True), sha, Path(tmp) / "altered.zip")
            env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE")}
            proc = subprocess.run([sys.executable, "-I", "-B", "-c", wf["ENTRY"], str(dest), pin],
                                  cwd=tmp, capture_output=True, timeout=15, env=env)
            self.assertEqual((proc.returncode, proc.stdout.strip(), proc.stderr), (1, b"D2_PROOF_STOP ENVIRONMENT", b""))

    def test_sanitizer_rejects_extra_data_changes_and_noise(self):
        good = dict(status="D2_PENDING_READ_EXACT_MATCH", original_chain=pg.proof.D2_CHAIN,
                    file_sha256=pg.proof.D2_FILE, file_identity_sha256=pg.proof.D2_ID,
                    pending_receipt_set_sha256=pg.PAIR_DIGEST, prior_receipts=231, matched_committed_receipts=2,
                    remaining_effects=34, opaque_legacy_unresolved=2, original_retained=True,
                    recovery_authorized=False, writes=0, provider_calls=0, pg_readback_verified=True,
                    replay=False, new_challenges=0, session_closed=False, paid_usd=0, operational_go=False)

        def clean(payload, stderr=b"", rc=0):
            return self.ns["sanitize"](SimpleNamespace(returncode=rc, stdout=payload, stderr=stderr))

        raw = json.dumps(good).encode()
        self.assertEqual(clean(raw), good)
        for diff in (dict(secret="x"), dict(writes=False), dict(recovery_authorized=True),
                     dict(pending_receipt_set_sha256="f"*64), dict(operational_go=True), dict(replay=True)):
            with self.assertRaises(PermissionError):
                clean(json.dumps({**good, **diff}).encode())
        for args in ((b'{"writes":0,' + raw[1:],), (raw, b"noise"), (raw, b"", 1)):
            with self.assertRaises(PermissionError):
                clean(*args)
