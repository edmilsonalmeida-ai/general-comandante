"""Offline contour tests of protected YAML; no network, subprocess or Win32."""
import ast,hashlib,io,json,pathlib,re,stat,textwrap,unittest,zipfile
from pathlib import Path
from experimentos.general26.prospective_hold_candidate import custody_probe as probe

ROOT=Path(__file__).resolve().parents[1]
T=ROOT/"experimentos/general26/prospective_hold_candidate/workflow.yml.example"
ACTIVE=ROOT/".github/workflows/general26-prospective-policy-probe-lab.yml"
class Template(unittest.TestCase):
    def setUp(self):
        self.source=T.read_text()
        tree=ast.parse(textwrap.dedent(self.source.split("        run: |\n",1)[1]))
        keep={"FILES","FILE_PINS","PACKAGE_PIN","SAFE_ENV","EXPECTED","WORKFLOW_REF"}
        defs={"need","unique","canonical","validate_marker","checked_sources","clean_environment"}
        body=[n for n in tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in keep)
              or (isinstance(n,ast.FunctionDef) and n.name in defs)]
        self.ns=dict(hashlib=hashlib,io=io,json=json,pathlib=pathlib,re=re,stat=stat,zipfile=zipfile)
        exec(compile(ast.Module(body=body,type_ignores=[]),"<offline contour>","exec"),self.ns)
    def test_template_exact_active_fixed_owner_and_no_secrets(self):
        self.assertTrue(ACTIVE.is_file())
        self.assertEqual(ACTIVE.read_bytes(),T.read_bytes())
        for term in ("workflow_dispatch:","permissions: {}","environment: lab","timeout-minutes: 5","github.run_attempt == '1'"):
            self.assertIn(term,self.source)
        self.assertNotIn("${{ secrets.",self.source);self.assertNotIn("actions/checkout@",self.source)
        self.assertEqual(self.source.count("_create_probe_native()"),1)
        self.assertNotIn("_verify_probe_native(",self.source)
        self.assertIn('/"Programs"/"Python"/"Python311"/"python.exe"',self.source)
        self.assertIn("sys.flags.optimize==0",self.source)
        self.assertIn("sys.version_info[:2]==(3,11)",self.source)
        self.assertEqual(self.ns["EXPECTED"]["GITHUB_ACTOR_ID"],"334182461")
        self.assertEqual(self.ns["EXPECTED"]["GITHUB_REPOSITORY_ID"],"1389293938")
        self.assertEqual(self.ns["EXPECTED"]["RUNNER_NAME"],"GENERAL-LAB-WINDOWS")
    def archive(self,*,mutate=None):
        sha="a"*40;files=self.ns["FILES"]
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            for n,rel in enumerate(files):
                info=zipfile.ZipInfo("general-comandante-"+sha+"/"+rel)
                info.external_attr=(0o100644 if mutate!="symlink" or n else 0o120777)<<16
                data=(ROOT/rel).read_bytes()
                if mutate=="tamper" and n==0:data+=b"#bad"
                if mutate!="missing" or n:z.writestr(info,data)
        return buf.getvalue(),sha
    def test_package_pins_and_rejections(self):
        raw,sha=self.archive()
        self.assertEqual(self.ns["checked_sources"](raw,sha),[(ROOT/path).read_bytes() for path in self.ns["FILES"]])
        for change in ("tamper","missing","symlink"):
            with self.subTest(change=change),self.assertRaises(PermissionError):
                self.ns["checked_sources"](*self.archive(mutate=change))
    def test_clean_environment_drops_all_secret_names(self):
        source={k:"C:/fixture" for k in self.ns["SAFE_ENV"]}
        source.update(GENERAL_LAB_OWNER_PASSWORD="fixture-secret",PGPASSWORD="fixture-secret",
                      NEON_API_KEY="fixture-secret",DEEPSEEK_API_KEY="fixture-secret",GITHUB_TOKEN="fixture-secret")
        out=self.ns["clean_environment"](source)
        self.assertEqual(set(out),probe.SAFE_ENV)
        self.assertNotIn("fixture-secret",json.dumps(out))
        self.assertTrue(out["PATH"].endswith("System32"))
        del source["SYSTEMROOT"]
        with self.assertRaises(PermissionError):self.ns["clean_environment"](source)
    def test_marker_strict_fail_closed(self):
        valid={"status":"PROSPECTIVE_POLICY_PROBE_CUSTODY_MATCH_ONLY","policy_sha256":"a"*64,"store_identity_sha256":"b"*64,
            "inventory_sha256":probe.UNKNOWN_INVENTORY,"inventory_unresolved":True,"record_count":1,"bounded_projection_micro":0,
            "native_probe_custody_verified":True,"billing_reconciled":False,"credential_binding_proven":False,
            "financial_authority":False,"live_authorized":False,"provider_calls":0,"new_spend_micro":0}
        raw=self.ns["canonical"](valid)+b"\n"
        self.assertEqual(self.ns["validate_marker"](raw),valid)
        for field,value in (("provider_calls",1),("new_spend_micro",1),("live_authorized",True),("inventory_unresolved",False),
                            ("record_count",True),("policy_sha256","0"*64),("bounded_projection_micro",1),("financial_authority",True)):
            with self.subTest(field=field),self.assertRaises(PermissionError):
                self.ns["validate_marker"](self.ns["canonical"](dict(valid,**{field:value}))+b"\n")
        with self.assertRaises(PermissionError):self.ns["validate_marker"](raw+b"\n")
if __name__=="__main__":unittest.main()
