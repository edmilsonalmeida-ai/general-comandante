"""Isolated fixtures for the E26 stage-coded native custody diagnostic."""
from pathlib import Path
import subprocess,sys,unittest
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/general26/pilot_stage1_candidate"
SCOPE=ROOT/"experimentos/general26/cache_custody_diagnostic"
class CacheCustodyStageCandidate(unittest.TestCase):
    def test_stage_diagnostic_fixtures(self):
        script=("import sys,runpy;sys.path[:0]=sys.argv[1:4];"
                "sys.argv=[sys.argv[4]];runpy.run_path(sys.argv[0],run_name='__main__')")
        r=subprocess.run([sys.executable,"-I","-B","-c",script,str(ROOT),str(SCOPE/"core"),str(BASE/"core"),
                          str(SCOPE/"tests/test_e26_cache_custody.py")],capture_output=True,text=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("Ran 13 tests",r.stderr)
        self.assertIn("OK",r.stderr)
