"""Isolated fixtures for the E26 cache custody candidate; no host calls."""
from pathlib import Path
import subprocess,sys,unittest
ROOT=Path(__file__).resolve().parents[1]
SCOPE=ROOT/"experimentos/general26/pilot_stage1_candidate"
class CacheCustodyCandidate(unittest.TestCase):
    def test_cache_custody_fixtures(self):
        script=("import sys,runpy; sys.path[:0]=sys.argv[1:3]; "
                "sys.argv=[sys.argv[3]]; runpy.run_path(sys.argv[0],run_name='__main__')")
        r=subprocess.run([sys.executable,"-I","-B","-c",script,str(ROOT),str(SCOPE/"core"),
                          str(SCOPE/"tests/test_e26_cache_custody.py")],capture_output=True,text=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("Ran 10 tests",r.stderr)
        self.assertIn("OK",r.stderr)
