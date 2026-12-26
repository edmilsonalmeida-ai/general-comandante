"""Gate C guardrails. No operational dispatch, identities or provider."""
import hashlib
import io
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace
from unittest import TestCase
import zipfile
from core import p2_admission35 as a
from core import p2_admission_host35 as h
from core import p2_windows_store35 as nt

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github/workflows/general35-p2-admission-lab.yml"
SHA = "1"*40


def control():
    raw = WF.read_text(encoding="utf-8")
    ns = {"__name__": "review_only"}
    exec(compile(textwrap.dedent(raw.split("        run: |\n")[1]), "<operator>", "exec"), ns)
    return raw, ns


class Admission(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / nt.ADMISSION
        self.m = a.manifest("123", SHA, a.ANCHOR_B, (234, "fid"), "e"*64)

    def test_real_pending_claim_and_ro_reopening(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            nt.settings(db, readonly=False)
            def rollback_present():
                self.assertTrue(Path(str(self.path)+"-journal").is_file())
            a.claim(db, self.m, rollback_present, lambda: True)
        finally:
            db.close()
        before = self.path.read_bytes()
        db = sqlite3.connect(self.path.as_uri()+"?mode=ro", uri=True)
        try:
            a.audit(db,self.m)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM operation")
            with self.assertRaises(a.Stop):
                a.audit(db,{**self.m,"run":"124"})
        finally:
            db.close()
        self.assertEqual(self.path.read_bytes(),before)

    def test_anchor_and_identity_are_required(self):
        for value in ("", "wrong", "b"*63, "x"*64):
            with self.assertRaises(a.Stop):
                a.manifest("123", SHA, value, (234, "fid"), "e"*64)
        with self.assertRaises(PermissionError):
            a.manifest("0", SHA, a.ANCHOR_B, (234, "fid"), "e"*64)
        self.assertNotEqual(nt.ADMISSION,nt.JOURNAL)
        self.assertNotEqual(nt.ADMISSION,nt.PROBE)

    def test_scope_rejects_a_renamed_or_malformed_claim(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            a.claim(db, self.m, lambda:None, lambda:True)
            db.execute("UPDATE operation SET request_hash='tampered'")
            with self.assertRaises(PermissionError):
                a.audit(db,self.m)
        finally:
            db.close()

    def test_denied_lease_prevents_commit(self):
        db=sqlite3.connect(self.path,isolation_level=None)
        try:
            it=iter([True,False])
            with self.assertRaises(a.Lost):
                a.claim(db, self.m, lambda:None, lambda:next(it))
            db.rollback()
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(),[])
        finally:
            db.close()

    def test_no_replay_or_other_creators(self):
        with self.assertRaises(a.Lost):
            a.held(lambda:1)
        with self.assertRaises(a.Lost):
            a.held(lambda:False)
        self.assertNotIn("general_colony35",h.HOLDERS)
        self.assertIn("pg_catalog.pg_locks",h.HOLDERS)
        self.assertNotIn("pg_terminate_backend",(ROOT/"core/p2_admission_host35.py").read_text())

    def test_authority_and_scope(self):
        raw, ns = control()
        for label in ("workflow_dispatch:\npermissions: {}", "environment: lab",
                      "github.run_attempt == '1'", "github.actor == github.repository_owner",
                      "github.actor_id == '334182461'", "github.ref == 'refs/heads/main'",
                      "group: general35-local-readiness", "cancel-in-progress: false",
                      "github.repository_id == '1389293938'", "python.exe -I -B -S",
                      "RUNNER_DEBUG","GENERAL-LAB-WINDOWS"):
            self.assertIn(label, raw)
        for label in ("actions/checkout", "pull_request:", "workflow_call:", "schedule:",
                      "push:", "RUN_GEN2_RING9_ONCE", "print(proc.", "traceback", "initialize_probe("):
            self.assertNotIn(label, raw)
        self.assertEqual(raw.count("secrets."),2)
        self.assertEqual(ns["BASE"], a.ANCHOR_B)
        self.assertEqual(set(ns["STOPS"]),set(h.STAGES))
        self.assertEqual(ns["EXPECTED"]["GITHUB_RUN_ATTEMPT"],"1")
        self.assertNotIn("scripts/general35_ring9_windows.py",ns["PINS"])

    def test_fixed_output(self):
        _, ns = control()
        proc=SimpleNamespace(returncode=0, stderr=b"",stdout=b"C1_CONFIRMED "+b"1"*64+b" "+b"2"*64+b"\r\n")
        self.assertEqual(ns["sanitize"](proc),("1"*64,"2"*64))
        for value in (proc.stdout + b"more",b"C1_READY 1 private",b"",b"C1_STOP CONNECT\n"):
            proc.stdout=value
            with self.assertRaises(PermissionError):
                ns["sanitize"](proc)
        proc.returncode=1
        for label in ns["STOPS"]:
            proc.stdout=b"C1_STOP "+label.encode()+b"\n"
            with self.assertRaises(PermissionError):
                ns["sanitize"](proc)
            self.assertEqual(ns["stage"],label)

    def test_bundle_only_exact_sources_and_verified_bootstrap(self):
        _,ns=control()
        def bundle(alter=False):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,"w") as z:
                for path,pin in ns["PINS"].items():
                    data=(ROOT/path).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(),pin)
                    if alter and path=="core/p2_admission35.py":
                        data+=b"\n"
                    z.writestr("general-comandante-"+SHA+"/"+path,data)
            return stream.getvalue()
        dest=Path(self.tmp.name)/"operator.zip"
        pin=ns["package"](bundle(),SHA,dest)
        # Confirm that the verified bundle can import in isolation, then stop
        # before any secret or connection. No local checkout on sys.path.
        cmd=[sys.executable,"-I","-B","-c",ns["ENTRY"],str(dest),pin,"observer"]
        env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","PATH","WINDIR","HOME")}
        result=subprocess.run(cmd,env=env,cwd=self.tmp.name,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,1)
        self.assertEqual(result.stdout.strip(),b"C1_STOP ENVIRONMENT")
        self.assertEqual(result.stderr,b"")
        with self.assertRaises(PermissionError):
            ns["package"](bundle(True),SHA,dest.with_name("bad.zip"))
