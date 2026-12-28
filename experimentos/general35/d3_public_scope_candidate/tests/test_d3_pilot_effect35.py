"""Synthetic counterproofs only; no native authority or network."""
import time,unittest
from uuid import uuid4
from unittest.mock import patch
from core import d3_pilot_effect35 as m
from core.colony_postgres_broker import sign
import test_ring9_runtime as f
class PilotScope(unittest.TestCase):
    def setUp(self):
        fixture=f.RingTests();fixture.setUp();self.f=fixture
        self.b=fixture.broker;self.r=fixture.ring
        now=int(time.time())
        self.p=m.scope.build_plan(self.b,self.r,{k:str(uuid4()) for k in m.scope.ASSIGNMENTS},
            {k:uuid4().hex for k in m.scope.ASSIGNMENTS},issued=now-1,expires=now+120,code_pin='a'*64)
    def make(self,role='forrageiras',phase='open',args=None,session=None,key=None):
        t=self.p.task(role)
        return sign(key or self.f.keys[role],self.p.seal,t.actor,session or t.session,phase,args or {},ttl=30)
    def test_only_exact_actor_session(self):
        q=m.exact_request(self.b,self.p,self.make(),'open',{})
        self.assertEqual(q['actor'],self.p.task('forrageiras').actor)
        for req in (self.make('engenharia'),self.make(session=str(uuid4())),self.make(key=self.f.keys['vigia'])):
            with self.assertRaises(Exception):m.exact_request(self.b,self.p,req,'open',{})
    def test_fixed_reservation(self):
        want=m.scope.reservation(self.p,'forrageiras')
        valid=self.make(phase='put_memory',args=want)
        self.assertEqual(m.exact_request(self.b,self.p,valid,'reserve',want)['args'],want)
        bad=self.make(phase='put_memory',args=dict(want,key='other'))
        with self.assertRaises(Exception):m.exact_request(self.b,self.p,bad,'reserve',want)
    def test_tls_override_refusal(self):
        with patch.dict(m.public.os.environ,{'SSLKEYLOGFILE':'x','PGPASSWORD':'secret','SYSTEMROOT':'C:/Windows'},clear=True):
            self.assertEqual(m.public.clean_env(),{'SYSTEMROOT':'C:/Windows','LANG':'C.UTF-8'})
    def test_fixture_cannot_enter_effect(self):
        with self.assertRaises(Exception):m.execute_pilot(None,self.b,self.r,self.p,None,
            expected_plan_id=self.p.id,expected_before=m.anchor.CURRENT_PIN,expected_meta={},lease=lambda:True,
            verify_files=lambda:True,receive=None,send=None)

if __name__=="__main__": unittest.main(verbosity=2)
