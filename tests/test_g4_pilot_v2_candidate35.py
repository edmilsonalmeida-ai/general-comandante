"""Inactive prospectively bounded G4 Pilot2: pinned package and signed-wire counterproofs."""
import ast,hashlib,os,subprocess,sys,unittest
from pathlib import Path
from textwrap import dedent
ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/"experimentos/general35/d3_public_scope_candidate"
NEW=ROOT/"experimentos/general35/g4_pilot_v2_candidate"
BOOT=("import sys,runpy,pathlib;"
      "root=pathlib.Path(sys.argv[1]);old=pathlib.Path(sys.argv[2]);new=pathlib.Path(sys.argv[3]);"
      "sys.path[:0]=[str(root),str(root/'tests'),str(old/'tests')];"
      "import core,scripts;"
      "core.__path__=[str(old/'core')]+list(core.__path__);"
      "scripts.__path__=[str(old/'scripts')]+list(scripts.__path__);"
      "target=str(new/'test_wire.py');sys.argv=[target,'-v'];runpy.run_path(target,run_name='__main__')")
class Pilot2Candidate(unittest.TestCase):
    def test_package_pins_and_independent_limits(self):
        text=(NEW/"workflow.yml").read_text(encoding="utf-8")
        tree=ast.parse(dedent(text.split("        run: |\n",1)[1]))
        def value(name):
            node=next(n for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name)
            return ast.literal_eval(node.value)
        paths=value("FILES");mapping=value("SOURCE_MAP");pin=value("PIN")
        self.assertEqual(len(paths),101);self.assertEqual(len(set(paths)),101)
        self.assertEqual(hashlib.sha256(b"".join(hashlib.sha256((ROOT/mapping.get(p,p)).read_bytes()).digest() for p in paths)).hexdigest(),pin)
        for p in NEW.glob("*.py"):ast.parse(p.read_text(encoding="utf-8"))
        self.assertIn("MAX_PLAN_TTL=1500",(NEW/"scope.py").read_text())
        self.assertIn("signal.alarm(1300)",(NEW/"actor_cli.py").read_text())
        self.assertIn("threading.Timer(1310,proc.kill)",(NEW/"windows.py").read_text())
        self.assertIn("expires=finish+1500",(NEW/"windows.py").read_text())
        self.assertIn("GENERAL-P2-35-D3-FORRAGEIRAS-PILOT2",(NEW/"journal.py").read_text())
        self.assertNotIn("GENERAL-P2-35-D3-FORRAGEIRAS-PILOT1",(NEW/"journal.py").read_text())
        self.assertIn("BETWEEN 1 AND 120",(ROOT/"sql/general35_send_message.sql").read_text())
        self.assertIn("environment: lab",text);self.assertIn("github.run_attempt == '1'",text)
        active=ROOT/".github/workflows/general35-g4-forrageiras-pilot-v2-lab.yml"
        self.assertEqual(active.read_bytes(),(NEW/"workflow.yml").read_bytes())
    @unittest.skipUnless(sys.platform.startswith("linux"),"isolated signed fixture")
    def test_prospective_wire(self):
        env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8"}
        p=subprocess.run([sys.executable,"-I","-B","-c",BOOT,str(ROOT),str(OLD),str(NEW)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=55,check=False)
        report=(p.stdout+p.stderr).decode("utf-8",errors="replace")
        self.assertEqual(p.returncode,0,report[-8000:])
        self.assertIn("Ran 14 tests",report)
        self.assertIn("test_elapsed_after_commit_is_audit_not_fresh_authority",report)
        self.assertIn("test_tampered_prepared_parameter_denied",report)
        self.assertIn("OK",report)
if __name__=="__main__":unittest.main()
