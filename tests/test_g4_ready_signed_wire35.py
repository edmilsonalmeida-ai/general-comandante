"""Execute the prospective G4 signed-wire fixture in a fresh disposable interpreter."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/"experimentos/general35/d3_public_scope_candidate"
NEW=ROOT/"experimentos/general35/g4_late_sign_candidate"
BOOT=("import sys,runpy,pathlib;"
      "root=pathlib.Path(sys.argv[1]);old=pathlib.Path(sys.argv[2]);new=pathlib.Path(sys.argv[3]);"
      "sys.path[:0]=[str(root),str(root/'tests'),str(old/'tests')];"
      "import core,scripts;"
      "core.__path__=[str(old/'core')]+list(core.__path__);"
      "scripts.__path__=[str(old/'scripts')]+list(scripts.__path__);"
      "target=str(new/'test_wire.py');sys.argv=[target,'-v'];"
      "runpy.run_path(target,run_name='__main__')")

class ProspectiveG4Wire(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"),"disposable signed fixture")
    def test_signed_wire(self):
        self.assertTrue((NEW/"test_wire.py").is_file())
        env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8"}
        child=subprocess.run([sys.executable,"-I","-B","-c",BOOT,str(ROOT),str(OLD),str(NEW)],
            cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=45,check=False)
        report=(child.stdout+child.stderr).decode("utf-8",errors="replace")
        self.assertEqual(child.returncode,0,report[-6000:])
        self.assertIn("Ran 9 tests",report)
        self.assertIn("test_expired_after_pending_no_transaction",report)
        self.assertIn("test_lease_lost_after_pending",report)
        self.assertIn("OK",report)

if __name__=="__main__":unittest.main()
