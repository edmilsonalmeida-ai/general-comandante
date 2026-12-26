"""Run GEN2 ring9 with the existing pinned disposable PostgreSQL fixture on CI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import test_general35_gen2_candidate as baseline

REPO = Path(__file__).resolve().parents[1]
RUN = "import runpy,sys;sys.path.insert(0,sys.argv[1]);p=sys.argv[2];sys.argv=[p,'-v'];runpy.run_path(p,run_name='__main__')"

class NativeRing9(unittest.TestCase):
    def test_native(self):
        ci = os.environ.get('CI','').lower() == 'true' or os.environ.get('GITHUB_ACTIONS','').lower() == 'true'
        pgbin = os.environ.get('GENERAL35_TEST_PG_BIN')
        if not pgbin:
            if ci:self.fail('CI requires isolated PostgreSQL; not a skip')
            self.skipTest('local offline: native PostgreSQL unavailable; not a PASS')
        with tempfile.TemporaryDirectory(prefix='gen2-ring9-ci-') as tmp:
            root = Path(tmp);baseline.materialize(root)
            baseline.write(root,'dependencies/core/ring9_runtime.py',(REPO/'core/ring9_runtime.py').read_bytes())
            baseline.write(root,'dependencies/core/ring9_host_readback.py',(REPO/'core/ring9_host_readback.py').read_bytes())
            for name in ('ring9_actor_session.py','ring9_host_session.py'):
                baseline.write(root,'dependencies/core/'+name,(REPO/'core'/name).read_bytes())
            baseline.write(root,'native_ring9.py',(REPO/'experimentos/general35/ring9_candidate/native_fixture.py').read_bytes())
            env = {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':tmp,'GENERAL35_TEST_PG_BIN':str(Path(pgbin).resolve(strict=True))}
            result = subprocess.run([sys.executable,'-I','-B','-c',RUN,tmp,str(root/'native_ring9.py')],env=env,cwd=tmp,capture_output=True,text=True,timeout=150)
            report = result.stdout + result.stderr
            self.assertEqual(result.returncode,0,report)
            self.assertIn('GEN2_RING9_NATIVE_FIXTURE_PASS sessions=27 receipts=162 messages=18 acks=18 memories=9 gen1=77 providers=0 host_readback=verified endpoints=verified',report)
            self.assertNotIn('skipped',report.lower(),report)
            self.assertRegex(report,r'(?m)^OK$')
            print('GEN2_RING9_NATIVE_FIXTURE_PASS sessions=27 receipts=162 messages=18 acks=18 memories=9 gen1=77 providers=0 host_readback=verified endpoints=verified')
if __name__=='__main__':unittest.main()
