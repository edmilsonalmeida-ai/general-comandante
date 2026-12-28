"""Candidate preflight tests: no real HTTPS, WSL, DB, provider or authority."""
import hashlib,os,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,Mock
from core import d3_github_https_reader35 as https
from scripts import general35_g4_possession_windows as w,general35_g4_native_preflight as l
import test_d3_native_admission_review35 as fixtures

class Test(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.Admission();self.f.setUp()
        self.proof=SimpleNamespace(receipt=lambda:self.f.pre,verify_files=lambda:True)
    def tearDown(self):self.f.tearDown()
    def test_pins(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(hashlib.sha256((root/'scripts/general35_g4_possession_actor_cli.py').read_bytes()).hexdigest(),w.ACTOR_PIN)
        self.assertEqual(hashlib.sha256((root/'core/d3_possession_review35.py').read_bytes()).hexdigest(),w.POSSESSION_PIN)
    def test_expected_scope_and_fresh_challenge(self):
        plan=self.f.plan;role='forrageiras';run=str(self.f.w.job.run_id)
        s=w.expected_scope(plan,role,run)
        self.assertEqual(s['actor'],plan.task(role).actor);self.assertEqual(s['code_sha256'],plan.code_pin)
        self.assertEqual(s['plan_id'],plan.id)
        ready={'role':role,'actor':s['actor'],'public':s['public'],'uid':1001,'gid':1001,'pid':2001}
        f,pin=w.challenge(s,ready,plan,self.f.now,'1'*32)
        self.assertEqual(w.p.sha(f),pin)
        for wrong in (dict(ready,role='engenharia'),dict(ready,uid=True),dict(ready,pid=0)):
            with self.assertRaises(PermissionError):w.challenge(s,wrong,plan,self.f.now,'1'*32)
        with self.assertRaises(PermissionError):w.challenge(s,ready,plan,plan.expires,'1'*32)
    def test_prospective_fixed_reader_then_plan(self):
        digest=https.validate_package(self.f.w.job,self.f.package,self.f.now)
        with patch.dict(os.environ,self.f.env,clear=True),patch.object(l.socket,'gethostname',return_value=l.admission.HOST),patch.object(l.sys,'platform','win32'),patch.object(l.time,'time',return_value=self.f.now),patch.object(https,'_collect_package',return_value=(self.f.package,digest)) as reader:
            plan,result,pin=l.prospective(self.f.w,self.f.s.broker,self.f.s.ring,self.proof,lambda:True)
        reader.assert_called_once_with(self.f.w.job,expected_job_sha256=self.f.w.job.id)
        self.assertEqual(pin,digest);self.assertEqual(plan.issued,self.f.now);self.assertEqual(len(plan.tasks),7)
        self.assertFalse(result['dispatch_authorized']);self.assertEqual(result['writes'],0)
    def test_lost_fence_stops_before_https(self):
        with patch.object(https,'_collect_package',side_effect=AssertionError('no network')) as reader:
            with self.assertRaises(PermissionError):l.prospective(self.f.w,self.f.s.broker,self.f.s.ring,self.proof,lambda:False)
            wrong=SimpleNamespace(receipt=lambda:dict(self.f.pre,historical=78),verify_files=lambda:True)
            with self.assertRaises(PermissionError):l.prospective(self.f.w,self.f.s.broker,self.f.s.ring,wrong,lambda:True)
        reader.assert_not_called()
if __name__=='__main__':unittest.main()
