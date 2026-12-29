"""Prospective signed-wire regression; fixture clock/DB/HTTP, real signatures and SQLite journal.
Never native timing, authority, or live plugin calls."""
import copy,hashlib,json,queue,sqlite3,threading,time,unittest
from contextlib import contextmanager
from datetime import datetime,timezone
from unittest.mock import patch
from uuid import uuid4
import core
import pathlib,importlib.util,sys
NEW=pathlib.Path(__file__).resolve().parent
V2=NEW.parent/"g4_pilot_v2_candidate"

def module(name,filename,base=NEW):
    spec=importlib.util.spec_from_file_location(name,base/filename)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);setattr(core,name.rpartition(".")[2],mod);return mod
module("core.d3_public_scope35","scope.py",V2)
module("core.d3_native_admission_review35","admission.py",V2)
j=module("core.d3_pilot_journal35","journal.py")
actor=module("core.d3_public_actor35","actor.py",V2)
module("core.d3_pilot_public_get35","transport.py")
m=module("core.d3_pilot_effect35","effect.py")
from core.ring9_host_readback import OLD_RECEIPT_PIN
from general_executor.public_get44 import RawResponse
import test_ring9_runtime as f
class Journal:
    def __init__(self,meta,role):
        self.role=role;self.ident=('fixture',);self.input=meta;self.meta=j.meta_bytes(meta,self.ident);self.seq=0
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        for s in j.SCHEMA:self.db.execute(s)
        self.db.execute('INSERT INTO ctl VALUES(1,?)',(self.meta,))
    def verify(self,x):
        m.require(self.lease() is True and self.verify_files() is True)
        m.require(self.lease() is True and self.verify_files() is True)
        return self.ident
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
    def __init__(self,base):self.state=copy.deepcopy(base);self.calls=0;self.transactions=0;self.fail_after=False;self.on_commit=lambda:None;self.bad_receipt=False
    @contextmanager
    def transaction(self):
        self.transactions+=1
        yield
        if self.fail_after:raise RuntimeError('synthetic uncertain commit')
        self.on_commit()
    def execute(self,sql,params=None):
        if sql!=m.DISPATCH:return None
        q=json.loads(params[0]);self.calls+=1;r=q['actor'];s=q['session'];a=q['action'];v=q['args']
        data=s if a in ('open','close') else {'key':v['key'],'version':1};raw=m.canonical(data).decode()
        receipt={'receipt_id':str(uuid4()),'generation':2,'agent_id':r,'session_id':s,'action':a,
                 'subject':v.get('key',s),'request_sha256':q['request_sha256'],'result_sha256':hashlib.sha256(raw.encode()).hexdigest(),
                 'repeated':False,'recorded_at':datetime.fromtimestamp(q['expires'] if self.bad_receipt else time.time(),timezone.utc).isoformat()}
        self.state['receipts'].append(receipt)
        if a=='open':self.state['sessions'].append({'session_id':s,'agent_id':r,'closed':False})
        elif a=='close':self.state['sessions'][-1]['closed']=True
        else:self.state['memories'].append({'agent_id':r,'key':v['key'],'version':1,'ref':v['value']})
        return Row({'receipt':receipt,'result_text':raw})
class Wire(unittest.TestCase):
    def run_case(self,mode,role="engenharia"):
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
                {k:uuid4().hex for k in m.scope.ASSIGNMENTS},issued=now-1,expires=now+1499,code_pin='a'*64)
        base={'seal':plan.seal,'old_receipt_count':77,'old_receipt_digest':OLD_RECEIPT_PIN,'sessions':[],
              'receipts':[],'messages':[],'acks':[],'memories':[]}
        before=m.scope.hash_obj(m.stable_snapshot(base));meta={k:'b'*64 for k in j.KEYS}
        meta.update(plan=plan.id,before=before,code=plan.code_pin,role=j.digest([j.DOMAIN,role]));journal=Journal(meta,role);conn=Conn(base)
        send,receive=queue.Queue(),queue.Queue();t=plan.task(role);errors=[];gets=[]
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
                offset[0]+=130 if mode=='late_ready' else 1500;delayed[0]=True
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
        def public(actual_role):
            self.assertEqual(actual_role,role)
            gets.append(journal.seq);self.assertEqual(journal.seq,5)
            if mode=='get_failure':raise RuntimeError('synthetic timeout')
            op,code=m.scope.ASSIGNMENTS[role]
            if op=='ibge_municipality_get':
                value={'id':code,'nome':'Fixture','microrregiao':{'mesorregiao':{'UF':{'id':51,'sigla':'MT'}}}}
            else:
                value=[m.ibge.SIDRA_HEADER,{"NC":"6","NN":"Município","MC":"45","MN":"Pessoas","V":"4321","D1C":str(code),"D1N":"Fixture (MT)","D2C":"93","D2N":"População residente","D3C":"2022","D3N":"2022"}]
            body=json.dumps(value,ensure_ascii=False).encode()
            return RawResponse(m.public.target_url(role),200,'application/json',body,'identity')
        def lease():return not((mode=='lease_loss' and journal.seq==5) or (mode=='lost_pre_ready' and initial[0]) or (mode=='lost_pending' and journal.seq==1))
        conn.fail_after=mode=='commit_uncertain';conn.bad_receipt=mode=='bad_receipt'
        def after_commit():
            if mode in ('late_commit_audit','bad_receipt','tampered_signature','tampered_parameter') and conn.calls==1:offset[0]+=121
        conn.on_commit=after_commit;journal.lease=lease;journal.verify_files=files
        real_incremental=m.admission.incremental_committed
        def audit_delta(before,after,request,prepared,raw,*args,**kwargs):
            if mode=='tampered_signature':
                request=copy.deepcopy(request);sig=request['signature'];request['signature']=('0' if sig[0]!='0' else '1')+sig[1:]
            if mode=='tampered_parameter':
                q=json.loads(prepared);q['role']='general35_micelio';prepared=m.canonical(q)
            return real_incremental(before,after,request,prepared,raw,*args,**kwargs)
        try:
            with patch.object(time,'time',fake_time),patch.object(m,'datetime',ClockDateTime),patch.object(m,'PilotJournal',Journal),patch.object(m.anchor,'CURRENT_PIN',before),patch.object(m,'HostReadback',lambda *a:lambda:copy.deepcopy(conn.state)),patch.object(m.public,'fetch_once',public),patch.object(m.admission,'incremental_committed',audit_delta):
                thread.start()
                args=dict(role=role,expected_plan_id=plan.id,expected_before=before,expected_meta=meta,lease=lease,verify_files=files,
                    receive=lambda n:receive.get(timeout=1),send=host_send)
                if mode in ('ok','late_ready','late_commit_audit'):
                    result=m.execute_pilot(conn,broker,ring,plan,journal,**args)
                    self.assertEqual(result['status'],'G4_RING6_ROLE_PROVISIONAL')
                    self.assertEqual(result['broker_receipts_new'],4)
                else:
                    failure=PermissionError if mode in ('expired_pending','insufficient_margin','bad_receipt','tampered_signature','tampered_parameter') else Exception
                    with self.assertRaises(failure):m.execute_pilot(conn,broker,ring,plan,journal,**args)
                if mode=='expired_pending':
                    self.assertEqual(len(signed),1)
                    self.assertGreaterEqual(int(fake_time()),signed[0]['frame']['expires'])
                    with self.assertRaises(PermissionError):broker.prepare(signed[0])
                if mode=='late_ready':
                    self.assertEqual(ready,['open','reserve','result','close'])
                    self.assertGreaterEqual(signed[0]['frame']['issued'],now+130)
                    self.assertEqual(signed[0]['frame']['expires']-signed[0]['frame']['issued'],120)
                if mode in ('plan_expired','lost_pre_ready'):self.assertEqual((ready,signed),([],[]))
            self.assertEqual((journal.seq,conn.calls,gets),{'ok':(10,4,[5]),'get_failure':(5,2,[5]),'lease_loss':(5,2,[]),'commit_uncertain':(1,1,[]),'late_ready':(10,4,[5]),'expired_pending':(1,0,[]),'lost_pre_ready':(0,0,[]),'lost_pending':(1,0,[]),'plan_expired':(0,0,[]),'late_commit_audit':(10,4,[5]),'bad_receipt':(1,1,[]),'tampered_signature':(1,1,[]),'tampered_parameter':(1,1,[]),'insufficient_margin':(1,0,[])}[mode])
            self.assertEqual(conn.transactions,conn.calls)
            if mode in ('expired_pending','lost_pre_ready','lost_pending','plan_expired','insufficient_margin'):self.assertEqual(conn.transactions,0)
            self.assertEqual(len(j.audit(journal.db,journal.meta)[0]),journal.seq)
        finally:thread.join(2);journal.db.close()
        if mode in ('ok','late_ready','late_commit_audit'):self.assertEqual(errors,[])
    def test_full_fixture_wire(self):
        for role in m.ROLES:
            with self.subTest(role=role):self.run_case('ok',role)
    def test_get_failure_no_repeat(self):self.run_case('get_failure')
    def test_lost_lease_before_get(self):self.run_case('lease_loss')
    def test_unknown_commit_no_repeat(self):self.run_case('commit_uncertain')
    def test_delay_before_ready_preserves_ttl(self):self.run_case('late_ready')
    def test_expired_after_pending_no_transaction(self):self.run_case('expired_pending')
    def test_lease_lost_before_ready(self):self.run_case('lost_pre_ready')
    def test_lease_lost_after_pending(self):self.run_case('lost_pending')
    def test_absolute_plan_expiry_before_ready(self):self.run_case('plan_expired')
    def test_elapsed_after_commit_is_audit_not_fresh_authority(self):self.run_case('late_commit_audit')
    def test_late_receipt_stamp_denied(self):self.run_case('bad_receipt')
    def test_tampered_signature_after_commit_denied(self):self.run_case('tampered_signature')
    def test_tampered_prepared_parameter_denied(self):self.run_case('tampered_parameter')
    def test_insufficient_margin_before_dispatch_denied(self):self.run_case('insufficient_margin')
if __name__=='__main__':unittest.main(verbosity=2)
