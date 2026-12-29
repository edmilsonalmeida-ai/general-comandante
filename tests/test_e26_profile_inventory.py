"""Offline/disposable DB proof for bounded profile inventory, never real host files."""
import ast,base64,hashlib,io,json,pathlib,re,sqlite3,stat,subprocess,sys,tempfile,textwrap,types,unittest,zipfile
from contextlib import contextmanager
from unittest.mock import patch
from experimentos.general26.prospective_hold_candidate import profile_inventory as p
from general_executor import legacy_receipts26 as l

ROOT=pathlib.Path(__file__).resolve().parents[1]
T=ROOT/"experimentos/general26/prospective_hold_candidate/profile-inventory.yml.example"
ACTIVE=ROOT/".github/workflows/general26-profile-commitments-readonly-lab.yml"
def fixture():
    stages=[];rows=[]
    manual={"mission":l.M,"request_sha256":"a4f5afc257d6b7cebd1207059d6b0b4805300159e4b8f81c1c3df5218854417d",
        "provider_id":"fixture-manual","model":"deepseek-flash","input_tokens":106,"output_tokens":22,
        "cost_micro_usd":59,"synthetic_reply_verified":True,"followup_question":"quanto?"}
    rows.append((l.M,(3*1048576+12*128+9)//10,59,json.dumps(manual)))
    for n in range(5):
        name=l.STAGE_NAMES[n];paid=n in (1,3);i,o,c={1:(638,151,373),3:(1046,176,525)}.get(n,(1,1,0))
        transport="deepseek" if paid else "codex"
        d={"id":"fixture-stage-"+str(n),"model":"deepseek-flash" if paid else "codex_chatgpt_login",
           "answer":{"etapa":name,"referencia_anterior":l.STAGE_NAMES[n-1] if n else "inicio","decisao":l.STAGE_DECISIONS[n],
             "argumento":"Avalie 01/05/2025 e 10/06/2025 conforme as evidencias.",
             "pergunta":"Qual norma se aplica?" if n<4 else "nenhuma"},
           "input_tokens":i,"output_tokens":o,"cost_micro_usd":c,"etapa":name,"transport":transport,"prompt_sha256":str(n)*64}
        raw=json.dumps(d);stages.append((l.L,n,d["prompt_sha256"],transport,"complete",raw))
        if paid:rows.append((l.L+":"+str(n),(3*1048576+12*384+9)//10,c,raw))
    return rows,stages
class Inventory(unittest.TestCase):
    def test_history_and_separate_pending(self):
        rows,stages=fixture()
        out=p.summarize(rows+[("uncertain",315773,None,None),("other",200,100,"{}")],stages)
        self.assertEqual(out,{"canonical_rows":5,"historical_settled_rows":3,"historical_estimate_micro":957,
            "separate_settled_rows":1,"separate_settled_micro":100,"canonical_pending_rows":1,
            "canonical_pending_reserved_micro":315773,"unclassified_rows":1})
        for bad in (rows[:-1],rows+[rows[0]],rows+[("x",0,None,None)],rows+[("x",100,-1,"{}")],
                    rows+[("x",100,101,"{}")],rows+[("x",100,None,"{}")],rows+[("x",True,None,None)],
                    rows+[("x",2000000,None,None),("y",1,None,None)],
                    rows+[("x"+str(n),1,None,None) for n in range(126)]):
            with self.subTest(length=len(bad)),self.assertRaises(PermissionError):p.summarize(bad,stages)
    def test_existing_sqlite_ro_and_schema_cap(self):
        rows,stages=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/"fixture.sqlite3"
            db=sqlite3.connect(path)
            db.executescript("CREATE TABLE config(id INTEGER PRIMARY KEY,cap INTEGER); INSERT INTO config VALUES(1,2000000);"
                "CREATE TABLE calls(id TEXT PRIMARY KEY,reserved INTEGER,actual INTEGER,receipt TEXT);"
                "CREATE TABLE l4_steps(mission TEXT,step INTEGER,digest TEXT,transport TEXT,state TEXT,receipt TEXT,PRIMARY KEY(mission,step));")
            db.executemany("INSERT INTO calls VALUES(?,?,?,?)",rows)
            db.executemany("INSERT INTO l4_steps VALUES(?,?,?,?,?,?)",stages)
            db.commit();db.close();before=path.read_bytes()
            ro=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,isolation_level=None)
            try:out,proof=p.sqlite_snapshot(ro)
            finally:ro.close()
            self.assertEqual(out["historical_estimate_micro"],957)
            self.assertRegex(proof,"^[a-f0-9]{64}$")
            self.assertEqual(path.read_bytes(),before)
            for sql in ("UPDATE config SET cap=1","UPDATE config SET cap=2000000; CREATE TABLE other(x)"):
                db=sqlite3.connect(path);db.executescript(sql);db.commit();db.close()
                ro=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,isolation_level=None)
                try:
                    with self.assertRaises(PermissionError):p.sqlite_snapshot(ro)
                finally:ro.close()
    def test_lexical_only_and_pending_flags(self):
        self.assertEqual(p.location(json.dumps({"system":"GENERAL","ledger_path":str(p.CACHE)}).encode(),r"C:\Users\Fixture"),"RUNNER_CACHE")
        self.assertEqual(p.location(json.dumps({"system":"GENERAL","ledger_path":r"C:\Users\Fixture\general-completion-research\ledger.jsonl"}).encode(),r"C:\Users\Fixture"),"PROFILE")
        for z in (b'{"system":"GENERAL","system":"GENERAL"}',b'{}',b'{"system":"OTHER"}',
                  json.dumps({"system":"GENERAL","ledger_path":r"C:\foo\..\general-completion-research\ledger.jsonl"}).encode()):
            with self.assertRaises((PermissionError,ValueError)):p.location(z,r"C:\Users\Fixture")
        self.assertTrue(p.mission_state(b'{"pending":true}'));self.assertFalse(p.mission_state(b'{"pending":false}'))
        for z in (b'{}',b'{"pending":0}',b'{"pending":null}',b'{"pending":true,"pending":false}'):
            with self.assertRaises(PermissionError):p.mission_state(z)
        for name in ("..","bad/child","bad\\child","a:stream","bad.","","NUL","COM1.txt"):
            self.assertFalse(p.valid_name(name))
    def test_existing_lock_no_write_no_create_and_busy(self):
        class API:
            @contextmanager
            def hold(self,path,code):yield None
            def metadata(self,h):return {"attributes":0,"volume":1,"file_id":"1"*32,"nlink":1,"size":1}
        calls=[]
        def locking(fd,op,n):calls.append((op,n))
        def busy(fd,op,n):raise OSError("fixture busy")
        module=types.SimpleNamespace(LK_NBLCK=1,LK_UNLCK=2,locking=locking,get_osfhandle=lambda fd:fd)
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/"fixture.lock";path.write_bytes(b"0")
            with patch.dict(sys.modules,{"msvcrt":module}):
                with p.held_lock(path,(1,"1"*32),API(),1):pass
                self.assertEqual(calls,[(1,1),(2,1)]);self.assertEqual(path.read_bytes(),b"0")
                with self.assertRaises(PermissionError):
                    with p.held_lock(path,(1,"2"*32),API(),1):pass
                missing=path.with_name("absent")
                with self.assertRaises(FileNotFoundError):
                    with p.held_lock(missing,(1,"1"*32),API(),1):pass
                self.assertFalse(missing.exists())
                module.locking=busy
                with self.assertRaises(OSError):
                    with p.held_lock(path,(1,"1"*32),API(),1):pass
                self.assertEqual(path.read_bytes(),b"0")
    def test_template_pins_markers_and_loader(self):
        source=T.read_text();self.assertEqual(T.read_bytes(),ACTIVE.read_bytes())
        tree=ast.parse(textwrap.dedent(source.split("        run: |\n",1)[1]))
        keep={"FILES","FILE_PINS","PACKAGE_PIN"}
        defs={"need","unique","canonical","validate_marker","regular_member","checked_sources"}
        body=[n for n in tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in keep)
              or (isinstance(n,ast.FunctionDef) and n.name in defs)]
        ns=dict(hashlib=hashlib,io=io,json=json,re=re,stat=stat,zipfile=zipfile)
        exec(compile(ast.Module(body=body,type_ignores=[]),"<offline>","exec"),ns)
        data=[(ROOT/x).read_bytes() for x in ns["FILES"]]
        pins=ns["FILE_PINS"];self.assertEqual([hashlib.sha256(x).hexdigest() for x in data],pins)
        sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,timeout=10).decode().strip()
        archive=subprocess.check_output(["git","archive","--format=zip","--prefix=general-comandante-"+sha+"/","HEAD","--",*ns["FILES"]],cwd=ROOT,timeout=30)
        self.assertEqual(ns["checked_sources"](archive,sha),data)
        m=p.report();m.update(stage="DONE",legacy_location_class="RUNNER_CACHE",canonical_rows=3,historical_settled_rows=3,
            historical_estimate_micro=957,pilot_observation="ABSENT_TWICE",scope_inventory_sha256="a"*64,
            ancestor_acl_verified=True,lock_verified=True,file_identity_stable=True,complete_profile_snapshot=True)
        canon=ns["canonical"];validate=ns["validate_marker"];self.assertEqual(validate(canon(m)+b"\n"),m)
        for key,val in (("inventory_unresolved",False),("complete_current_writers",True),("live_authorized",True),("cache_content_read",True),
                        ("new_spend_micro",1),("scope_inventory_sha256",None),("canonical_rows",2),("lock_verified",False),
                        ("pilot_observation","ABSENT_OBSERVED"),("mission_unknown_count",1),("target_writes",1)):
            with self.subTest(key=key),self.assertRaises(PermissionError):validate(canon(dict(m,**{key:val}))+b"\n")
        boot=[n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="boot"][0]
        if sys.platform!="win32":
            r=subprocess.run([sys.executable,"-I","-B","-S","-c",boot],input=json.dumps([base64.b64encode(x).decode("ascii") for x in data]).encode(),
                capture_output=True,timeout=20)
            self.assertEqual(r.returncode,0);self.assertEqual(r.stderr,b"")
            marker=validate(r.stdout);self.assertEqual((marker["status"],marker["stage"]),("E26_PROFILE_INVENTORY_STOP_RO","BOOTSTRAP"))
    def test_static_no_target_write_or_cache_follow(self):
        source=(T.parent/"profile_inventory.py").read_text()
        self.assertIn('path.open("r+b")',source);self.assertIn("LK_NBLCK",source);self.assertIn("?mode=ro",source)
        for term in ('create_directory(','create_database(','allocate_once(','mode=rw','unlink(','write_bytes(','old.storage(',
                     'path.open("a+b")','CACHE.resolve(','Path(cfg["ledger_path"]).resolve('):
            self.assertNotIn(term,source)
if __name__=="__main__":unittest.main()
