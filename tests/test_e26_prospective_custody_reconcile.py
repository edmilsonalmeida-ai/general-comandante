"""Offline-only contour for P4 RO recovery diagnostic."""
import ast,base64,hashlib,io,json,pathlib,re,stat,subprocess,sys,textwrap,unittest,zipfile
from experimentos.general26.prospective_hold_candidate import reconcile_ro as r

ROOT=pathlib.Path(__file__).resolve().parents[1]
T=ROOT/"experimentos/general26/prospective_hold_candidate/reconcile-ro.yml.example"
ACTIVE=ROOT/".github/workflows/general26-prospective-policy-reconcile-ro-lab.yml"
class Reconcile(unittest.TestCase):
    def setUp(self):
        self.template=T.read_text()
        self.tree=ast.parse(textwrap.dedent(self.template.split("        run: |\n",1)[1]))
        keep={"FILES","FILE_PINS","PACKAGE_PIN","SAFE_ENV"}
        defs={"need","unique","canonical","validate_marker","checked_sources","clean_environment"}
        nodes=[n for n in self.tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in keep)
               or (isinstance(n,ast.FunctionDef) and n.name in defs)]
        self.ns=dict(hashlib=hashlib,io=io,json=json,re=re,stat=stat,zipfile=zipfile,pathlib=pathlib)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),"<offline contour>","exec"),self.ns)
    def test_exact_active_single_ro_only(self):
        self.assertTrue(ACTIVE.is_file())
        self.assertEqual(ACTIVE.read_bytes(),T.read_bytes())
        for forbidden in ("_create_probe_native()","TemporaryDirectory","write_bytes","create_directory(","create_database(","{ secrets."):
            self.assertNotIn(forbidden,self.template)
        source=(ROOT/"experimentos/general26/prospective_hold_candidate/reconcile_ro.py").read_text()
        for forbidden in ("create_directory(","create_database(","allocate_once(","unlink(","mode=rw","old.storage(","old.bound_area("):
            self.assertNotIn(forbidden,source)
        self.assertIn("readonly=True",source)
        self.assertIn("github.run_attempt == '1'",self.template)
        self.assertIn("environment: lab",self.template)
    def test_classification_no_unknown_names_logged(self):
        self.assertEqual(r.classify_names([]),"LEAF_EMPTY")
        self.assertEqual(r.classify_names(["policy.sqlite3"]),"FILE_ONLY")
        self.assertEqual(r.classify_names(["policy.sqlite3","policy.sqlite3-journal"]),"PARTIAL_OR_UNKNOWN_INVENTORY")
        self.assertEqual(r.classify_names(["unrecognized-private-name"]),"PARTIAL_OR_UNKNOWN_INVENTORY")
    def test_strict_marker_and_no_financial_authority(self):
        v=r.report();v.update(stage="DONE",observation="LEAF_ABSENT_TWICE",ancestor_acl_verified=True,runtime_version="3.45.1",runtime_version_match=True)
        validate=self.ns["validate_marker"];canon=self.ns["canonical"]
        self.assertEqual(validate(canon(v)+b"\n"),v)
        for key,value in (("live_authorized",True),("create_retry_authorized",True),("financial_authority",True),
                          ("independent_receipt_verified",True),("target_writes",1),("record_count",1),
                          ("status","PASS"),("runtime_version","private path"),("ancestor_acl_verified",False),
                          ("leaf_acl_verified",True),("observation","UNKNOWN"),("observation","LEAF_PRESENT"),
                          ("observation","LEAF_EMPTY"),("observation","FILE_EMPTY"),("runtime_version_match",False)):
            with self.subTest(key=key),self.assertRaises(PermissionError):validate(canon(dict(v,**{key:value}))+b"\n")
    def test_done_terminal_shapes(self):
        v=r.report();v.update(stage="DONE",ancestor_acl_verified=True,leaf_acl_verified=True,
            runtime_version="3.45.1",runtime_version_match=True,runtime_source_match=True,runtime_options_match=True)
        validate=self.ns["validate_marker"];canon=self.ns["canonical"]
        for obs in ("LEAF_EMPTY","PARTIAL_OR_UNKNOWN_INVENTORY"):
            self.assertEqual(validate(canon(dict(v,observation=obs))+b"\n")["observation"],obs)
        v.update(file_acl_verified=True,file_identity_stable=True,observation="FILE_EMPTY")
        self.assertEqual(validate(canon(v)+b"\n")["observation"],"FILE_EMPTY")
        with self.assertRaises(PermissionError):validate(canon(dict(v,file_identity_stable=False))+b"\n")
        with self.assertRaises(PermissionError):validate(canon(dict(v,observation="FILE_PRESENT_RUNTIME_MISMATCH"))+b"\n")
        self.assertEqual(validate(canon(dict(v,observation="FILE_PRESENT_RUNTIME_MISMATCH",runtime_options_match=False))+b"\n")["observation"],"FILE_PRESENT_RUNTIME_MISMATCH")
    def test_pins_and_in_memory_loader(self):
        paths=self.ns["FILES"];pins=self.ns["FILE_PINS"];data=[(ROOT/p).read_bytes() for p in paths]
        self.assertEqual([hashlib.sha256(b).hexdigest() for b in data],pins)
        self.assertEqual(hashlib.sha256(b"".join(bytes.fromhex(p) for p in pins)).hexdigest(),self.ns["PACKAGE_PIN"])
        boot=[n.value.value for n in ast.walk(self.tree) if isinstance(n,ast.Assign) and
              isinstance(n.targets[0],ast.Name) and n.targets[0].id=="boot"][0]
        # Verify source loader and native platform refusal on disposable Linux, no host access.
        if sys.platform!="win32":
            p=subprocess.run([sys.executable,"-I","-B","-S","-c",boot],capture_output=True,check=False,timeout=20,
                input=json.dumps([base64.b64encode(b).decode("ascii") for b in data]).encode())
            self.assertEqual(p.returncode,0);self.assertEqual(p.stderr,b"")
            m=self.ns["validate_marker"](p.stdout)
            self.assertEqual((m["status"],m["stage"]),("P4_CUSTODY_RECONCILE_STOP_RO","BOOTSTRAP"))
if __name__=="__main__":unittest.main()
