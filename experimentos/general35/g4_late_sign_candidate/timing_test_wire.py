"""Prospective signed-wire regression; fixture clock/DB/HTTP, real signatures and SQLite journal.
Never native timing, authority, or live plugin calls."""
import copy,hashlib,json,queue,sqlite3,threading,time,unittest
from contextlib import contextmanager
from datetime import datetime,timezone
from unittest.mock import patch
from uuid import uuid4
from core import d3_public_actor35 as actor
import pathlib,importlib.util,sys
NEW=pathlib.Path(__file__).resolve().parent

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,NEW/filename)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
j=module("core.d3_pilot_timing_journal35","timing_journal.py")
m=module("g4_native_timing_candidate","timing.py")
from core.ring9_host_readback import OLD_RECEIPT_PIN
import test_ring9_runtime as f
class Journal:
    def __init__(self,meta):
        self.ident=('fixture',);self.input=meta;self.meta=j.meta_bytes(meta,self.ident);self.seq=0
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        for s in j.SCHEMA:self.db.execute(s)
        self.db.execute('INSERT INTO ctl VALUES(1,?)',(self.meta,))
    def verify(self,x):return self.ident
    def append(self,phase,state,value,evidence=None):
        self.db.execute('BEGIN')
        try:j.append_event(self.db,self.meta,self.seq,phase,state,value,evidence);self.db.commit()
        except BaseException:self.db.rollback();raise
        self.seq+=1
class Row:
    def __init__(self,x):self.x=x
    def fetchone(self):return (self.x,)
class Conn:
    autocommit=True
    def __init__(self,base):self.state=copy.deepcopy(base);self.calls=0;self.fail_after=False
    def transaction(self):raise AssertionError('Timing must never open a transaction')
    def execute(self,*args):raise AssertionError('Timing must never dispatch')
class Wire(unittest.TestCase):
    def run_case(self,mode):
        fixture=f.RingTests();fixture.setUp();now=int(time.time())
        from core.colony_postgres_broker import Authenticator,Binding,Broker
        from core.colony_registry import ColonyRegistry
        from core.ring9_runtime import Ring
        from pathlib import Path
        manifest=fixture.broker.registry.export_manifest()
        for entry in manifest['agents']:entry['runtime_binding']=hashlib.sha256(entry['role'].encode()).hexdigest()
        inventory=Path(f.__file__).resolve().parents[1]/'docs/missoes/role_inventory35.json'
        registry=ColonyRegistry(manifest,inventory_path=inventory)
        auth=Authenticator({k:bytes.fromhex(v) for k,v in fixture.broker.auth.public.items()},audience='fixture',
            epoch='e'*64,generation=2,manifest_digest=registry.digest)
        broker=Broker(fixture.db.connect,auth,registry,{v.agent_id:Binding(v.agent_id,'general35_'+v.role,v.runtime_binding) for v in registry.list_agents()})
        ring=Ring(broker.seal,fixture.actors)
        plan=m.scope.build_plan(broker,ring,{k:str(uuid4()) for k in m.scope.ASSIGNMENTS},
                {k:uuid4().hex for k in m.scope.ASSIGNMENTS},issued=now-1,expires=now+479,code_pin='a'*64)
        base={'seal':plan.seal,'old_receipt_count':77,'old_receipt_digest':OLD_RECEIPT_PIN,'sessions':[],
              'receipts':[],'messages':[],'acks':[],'memories':[]}
        before=m.scope.hash_obj(m.stable_snapshot(base));meta={k:'b'*64 for k in j.KEYS}
        meta.update(plan=plan.id,before=before,code=plan.code_pin);journal=Journal(meta);conn=Conn(base)
        send,receive=queue.Queue(),queue.Queue();t=plan.task(m.ROLE);errors=[];gets=[]
        real_time=time.time; offset=[0]; initial=[False]; delayed=[False]; ready=[]; signed=[]
        def fake_time():return real_time()+offset[0]
        class ClockDateTime(datetime):
            @classmethod
            def now(cls,tz=None):return cls.fromtimestamp(fake_time(),tz)
        def host_send(raw):
            value=json.loads(raw)
            if value.get('mode')=='D3_BROKER_MEDIATED_PUBLIC':initial[0]=True
            if value.get('mode')=='G4_READY_TO_SIGN':ready.append(value['phase'])
            send.put(raw)
        def actor_send(raw):
            value=json.loads(raw)
            if 'request' in value:signed.append(value['request'])
            receive.put(raw)
        def files():
            if initial[0] and not delayed[0] and mode in ('late_ready','plan_expired'):
                offset[0]+=130 if mode=='late_ready' else 480;delayed[0]=True
            return True
        old_append=journal.append
        def journal_append(phase,state,value,evidence=None):
            old_append(phase,state,value,evidence)
            if phase=='open' and state=='PENDING':
                if mode=='expired_pending':offset[0]+=121
                if mode=='insufficient_margin':offset[0]+=100
        journal.append=journal_append
        b=actor.LaunchBinding(t.role,t.actor,t.runtime,t.session,t.actor_public,plan.seal,plan.manifest,plan.epoch,plan.id,plan.code_pin,'live_http')
        def peer():
            try:actor.serve(plan.body,b,fixture.keys[t.role],lambda n:send.get(timeout=1),actor_send)
            except BaseException as e:errors.append(type(e).__name__)
        thread=threading.Thread(target=peer,daemon=True)
        def lease():return not(mode=='lost_pending' and journal.seq==1)
        try:
            with patch.object(time,'time',fake_time),patch.object(m,'PilotJournal',Journal),patch.object(m.anchor,'CURRENT_PIN',before),patch.object(m,'HostReadback',lambda *a:lambda:copy.deepcopy(conn.state)):
                thread.start()
                args=dict(expected_plan_id=plan.id,expected_before=before,expected_meta=meta,lease=lease,verify_files=lambda:True,
                    receive=lambda n:receive.get(timeout=1),send=host_send)
                if mode=='ok':
                    result=m.measure_open(conn,broker,ring,plan,journal,**args)
                    self.assertEqual(result['status'],'G4_OPEN_TIMING_NO_EFFECT')
                    self.assertGreaterEqual(result['remaining_s'],30)
                    for key in ('dispatch_calls','actual_get_calls','broker_receipts_new','provider_calls','paid_usd'):self.assertEqual(result[key],0)
                else:
                    with self.assertRaises(PermissionError):m.measure_open(conn,broker,ring,plan,journal,**args)
                self.assertEqual(len(signed),1)
                self.assertEqual(journal.seq,1)
                self.assertEqual(len(j.audit(journal.db,journal.meta)[0]),1)
                # Timing journal cannot accept even a second OPEN or SETTLED.
                with self.assertRaises(PermissionError):j.expected_step(1)
                self.assertEqual(conn.calls,0)
                self.assertEqual(conn.state,base)
                if mode=='expired_pending':
                    with self.assertRaises(PermissionError):broker.prepare(signed[0])
        finally:
            # No receipt was emitted. End fixture channel, and verify it never signed again.
            send.put(b"")
            thread.join(2);journal.db.close()
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(signed),1)
        self.assertEqual(len(errors),1)
    def test_open_only(self):self.run_case('ok')
    def test_expiry_no_effect(self):self.run_case('expired_pending')
    def test_margin_no_effect(self):self.run_case('insufficient_margin')
    def test_lost_lease_no_effect(self):self.run_case('lost_pending')
if __name__=='__main__':unittest.main(verbosity=2)
