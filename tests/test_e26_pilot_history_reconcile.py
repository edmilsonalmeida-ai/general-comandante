"""Run the isolated read-only E26 reconciliation fixture; never on the host."""
from pathlib import Path
import subprocess,sys,unittest
ROOT=Path(__file__).resolve().parents[1]
SCOPE=ROOT/"experimentos/general26/pilot_stage1_candidate"
class HistoryProbeCandidate(unittest.TestCase):
    def test_only_fixture_predicates(self):
        script=("import sys,runpy; sys.path[:0]=sys.argv[1:3]; "
                "sys.argv=[sys.argv[3]]; runpy.run_path(sys.argv[0],run_name='__main__')")
        r=subprocess.run([sys.executable,"-I","-B","-c",script,str(ROOT),str(SCOPE/"core"),
                          str(SCOPE/"tests/test_e26_pilot_history_probe.py")],capture_output=True,text=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("Ran 10 tests",r.stderr)
        self.assertIn("OK",r.stderr)
