"""Protected P3 workflow example verification, entirely offline."""
import ast,hashlib,json,re,unittest
from pathlib import Path
from textwrap import dedent
from core.colony_postgres_broker import canonical
from core import p3_public_review35 as review
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/general35/p3_review_candidate"
def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
class ProtectedExample(unittest.TestCase):
    def setUp(self):
        self.text=(BASE/"workflow.yml.example").read_text(encoding="utf-8")
        self.tree=ast.parse(dedent(self.text.split("        run: |\n",1)[1]))
        keep={"FILES","SOURCE_MAP","PIN","ROLES","FIRST_PIN","STAGES"}
        defs={"check","validate_role","validate_batch","parse"}
        body=[n for n in self.tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in keep) or (isinstance(n,ast.FunctionDef) and n.name in defs)]
        self.ns={"json":json,"re":re};exec(compile(ast.Module(body=body,type_ignores=[]),"<fixture>","exec"),self.ns)
    def test_exact_source_and_approval_pins(self):
        f,m=self.ns["FILES"],self.ns["SOURCE_MAP"]
        self.assertEqual(len(f),106);self.assertEqual(len({m.get(p,p) for p in f}),106)
        self.assertEqual(hashlib.sha256(b"".join(hashlib.sha256((ROOT/m.get(p,p)).read_bytes()).digest() for p in f)).hexdigest(),self.ns["PIN"])
        self.assertNotIn("core/d3_pilot_effect35.py",f)
        self.assertNotIn("core/d3_pilot_public_get35.py",f)
        self.assertNotIn("scripts/general35_g4_pilot_windows.py",f)
        self.assertIn("environment: lab",self.text);self.assertIn("github.run_attempt == '1'",self.text)
        active=ROOT/".github/workflows/general35-p3-review-lab.yml"
        self.assertEqual(active.read_bytes(),(BASE/"workflow.yml.example").read_bytes())
        approval=ast.parse((BASE/"approval.py").read_text())
        scope=next(n for n in approval.body if isinstance(n,ast.FunctionDef) and n.name=="scope_pin")
        env={"hash_obj":digest};exec(compile(ast.Module(body=[scope],type_ignores=[]),"<scope>","exec"),env)
        self.assertIn("# G4_PILOT_SCOPE_SHA256="+env["scope_pin"](),self.text)
        for name in ("launcher.py","boot.py","https.py","approval.py","carry_anchor.py"):
            ast.parse((BASE/name).read_text())
    def test_exact_output_and_stop_prefix(self):
        from types import SimpleNamespace
        records=[];before=self.ns["FIRST_PIN"]
        for n,role in enumerate(self.ns["ROLES"],1):
            h=hashlib.sha256(role.encode()).hexdigest()
            row=dict(status="P3_REVIEW_ROLE_NATIVE_MATCH",ordinal=n,role=role,before_snapshot_sha256=before,new_receipts=3,new_sessions=1,
                new_memory_refs=1,provider_calls=0,actual_get_calls=0,semantic_learning_proven=False,operational_go=False,prior_historical_preserved=77,
                prior_gen2_preserved=295+3*(n-1),actual_actor_channel_verified=True,native_durable_fence_verified=True,audited_receipt_count=16,receipt_bundle_sha256="a"*64,public_manifest_sha256=digest(review.public_manifest()))
            row.update({k:h for k in ("verdict_sha256","final_snapshot_sha256","journal_identity_sha256","journal_chain_sha256","review_sha256","approval_transport_sha256")})
            records.append(row);before=h
        batch=dict(status="P3_REVIEW_BATCH_NATIVE_MATCH",completed_roles=self.ns["ROLES"],new_receipts=6,new_sessions=2,new_memory_refs=2,
            final_snapshot_sha256=before,lease_released=True,prior_historical_preserved=77,prior_gen2_preserved=295,provider_calls=0,actual_get_calls=0,
            operational_go=False,semantic_learning_proven=False,receipt_bundle_sha256="a"*64,audited_receipt_count=16,scope="sanitized_receipt_metadata_integrity_only",raw_receipt_signatures_independently_checked=False)
        def proc(rows,last,rc):
            data=[canonical(x) for x in rows]+[last if type(last) is bytes else canonical(last)]
            return SimpleNamespace(stdout=b"\n".join(data)+b"\n",stderr=b"",returncode=rc)
        self.assertEqual(self.ns["parse"](proc(records,batch,0)),(records,batch,None))
        stop=b"P3_REVIEW_STOP REVIEW_EFFECT RECONCILE_READ_ONLY"
        self.assertEqual(self.ns["parse"](proc(records[:1],stop,1)),(records[:1],None,"REVIEW_EFFECT"))
        bad=[dict(x) for x in records];bad[1]["verdict_sha256"]=bad[0]["verdict_sha256"]
        with self.assertRaises(PermissionError):self.ns["parse"](proc(bad,batch,0))
        bad=[dict(x) for x in records];bad[1]["receipt_bundle_sha256"]="f"*64
        with self.assertRaises(PermissionError):self.ns["parse"](proc(bad,batch,0))
if __name__=="__main__":unittest.main()
