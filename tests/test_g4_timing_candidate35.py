"""Inactive native timing candidate; package pins and signed no-effect fixture."""
import ast,hashlib,json,os,re,subprocess,sys,unittest
from pathlib import Path
from textwrap import dedent

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/"experimentos/general35/d3_public_scope_candidate"
NEW=ROOT/"experimentos/general35/g4_late_sign_candidate"
BOOT=("import sys,runpy,pathlib;"
      "root=pathlib.Path(sys.argv[1]);old=pathlib.Path(sys.argv[2]);new=pathlib.Path(sys.argv[3]);"
      "sys.path[:0]=[str(root),str(root/'tests'),str(old/'tests')];"
      "import core,scripts;"
      "core.__path__=[str(old/'core')]+list(core.__path__);"
      "scripts.__path__=[str(old/'scripts')]+list(scripts.__path__);"
      "target=str(new/'timing_test_wire.py');sys.argv=[target,'-v'];runpy.run_path(target,run_name='__main__')")

class TimingCandidate(unittest.TestCase):
    def test_pinned_inactive_package(self):
        text=(NEW/"workflow.yml").read_text(encoding="utf-8")
        body=dedent(text.split("        run: |\n",1)[1])
        tree=ast.parse(body)
        def value(name):
            node=next(n for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name)
            return ast.literal_eval(node.value)
        paths=value("FILES");mapping=value("SOURCE_MAP");pin=value("PIN")
        self.assertEqual(len(paths),len(set(paths)))
        self.assertEqual(len(paths),100)
        data=[(ROOT/mapping.get(p,p)).read_bytes() for p in paths]
        self.assertEqual(hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in data)).hexdigest(),pin)
        self.assertNotIn("core/d3_pilot_effect35.py",paths)
        self.assertNotIn("core/d3_pilot_public_get35.py",paths)
        self.assertNotIn("core/d3_pilot_journal35.py",paths)
        self.assertIn("core/d3_pilot_timing35.py",paths)
        for name in ("timing.py","timing_journal.py","timing_approval.py","timing_https.py","timing_windows.py","timing_boot.py","timing_test_wire.py"):
            ast.parse((NEW/name).read_text(encoding="utf-8"))
        journal=(NEW/"timing_journal.py").read_text(encoding="utf-8")
        self.assertIn("GENERAL-P2-35-D3-FORRAGEIRAS-TIMING1",journal)
        self.assertNotIn("GENERAL-P2-35-D3-FORRAGEIRAS-PILOT1",journal)
        self.assertIn("environment: lab",text)
        self.assertIn("cancel-in-progress: false",text)
        self.assertIn("github.run_attempt == '1'",text)
        self.assertIn("general35-g4-open-timing-lab.yml",text)
        # Only the byte-identical independently reviewed workflow may be promoted.
        active=ROOT/".github/workflows/general35-g4-open-timing-lab.yml"
        self.assertEqual(active.read_bytes(),(NEW/"workflow.yml").read_bytes())
    @unittest.skipUnless(sys.platform.startswith("linux"),"isolated disposable fixture")
    def test_timing_signed_open_no_effect(self):
        env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8"}
        child=subprocess.run([sys.executable,"-I","-B","-c",BOOT,str(ROOT),str(OLD),str(NEW)],
            cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=45,check=False)
        report=(child.stdout+child.stderr).decode("utf-8",errors="replace")
        self.assertEqual(child.returncode,0,report[-6000:])
        self.assertIn("Ran 4 tests",report)
        self.assertIn("OK",report)
if __name__=="__main__":unittest.main()
