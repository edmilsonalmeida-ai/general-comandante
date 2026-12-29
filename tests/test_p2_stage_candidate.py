"""Offline tests on inactive candidate; no database, network, Windows or secrets."""
import pathlib
import hashlib
import json
import tempfile
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CAND = ROOT / "experimentos/winbridge01/p2_stage_candidate"

PROBE = r'''
import hashlib
import io
import os
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch, MagicMock
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]).parent), sys.argv[2]]
from diagnostic import Stage, ORDER, emit, classify, PrivatePipe, StageStop, safe_stop, RECONCILE, database_fields, emit_failure, parse_details, safe_report, WorkerStop, exit_code
import producer_lease_v2 as first
assert Path(first.__file__).resolve().parent == Path(sys.argv[1])
assert classify(b"") == "WORKER_BOOT_UNOBSERVED"
raw = io.BytesIO()
for phase in ORDER:
    emit(phase, raw)
    assert classify(raw.getvalue()) == "WORKER_" + phase.value
assert classify(b"BOOT\nCONTEXT\nKEY_SCOPE\nprivate exception") == "WORKER_PIPE_INVALID"
assert classify(b"BOOT\nBOOT\n") == "WORKER_PIPE_INVALID"
assert classify(b"COMMIT_RETURNED\n") == "WORKER_PIPE_INVALID"
assert classify(b"x"*1025) == "WORKER_PIPE_INVALID"
for exc in (PermissionError("PASSWORD_UPPERCASE_SECRET"), StageStop("PASSWORD_UPPERCASE_SECRET"), RuntimeError("PASSWORD_UPPERCASE_SECRET"), StageStop("PARENT_SPAWN_RECONCILE")):
    assert safe_stop(exc) == "UNCLASSIFIED_RECONCILE"
for code in RECONCILE:
    assert safe_stop(StageStop(code)) == code + "_RECONCILE"
    assert len(safe_stop(StageStop(code))) <= 64
assert safe_stop(StageStop("PARENT_POLICY")) == "PARENT_POLICY"
class FakeDatabaseError(Exception):
    def __init__(self,state,primary):
        self.sqlstate=state
        self.diag=types.SimpleNamespace(message_primary=primary)
with patch.dict(sys.modules,{"psycopg":types.SimpleNamespace(Error=FakeDatabaseError)}):
    for state,primary,expected in (
        ("28P01","SECRET_MESSAGE",("28P01","UNKNOWN")),
        ("08006","SECRET_MESSAGE",("08006","UNKNOWN")),
        ("P0001","ONCE_PERMIT_DENIED",("P0001","ONCE_PERMIT_DENIED")),
        ("P0001","ONCE_PIN_DENIED",("P0001","ONCE_PIN_DENIED")),
        ("P0001","ONCE_SCOPE_DENIED",("P0001","ONCE_SCOPE_DENIED")),
        ("P0001","ONCE_SCOPE_DENIED SECRET",("P0001","UNKNOWN")),
        ("ZZ999","SECRET_MESSAGE",("UNKNOWN","UNKNOWN"))):
        exc=FakeDatabaseError(state,primary)
        assert database_fields(exc)==expected
        pipe_bytes=io.BytesIO()
        for phase in ORDER[:10]:
            emit(phase,pipe_bytes)
        emit_failure(exc,pipe_bytes)
        detail=parse_details(pipe_bytes.getvalue())
        assert detail==("WORKER_PERMIT_CALL",*expected)
        report=safe_report(WorkerStop(detail[0],1,"EXITED",detail))
        assert "SECRET" not in report and "EXIT=1 EXIT_KIND=EXITED" in report
        assert "SQLSTATE="+expected[0] in report and "ONCE="+expected[1] in report
    assert database_fields(RuntimeError("SECRET_MESSAGE"))==("UNKNOWN","UNKNOWN")
assert exit_code(True)=="UNKNOWN" and exit_code(2**32)=="UNKNOWN" and exit_code(-9)=="-9"
assert parse_details(b"BOOT\nDB:28P01:ONCE_SCOPE_DENIED\n")[0]=="WORKER_PIPE_INVALID"
assert parse_details(b"BOOT\nDB:SECRET:UNKNOWN\n")[0]=="WORKER_PIPE_INVALID"
assert parse_details(raw.getvalue()+b"DB:UNKNOWN:UNKNOWN\n")[0]=="WORKER_PIPE_INVALID"
assert "SECRET" not in safe_report(WorkerStop("SECRET",2**32,"SECRET",("SECRET","SECRET","SECRET")))
try:
    emit("BOOT",raw)
except PermissionError:
    pass
else:
    raise AssertionError("non-enum accepted")

# Actual child process only prints a synthetic stage sequence and dies.
p = subprocess.Popen([sys.executable,"-I","-B","-c",
    "import sys;sys.stdout.write('BOOT\\nCONTEXT\\nKEY_SCOPE\\n');sys.stdout.flush();sys.exit(2)"],
    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
pipe = PrivatePipe(p.stdout)
assert p.wait(timeout=10)==2
assert pipe.finish()=="WORKER_KEY_SCOPE"

# A valid prospective synthetic permit doesn't mask an earlier driver failure.
# No PostgreSQL driver imported; all authority and signature operations mocked.
env = {"P2_EPOCH":"a", "P2_SEAL":"b", "P2_QUEUE_INSTANCE":"c",
       "P2_GENERATION":"1", "P2_PRODUCER_PUBLIC":(b"a"*32).hex()}
job = {"id":"synthetic", "request_digest":"a"*64}
key = MagicMock()
key.sign.return_value = b"z"*64
seen = []
def fake_connect(stage):
    stage(Stage.TLS_CONNECT)
    raise RuntimeError("PRIVATE synthetic failure text")
with patch.dict(os.environ,env,clear=True), patch.object(first,"challenge",return_value=b"synthetic"), patch.object(first,"verify_proof"), patch.object(first,"connect_once",side_effect=fake_connect):
    try:
        first.reserve(job,key,b"a"*32,seen.append)
    except RuntimeError:
        pass
    else:
        raise AssertionError("unexpected reservation")
assert seen==[Stage.PROOF,Stage.DRIVER,Stage.TLS_CONNECT]

# Simulate a commit response lost: no COMMIT_RETURNED or READY evidence.
seen.clear()
conn=MagicMock()
conn.info.user=first.ROLE
conn.info.dbname="general_lab"
conn.execute.return_value.fetchone.return_value=(hashlib.sha256(b"z"*64).hexdigest(),)
conn.transaction.return_value.__exit__.side_effect=RuntimeError("unknown commit")
holder=MagicMock()
holder.__enter__.return_value=conn
def fake_committing_connection(stage):
    stage(Stage.TLS_CONNECT)
    return holder
with patch.dict(os.environ,env,clear=True), patch.object(first,"challenge",return_value=b"synthetic"), patch.object(first,"verify_proof"), patch.object(first,"_dedicated"), patch.object(first,"connect_once",side_effect=fake_committing_connection):
    try:
        first.reserve(job,key,b"a"*32,seen.append)
    except RuntimeError:
        pass
    else:
        raise AssertionError("unknown commit accepted")
assert seen==[Stage.PROOF,Stage.DRIVER,Stage.TLS_CONNECT,Stage.PERMIT_CALL,Stage.COMMIT_PENDING]
assert conn.execute.call_count==2
'''

class InactiveDiagnosticTests(unittest.TestCase):
    def test_offline_private_pipe_and_reserve_boundaries(self):
        result = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE,
                                 str(CAND), str(ROOT)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))

    def test_candidate_inactive_and_compiles(self):
        for path in CAND.glob("*.py"):
            compile(path.read_bytes(), str(path), "exec")
        text=(CAND/"p2_handoff_real_v2.py").read_text()
        self.assertIn('raise PermissionError("CANDIDATE_INACTIVE")',text)
        self.assertIn("stdout=subprocess.PIPE", text)
        self.assertIn("stderr=subprocess.DEVNULL", text)
        self.assertIn("stage(Stage.READY)\n    pending.rename(ready)",text)

    def test_exact_codeload_relocation_without_activation(self):
        # Recreate exactly the currently used pinned source extraction layout,
        # with a prospective replacement map only. Do not fetch or dispatch.
        workflow=(ROOT/".github/workflows/general26-p2-handoff-real-v2-lab.yml").read_text()
        pins=json.loads(workflow.split("PINS = ",1)[1].splitlines()[0])
        self.assertEqual(len(pins),18)
        prefix="experimentos/winbridge01/"
        replacements={prefix+name:(CAND/name).read_bytes() for name in
                      ("p2_handoff_real_v2.py","producer_lease_v2.py","diagnostic.py")}
        self.assertNotIn(prefix+"diagnostic.py",pins)
        for name, expected in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),expected)
        prospective= dict(pins)
        prospective.update({name:hashlib.sha256(raw).hexdigest()
                            for name,raw in replacements.items()})
        self.assertEqual(len(prospective),19)
        expected_changes={prefix+"p2_handoff_real_v2.py",prefix+"producer_lease_v2.py",prefix+"diagnostic.py"}
        self.assertEqual({name for name,digest in prospective.items() if pins.get(name)!=digest},expected_changes)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            for name,digest in prospective.items():
                raw=replacements.get(name)
                if raw is None:
                    raw=(ROOT/name).read_bytes()
                self.assertLess(len(raw),131072)
                self.assertEqual(hashlib.sha256(raw).hexdigest(),digest)
                path=root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(raw)
            for pkg in ("core","scripts","experimentos","experimentos/winbridge01",
                        "experimentos/general35","experimentos/general35/g4_signed_tls_candidate"):
                (root/pkg/"__init__.py").touch(exist_ok=False)
            target=root/prefix/"p2_handoff_real_v2.py"
            # Import succeeds at actual production relative location, but CLI
            # remains inactive even in the exact relocated layout.
            result=subprocess.run([sys.executable,"-I","-B",str(target),"produce",
                                   "--folder","unused","--key-file","unused"],
                                  cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE,timeout=30)
            self.assertEqual(result.returncode,1,result.stderr.decode("utf-8","replace"))
            self.assertEqual(result.stdout.strip(),b"P2_LAB_STOP CANDIDATE_INACTIVE")
            self.assertEqual(result.stderr,b"")
            self.assertFalse((root/"unused").exists())
