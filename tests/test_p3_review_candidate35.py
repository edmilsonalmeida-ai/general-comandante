"""P3 candidate package entry point tests (no native host)."""
import hashlib,importlib.util,copy,os,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
from core.p2_coordinator35 import stable_snapshot
from core.ring9_runtime import digest
from core import p3_review_anchor35 as anchor
ROOT=Path(__file__).resolve().parents[1]
B=ROOT/"experimentos/general35/p3_review_candidate"
class Candidate(unittest.TestCase):
    def test_exact_inverse_projection(self):
        old={"seal":"fixture","old_receipt_count":77,"old_receipt_digest":"f"*64,
            "sessions":[{"session_id":str(i),"agent_id":"old","closed":True} for i in range(46)],
            "receipts":[{"receipt_id":str(i),"recorded_at":"2026-12-28T00:00:00+00:00"} for i in range(271)],
            "messages":[{"message_id":str(i)} for i in range(26)],"acks":[{"message_id":str(i)} for i in range(26)],
            "memories":[{"agent_id":"old","key":str(i),"version":1,"ref":"fixture"} for i in range(47)]}
        old=stable_snapshot(old);new=copy.deepcopy(old)
        for ordinal,role in enumerate(anchor.ROLES):
            sid="new-"+role;aid="actor-"+role;plan=hashlib.sha256(role.encode()).hexdigest()
            keys=["d3scope."+plan+"."+role,"d3result."+plan+"."+role]
            new["sessions"].append({"session_id":sid,"agent_id":aid,"closed":True})
            for n,(action,subject) in enumerate(zip(("open","put_memory","put_memory","close"),(sid,*keys,sid))):
                new["receipts"].append({"receipt_id":role+str(n),"recorded_at":"2026-12-29T03:00:00+00:00","generation":2,"repeated":False,
                    "request_sha256":hashlib.sha256((role+str(n)).encode()).hexdigest(),"session_id":sid,"agent_id":aid,"action":action,"subject":subject})
            for key in keys:new["memories"].append({"agent_id":aid,"key":key,"version":1,"ref":"sha256:"+"b"*64})
        new=stable_snapshot(new)
        with patch.object(anchor,"FINAL",digest(new)),patch.object(anchor,"PILOT2",digest(old)):
            self.assertEqual(anchor.project_ring6(new),old)
            corrupt=copy.deepcopy(new);corrupt["messages"][0]["message_id"]="tampered"
            with patch.object(anchor,"FINAL",digest(stable_snapshot(corrupt))),self.assertRaises(PermissionError):anchor.project_ring6(corrupt)
            corrupt=copy.deepcopy(new)
            next(r for r in corrupt["receipts"] if r.get("receipt_id")=="vigia1")["subject"]="wrong"
            with patch.object(anchor,"FINAL",digest(stable_snapshot(corrupt))),self.assertRaises(PermissionError):anchor.project_ring6(corrupt)
    def test_actor_cli_pin(self):
        import ast
        tree=ast.parse((B/"actor_cli.py").read_text())
        const=next(n for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="MODULES")
        pins=ast.literal_eval(const.value);self.assertEqual(len(pins),12)
        mapped={"core/d3_public_scope35.py":ROOT/"experimentos/general35/g4_pilot_v2_candidate/scope.py",
                "core/d3_public_actor35.py":ROOT/"experimentos/general35/g4_pilot_v2_candidate/actor.py"}
        for _,path,sha in pins:self.assertEqual(hashlib.sha256(mapped.get(path,ROOT/path).read_bytes()).hexdigest(),sha)
        channel=ast.parse((B/"windows_channel.py").read_text())
        const=next(n for n in channel.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="ACTOR_PIN")
        self.assertEqual(ast.literal_eval(const.value),hashlib.sha256((B/"actor_cli.py").read_bytes()).hexdigest())
    @unittest.skipUnless(sys.platform.startswith("linux"),"isolated signed fixture")
    def test_wire(self):
        boot="import sys,runpy,pathlib;root=pathlib.Path(sys.argv[1]);sys.path[:0]=[str(root),str(root/'tests')];target=str(root/'experimentos/general35/p3_review_candidate/test_wire.py');sys.argv=[target,'-v'];runpy.run_path(target,run_name='__main__')"
        p=subprocess.run([sys.executable,"-I","-B","-c",boot,str(ROOT)],cwd=ROOT,env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8"},stdin=subprocess.DEVNULL,capture_output=True,timeout=45,check=False)
        report=(p.stdout+p.stderr).decode("utf-8",errors="replace")
        self.assertEqual(p.returncode,0,report[-9000:]);self.assertIn("Ran 3 tests",report);self.assertIn("OK",report)
if __name__=="__main__":unittest.main()
