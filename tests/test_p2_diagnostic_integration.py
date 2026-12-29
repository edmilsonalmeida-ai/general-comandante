"""Pure diagnostic integration controls; no Windows, actual DB or credentials."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/winbridge01/p2_diag_integration_candidate"
EXAMPLE=BASE/"general26-p2-handoff-diagnostic-v2-lab.yml.example"

PROBE=r'''
import sys,io,types,os,json,hashlib
from pathlib import Path
from unittest.mock import patch,MagicMock
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1]).parent),sys.argv[2]]
import diagnostic as d
import producer_lease_v2 as first
assert Path(first.__file__).resolve().parent==Path(sys.argv[1])
assert list(d.ORDER)[7:12]==[d.Stage.DESTINATION,d.Stage.DRIVER,d.Stage.TLS_CONNECT,d.Stage.CONNECTED,d.Stage.PERMIT_CALL]
assert d.exit_code(-1073741819)=="0xC0000005"
assert d.exit_code(3221225477)=="0xC0000005"
assert d.exit_code(-1)=="0xFFFFFFFF"
assert d.exit_code(1)=="0x00000001"
for x in (True,2**32,-2**31-1,None,"0xC0000005"):
    assert d.exit_code(x)=="UNKNOWN"
for stage in ("PARENT_READY_CHECK","PARENT_KILL","PARENT_READBACK","PARENT_POST_FENCE"):
    report=d.safe_report(d.WorkerStop(stage,-1073741819,"KILLED_AFTER_READY",("WORKER_READY","UNKNOWN","UNKNOWN")))
    assert report.endswith("WORKER_LAST=WORKER_READY") and "0xC0000005" in report
    assert d.parse_report(("P2_LAB_STOP "+report+"\n").encode())=="P2_LAB_STOP "+report
for bad in (b"P2_LAB_STOP PRIVATE_SECRET\n",b"P2_LAB_STOP WORKER_READY_RECONCILE EXIT=1 EXIT_KIND=EXITED SQLSTATE=P0001 ONCE=ONCE_PERMIT_DENIED WORKER_LAST=WORKER_READY\n",
            b"P2_LAB_STOP WORKER_READY_RECONCILE EXIT=0xFFFFFFFF EXIT_KIND=SECRET SQLSTATE=P0001 ONCE=ONCE_PERMIT_DENIED WORKER_LAST=WORKER_READY\n",
            b"P2_LAB_STOP WORKER_READY_RECONCILE EXIT=0xFFFFFFFF EXIT_KIND=EXITED SQLSTATE=08006 ONCE=ONCE_PERMIT_DENIED WORKER_LAST=WORKER_READY\n",
            b"P2_LAB_STOP WORKER_READY_RECONCILE EXIT=0xFFFFFFFF EXIT_KIND=EXITED SQLSTATE=P0001 ONCE=UNKNOWN WORKER_LAST=SECRET\n"):
    assert d.parse_report(bad) is None
# Strict canonical success envelope; mutation cannot release a checkpoint.
public="a"*64
good={"status":"PRODUCER_INTERRUPTED","checkpoint_sha256":"b"*64,
      "producer_lease_sha256":"c"*64,"producer_key_sha256":hashlib.sha256(bytes.fromhex(public)).hexdigest(),
      "producer_public_hex":public,"effects":0,"provider_calls":0}
def wire(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=True)+"\n").encode("ascii")
assert d.parse_success(wire(good),public)==good
assert d.parse_success(wire(good).replace(b"\n",b"\r\n"),public)==good
for change in ({"effects":False},{"provider_calls":False},{"effects":0.0},
               {"provider_calls":"0"},{"status":"PASS"}, {"extra":"SECRET"},
               {"checkpoint_sha256":"0"*64},{"producer_lease_sha256":"0"*64},
               {"producer_key_sha256":"d"*64},{"producer_public_hex":"e"*64},
               {"checkpoint_sha256":42},{"producer_lease_sha256":"A"*64}):
    assert d.parse_success(wire(dict(good,**change)),public) is None
for raw in (wire(good)[:-1],b" "+wire(good),wire(good)+b"extra",
            wire(good).replace(b'"effects": 0',b'"effects": 0, "effects": 0'),
            wire(good).replace(b': ',b':')):
    assert d.parse_success(raw,public) is None
assert d.parse_success(wire(good),"0"*64) is None
# Mock connection object only. Actual dedicated idle check, no SQL.
try:
    from psycopg.pq import TransactionStatus
except ImportError:
    # No driver installed: stub only the idle/in-transaction enum used by the mock.
    from types import SimpleNamespace, ModuleType
    TransactionStatus = SimpleNamespace(IDLE=0, INTRANS=2)
    _pg = ModuleType("psycopg"); _pq = ModuleType("psycopg.pq")
    _pq.TransactionStatus = TransactionStatus; _pg.pq = _pq
    sys.modules.setdefault("psycopg", _pg); sys.modules.setdefault("psycopg.pq", _pq)
host="fixture.invalid"
def conn_fixture():
    con=MagicMock()
    con.pgconn.ssl_in_use=True
    con.info.host=host;con.info.port=5432;con.info.user=first.ROLE;con.info.dbname="general_lab"
    con.autocommit=True;con.info.transaction_status=TransactionStatus.IDLE
    return con
seen_connected=[]
con=conn_fixture()
assert first.connected_or_close(con,host,seen_connected.append) is con
assert seen_connected==[d.Stage.CONNECTED]
con.close.assert_not_called();con.execute.assert_not_called()
for path,value in (("pgconn.ssl_in_use",False),("pgconn.ssl_in_use",1),
                   ("info.host","wrong.invalid"),("info.port",5433),("info.port",True),
                   ("info.dbname","wrong"),("info.user","wrong"),("autocommit",False),
                   ("info.transaction_status",TransactionStatus.INTRANS)):
    con=conn_fixture();parent,_,leaf=path.rpartition(".")
    setattr(getattr(con,parent) if parent else con,leaf,value)
    seen_connected.clear()
    try:
        first.connected_or_close(con,host,seen_connected.append)
    except PermissionError: pass
    else: raise AssertionError("invalid connection accepted")
    assert not seen_connected
    con.close.assert_called_once();con.execute.assert_not_called()
# Mock only; no driver, connection or SQL.
seen=[]
job={"id":"fixture","request_digest":"a"*64}
key=MagicMock();key.sign.return_value=b"s"*64
pub=b"a"*32
env={"P2_EPOCH":"a","P2_SEAL":"b","P2_QUEUE_INSTANCE":"c","P2_GENERATION":"1","P2_PRODUCER_PUBLIC":pub.hex()}
def fail(stage):
    stage(d.Stage.DRIVER)
    stage(d.Stage.TLS_CONNECT)
    raise RuntimeError("fixture")
with patch.dict(os.environ,env,clear=True),patch.object(first,"challenge",return_value=b"fixture"),patch.object(first,"verify_proof"),patch.object(first,"connect_once",side_effect=fail):
    try: first.reserve(job,key,pub,seen.append)
    except RuntimeError: pass
    else: raise AssertionError("unexpected success")
assert seen==[d.Stage.PROOF,d.Stage.DESTINATION,d.Stage.DRIVER,d.Stage.TLS_CONNECT]
# Simulated connection succeeded, permit call then transaction uncertain.
import hashlib
conn=MagicMock();conn.info.user=first.ROLE;conn.info.dbname="general_lab"
conn.execute.return_value.fetchone.return_value=(hashlib.sha256(b"s"*64).hexdigest(),)
conn.transaction.return_value.__exit__.side_effect=RuntimeError("commit unknown")
holder=MagicMock();holder.__enter__.return_value=conn
def connected(stage):
    stage(d.Stage.DRIVER);stage(d.Stage.TLS_CONNECT);stage(d.Stage.CONNECTED)
    return holder
seen.clear()
with patch.dict(os.environ,env,clear=True),patch.object(first,"challenge",return_value=b"fixture"),patch.object(first,"verify_proof"),patch.object(first,"_dedicated"),patch.object(first,"connect_once",side_effect=connected):
    try: first.reserve(job,key,pub,seen.append)
    except RuntimeError: pass
    else: raise AssertionError("uncertain commit accepted")
assert seen==[d.Stage.PROOF,d.Stage.DESTINATION,d.Stage.DRIVER,d.Stage.TLS_CONNECT,d.Stage.CONNECTED,d.Stage.PERMIT_CALL,d.Stage.COMMIT_PENDING]
assert conn.execute.call_count==2
'''

class TestDiagnosticIntegration(unittest.TestCase):
    def test_protocol(self):
        proc=subprocess.run([sys.executable,"-I","-B","-c",PROBE,str(BASE),str(ROOT)],
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
        self.assertEqual(proc.returncode,0,proc.stderr.decode("utf-8","replace"))
    def test_exact_template_inactive_and_scope(self):
        text=EXAMPLE.read_text()
        self.assertIn("workflow_dispatch:",text)
        self.assertNotIn("pull_request:",text)
        self.assertIn("needs.produce_windows.result == 'success'",text)
        self.assertIn("environment: lab",text)
        self.assertIn("github.run_attempt == '1'",text)
        self.assertIn("if-no-files-found: error",text)
        self.assertIn('msg = parse_report(result.stdout)',text)
        self.assertIn('record = parse_success(result.stdout,env["P2_PRODUCER_PUBLIC"])',text)
        self.assertNotIn('re.fullmatch(rb"P2_LAB_STOP',text)
        self.assertEqual((ROOT/".github/workflows/general26-p2-handoff-diagnostic-v2-lab.yml").read_bytes(),
                         EXAMPLE.read_bytes())
        pins=json.loads(text.split("PINS = ",1)[1].splitlines()[0])
        self.assertEqual(len(pins),22)
        for name,digest in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),digest)
        old=(ROOT/".github/workflows/general26-p2-handoff-real-v2-lab.yml").read_text()
        self.assertEqual(text.split("  recover_cloud_v2:",1)[1].replace("needs.produce_windows.result == 'success' && ",""),
                         old.split("  recover_cloud_v2:",1)[1])
        body=text.split("        run: |\n",1)[1].split("      - name: Publicar somente",1)[0]
        compile(textwrap.dedent(body),"inert-workflow-step","exec")
        # Exact Windows staging layout test with guarded CLI on unapproved host.
        name="experimentos/winbridge01/p2_diag_integration_candidate/p2_handoff_real_v2.py.example"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for path,digest in pins.items():
                raw=(ROOT/path).read_bytes()
                self.assertLess(len(raw),131072)
                target=root/(path[:-8] if path==name else path)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(raw)
            for pkg in ("core","scripts","experimentos","experimentos/winbridge01",
                        "experimentos/general35","experimentos/general35/g4_signed_tls_candidate"):
                (root/pkg/"__init__.py").touch(exist_ok=False)
            script=root/name[:-8]
            compile(script.read_bytes(),"candidate","exec")
            # No authority & no env inputs. On Linux this stops before effects.
            process=subprocess.run([sys.executable,"-I","-B",str(script),"produce","--folder","unused","--key-file","unused"],cwd=root,
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,timeout=30)
            self.assertEqual(process.returncode,1,process.stderr.decode("utf-8","replace"))
            self.assertEqual(process.stdout.strip(),b"P2_LAB_STOP PARENT_CONTEXT")
            self.assertFalse((root/"unused").exists())

    def test_all_p2_maps_preserve_strict_channel_binding(self):
        # Single consolidated security/pin fence. Reverting policy or pinning
        # an unreviewed weakened producer must fail independently of CI scope.
        producer="experimentos/winbridge01/p2_diag_integration_candidate/producer_lease_v2.py"
        exact="f213658896d54e976a376989e82e05c34283f29ec8daa9bf792650206a79c671"
        raw=(ROOT/producer).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),exact)
        tree=ast.parse(raw)
        connect=[node for node in ast.walk(tree) if isinstance(node,ast.Call)
                 and isinstance(node.func,ast.Attribute) and node.func.attr=="connect"
                 and isinstance(node.func.value,ast.Name) and node.func.value.id=="psycopg"]
        self.assertEqual(len(connect),1)
        options={kw.arg:ast.literal_eval(kw.value) for kw in connect[0].keywords
                 if kw.arg in {"channel_binding","sslmode"}}
        self.assertEqual(options,{"channel_binding":"require","sslmode":"verify-full"})
        specs=(
            ("p2_diag_integration_candidate","general26-p2-handoff-diagnostic-v2-lab.yml",22,False),
            ("p2_connection_comparator_candidate","general26-p2-connection-comparator-lab.yml",23,True),
            ("p2_temp_role_auth_candidate","general26-p2-temp-role-auth-lab.yml",24,True),
        )
        for directory,name,count,manifest in specs:
            base=ROOT/"experimentos/winbridge01"/directory
            active=(ROOT/".github/workflows"/name).read_bytes()
            self.assertEqual(active,(base/(name+".example")).read_bytes(),name)
            pins=json.loads(active.decode("utf-8").split("PINS = ",1)[1].splitlines()[0])
            self.assertEqual(len(pins),count)
            self.assertEqual(pins[producer],exact)
            if manifest:
                self.assertEqual(pins,json.loads((base/"source_pins.json").read_text()))
            for path,stamp in pins.items():
                self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),stamp,path)
