"""GENERAL #35 synthetic persistence across separate local processes; not BOUND."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WORKER = r'''
import hashlib, json, os, sqlite3, sys
from pathlib import Path
if not __debug__: raise RuntimeError("Fixture assertions must be enabled")
sys.path.insert(0, str(Path(sys.argv[3]).resolve()))
from core.b1_checkpoint import Checkpoint
from core.colony_content_resolver35 import ContentScope
from core.colony_private_content35 import PrivateContentStore
root, action = Path(sys.argv[1]), sys.argv[2]
value = b"synthetic lesson: no historical identity"
ref = "sha256:" + hashlib.sha256(value).hexdigest()
scope = ContentScope("general-fixture", "session-fixture-1", 1, "read_memory", "lesson", ref)
store = PrivateContentStore(root / "private.sqlite")
checkpoint = Checkpoint(root / "b1.sqlite")
ev = b"synthetic checkpoint evidence"
def denied(fn):
    try: fn()
    except PermissionError: return True
    return False
if action == "write":
    assert denied(lambda: store.resolve_batch([scope]))
    assert store.put(value) == store.put(value) == ref
    store.grant(scope); store.grant(scope)
    assert checkpoint.record_verified("test-doc","receipt-1",1,3,ev) == hashlib.sha256(ev).hexdigest()
    checkpoint.record_verified("test-doc","receipt-1",1,3,ev)
elif action == "read":
    assert store.resolve_batch([scope]) == (value,)
    for s in [ContentScope("micelio-fixture","session-fixture-1",1,"read_memory","lesson",ref), ContentScope("general-fixture","session-fixture-2",1,"read_memory","lesson",ref), ContentScope("general-fixture","session-fixture-1",2,"read_memory","lesson",ref)]:
        assert denied(lambda: store.resolve_batch([s]))
    assert checkpoint.verify_receipt("test-doc","receipt-1",1,3,ev)
    assert not checkpoint.verify_receipt("test-doc","receipt-1",1,3,b"changed")
    assert checkpoint.pending("test-doc",4)==[(4,4)]
    assert checkpoint.covered("test-doc")==3
    try: checkpoint.record_verified("test-doc","receipt-1",1,3,b"changed")
    except ValueError: pass
    else: raise AssertionError("conflicting evidence accepted")
    with sqlite3.connect(root/"private.sqlite") as db:
        assert db.execute("SELECT count(*) FROM content35").fetchone()==(1,)
        assert db.execute("SELECT count(*) FROM content35_grant").fetchone()==(1,)
    with sqlite3.connect(root/"b1.sqlite") as db: assert db.execute("SELECT count(*) FROM receipts").fetchone()==(1,)
elif action == "revoke":
    store.revoke(scope)
    assert denied(lambda: store.resolve_batch([scope]))
elif action == "recheck":
    assert denied(lambda: store.resolve_batch([scope]))
    store.grant(scope)
    with sqlite3.connect(root/"private.sqlite") as db: db.execute("UPDATE content35 SET value=? WHERE ref=?",(b"tampered",ref))
    assert denied(lambda: store.resolve_batch([scope]))
elif action == "tampercheck":
    assert denied(lambda: store.resolve_batch([scope]))
    assert checkpoint.verify_receipt("test-doc","receipt-1",1,3,ev)
else: raise AssertionError("unknown action")
print(json.dumps({"phase":action,"pid":os.getpid(),"ref":ref,"historical_identity_proven":False,"provider_calls":0},sort_keys=True))
'''
class CrossProcessMemory(unittest.TestCase):
    def test_restart_and_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            records=[]
            for action in ("write","read","revoke","recheck","tampercheck"):
                env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","SYSTEMDRIVE","TEMP","TMP","TMPDIR","PATH"}}
                p=subprocess.run([sys.executable,"-I","-S","-B","-c",WORKER,directory,action,str(ROOT)],cwd=ROOT,env=env,check=True,text=True,capture_output=True,timeout=15)
                obj=json.loads(p.stdout); self.assertEqual(obj["phase"],action); self.assertIs(obj["historical_identity_proven"],False); self.assertEqual(obj["provider_calls"],0); records.append(obj)
            self.assertEqual(len({r["pid"] for r in records}),5)
            self.assertEqual(len({r["ref"] for r in records}),1)
            for r in records: print(json.dumps(r,sort_keys=True))
if __name__=="__main__": unittest.main(verbosity=2)
