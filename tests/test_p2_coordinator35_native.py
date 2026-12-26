"""Disposable native PostgreSQL coordinator test. Never actual GENERAL LAB."""
import os
from pathlib import Path
import subprocess,sys,tempfile,unittest
import test_general35_gen2_candidate as baseline

REPO=Path(__file__).resolve().parents[1]
RUN="import runpy,sys;sys.path.insert(0,sys.argv[1]);p=sys.argv[2];sys.argv=[p,'-v'];runpy.run_path(p,run_name='__main__')"

class NativeP2Coordinator(unittest.TestCase):
    def test_native(self):
        ci=os.environ.get('CI','').lower()=='true' or os.environ.get('GITHUB_ACTIONS','').lower()=='true'
        pgbin=os.environ.get('GENERAL35_TEST_PG_BIN')
        if not pgbin:
            if ci:self.fail('CI requires isolated PostgreSQL; not a skip')
            self.skipTest('local native PostgreSQL unavailable; not a PASS')
        with tempfile.TemporaryDirectory(prefix='gen2-p2-coordinator-ci-') as tmp:
            root=Path(tmp);baseline.materialize(root)
            for name in ('ring9_runtime','ring9_host_readback','ring9_actor_session','ring9_host_session',
                         'p2_assessment35','p2_solver35','p2_delivery35','p2_delivery_actor35','p2_capture35',
                         'colony_content_resolver35','p2_channel_actor35','p2_coordinator35','p2_journal35'):
                path='dependencies/core/'+name+'.py'
                raw=(REPO/'core'/(name+'.py')).read_bytes()
                if (root/path).exists():self.assertEqual((root/path).read_bytes(),raw)
                else:baseline.write(root,path,raw)
            baseline.write(root,'p2_coord_fixture.py',(REPO/'tests/fixtures/p2_coordinator35_fixture.py').read_bytes())
            src=(REPO/'experimentos/general35/ring9_candidate/native_fixture.py').read_text()
            needle="                        self.assertEqual(len(verified_snapshot()['receipts']),162)"
            self.assertEqual(src.count(needle),1)
            extension="""
                        from p2_coord_fixture import run_native_fixture
                        from core.ring9_host_readback import LOCK_QUERY as P2_LOCK_QUERY
                        run_native_fixture(self,new,ring,f.keys,verified_snapshot,
                            lambda:host.autocommit and host.execute(P2_LOCK_QUERY).fetchone()==(True,))
"""
            src=src.replace(needle,needle+extension)
            baseline.write(root,'native_p2_coordinator.py',src.encode())
            env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':tmp,'GENERAL35_TEST_PG_BIN':str(Path(pgbin).resolve(strict=True))}
            result=subprocess.run([sys.executable,'-I','-B','-c',RUN,tmp,str(root/'native_p2_coordinator.py')],env=env,cwd=tmp,capture_output=True,text=True,timeout=150)
            report=result.stdout+result.stderr
            self.assertEqual(result.returncode,0,report)
            self.assertNotIn('skipped',report.lower(),report)
            self.assertRegex(report,r'(?m)^OK$')
            marker='P2_COORDINATOR_NATIVE_DISPOSABLE_PASS sessions=9 receipts=69 messages=8 acks=8 memories=27 assessments=18'
            self.assertIn(marker,report);print(marker)
