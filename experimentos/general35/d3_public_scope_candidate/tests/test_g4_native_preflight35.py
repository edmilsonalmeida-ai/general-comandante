"""Candidate preflight tests: no real HTTPS, WSL, DB, provider or authority."""
import hashlib,json,os,unittest
from contextlib import contextmanager
from uuid import uuid4
from core.colony_postgres_broker import Authenticator,Binding,Broker,canonical
from core.colony_registry import ColonyRegistry
from core.ring9_runtime import ROLES,Ring
from core import d3_public_scope35 as scope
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
        self.keys=self.f.s.f.keys
        actors={r:f'new35-{i:032x}' for i,r in enumerate(ROLES,1)}
        public={actors[r]:self.keys[r].public_key().public_bytes_raw() for r in ROLES}
        manifest={'version':'fixture-native-shape','agents':[dict(agent_id=actors[r],role=r,status='BOUND',runtime_binding='fixture-'+r,memory_ref='fixture-mem-'+r,capabilities=['broker35']) for r in ROLES]}
        inventory=Path(__file__).resolve().parents[4]/'docs/missoes/role_inventory35.json'
        registry=ColonyRegistry(manifest,inventory_path=inventory)
        auth=Authenticator(public,audience='fixture',epoch='fixture-native-shape',generation=2,manifest_digest=registry.digest)
        self.no_db=Mock(side_effect=AssertionError('no DB effects'))
        bindings={actors[r]:Binding(actors[r],'general35_'+r,'fixture-'+r) for r in ROLES}
        self.broker=Broker(self.no_db,auth,registry,bindings)
        self.ring=Ring(self.broker.seal,actors)
        self.plan=scope.build_plan(self.broker,self.ring,{r:str(uuid4()) for r in scope.ASSIGNMENTS},
            {r:f'{i:032x}' for i,r in enumerate(scope.ASSIGNMENTS,1)},issued=self.f.now,expires=self.f.now+120,code_pin=self.f.plan.code_pin)
        self.channels=object.__new__(w.WindowsRing);self.channels.app='/mnt/c/lab';self.channels.env={};self.channels.exe='wsl-fixture'
        self.channels.ready={r:dict(role=r,actor=actors[r],public=public[actors[r]].hex(),uid=i+1000,gid=i+1000) for i,r in enumerate(ROLES,1)}
        self.channels.pids=set()
    def tearDown(self):
        self.no_db.assert_not_called();self.f.tearDown()
    def test_pins(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(hashlib.sha256((root/'scripts/general35_g4_possession_actor_cli.py').read_bytes()).hexdigest(),w.ACTOR_PIN)
        self.assertEqual(hashlib.sha256((root/'core/d3_possession_review35.py').read_bytes()).hexdigest(),w.POSSESSION_PIN)
    def test_expected_scope_and_fresh_challenge(self):
        plan=self.plan;role='forrageiras';run=str(self.f.w.job.run_id)
        s=w.expected_scope(plan,role,run)
        self.assertEqual(s['actor'],plan.task(role).actor);self.assertEqual(s['code_sha256'],plan.code_pin)
        self.assertEqual(s['plan_id'],plan.id)
        ready={'role':role,'actor':s['actor'],'public':s['public'],'uid':1001,'gid':1001,'pid':2001}
        f,pin=w.challenge(s,ready,plan,self.f.now,'1'*32)
        self.assertEqual(w.p.sha(f),pin)
        for wrong in (dict(ready,role='engenharia'),dict(ready,uid=True),dict(ready,pid=0)):
            with self.assertRaises(PermissionError):w.challenge(s,wrong,plan,self.f.now,'1'*32)
        with self.assertRaises(PermissionError):w.challenge(s,ready,plan,plan.expires,'1'*32)
    def test_mocked_seven_pipes_and_lease_loss(self):
        test=self
        root=Path(__file__).resolve().parents[1]
        for lose in (False,True):
            self.channels.pids=set();calls=[];state=[True]
            class Pipe:
                def __init__(self,cmd,**kw):
                    calls.append(cmd);self.role=next(r for r in scope.ASSIGNMENTS if w.ACCOUNTS[r]==cmd[4])
                    test.assertEqual(cmd[3],'--user');test.assertNotIn('root',cmd)
                    self.stdin=self;self.stdout=self;self.packets=[];self.queue=[]
                    self.ready=dict(test.channels.ready[self.role],pid=2000+len(calls))
                def __enter__(self):return self
                def __exit__(self,*args):return False
                def write(self,raw):
                    data=json.loads(raw);self.packets.append(data)
                    if len(self.packets)==1:
                        test.assertEqual(data,w.expected_scope(test.plan,self.role,str(test.f.w.job.run_id)))
                        self.queue.append(canonical(self.ready)+b'\n')
                    else:
                        frame=data['frame'];test.assertEqual(w.p.sha(frame),data['frame_sha256'])
                        sig=test.keys[self.role].sign(w.p.pack(frame)).hex()
                        self.queue.append(canonical(dict(frame_sha256=data['frame_sha256'],signature=sig))+b'\n')
                        if lose:state[0]=False
                def flush(self):pass
                def close(self):pass
                def readline(self,n):return self.queue.pop(0)
                def read(self,n):return b''
                def wait(self,timeout):return 0
                def poll(self):return 0
                def kill(self):pass
            with patch.object(w,'linux_path',return_value=self.channels.app),patch.object(w.subprocess,'Popen',side_effect=Pipe),patch.object(w.threading,'Timer'),patch.object(w.time,'time',return_value=self.f.now):
                args=(root,self.channels,self.broker,self.ring,self.plan,str(self.f.w.job.run_id))
                kw=dict(lease=lambda:state[0],expected_plan_id=self.plan.id)
                if lose:
                    with self.assertRaises(PermissionError):w.prove_batch(*args,**kw)
                    self.assertEqual(len(calls),1)
                else:
                    receipt=w.prove_batch(*args,**kw)
                    self.assertEqual(receipt['verified'],7);self.assertFalse(receipt['dispatch_authorized'])
                    self.assertEqual(len(calls),7)
    def test_run_releases_only_after_readback(self):
        closed=[False]
        @contextmanager
        def completed(*args,**kw):
            yield self.proof
            closed[0]=True
        calls=[]
        def execute(sql):
            calls.append(sql)
            if sql==l.SESSION_IDENTITY:value=(123,True)
            elif sql=='SELECT pg_advisory_unlock(350026,350035)':
                self.assertTrue(closed[0]);value=(True,)
            elif sql==l.LOCK_QUERY:value=(False,)
            else:raise AssertionError('unexpected SQL')
            return SimpleNamespace(fetchone=lambda:value)
        conn=SimpleNamespace(execute=execute)
        receipt=dict(status='G4_PROPOSED_BINDINGS_ONLY',verified=7,receipt_sha256='a'*64,session_opened=False,dispatch_authorized=False,writes=0,provider_calls=0)
        review=dict(review_sha256='b'*64,dispatch_authorized=False)
        with patch.object(l,'exclusive'),patch.object(l,'lease_callback',return_value=lambda:True),patch.object(l,'binding',return_value=(self.broker,self.ring)),patch.object(l.anchor,'completed_scope',side_effect=completed),patch.object(l,'prospective',return_value=(self.plan,review,'c'*64)),patch.object(l,'prove_batch',return_value=receipt),patch.object(l.time,'time',return_value=self.f.now):
            out=l.run(conn,self.channels,self.channels.ready,self.f.w)
        self.assertTrue(out['lease_released']);self.assertFalse(out['session_opened'])
        self.assertEqual(calls,[l.SESSION_IDENTITY,'SELECT pg_advisory_unlock(350026,350035)',l.LOCK_QUERY])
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
