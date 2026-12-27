import sys,types,copy,json,hashlib,unittest,sqlite3,queue,threading
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
from uuid import UUID
from unittest.mock import patch,Mock
from core import p2_delivery35 as p,p2_journal35 as j
from core.ring9_runtime import ROLES,digest
from core.p2_solver35 import solve,canonical
from test_p2_delivery35 import cycle,baseline_fixture,cycle_fixture,param,observed
from core import p2_retention35 as r,p2_retention_journal35 as d
from core import p2_retention_actor35 as actor_module,p2_retention_coordinator35 as coord
from core import colony_postgres_broker as broker_module
from core.colony_postgres_broker import canonical as broker_canonical
class MemoryOnlyStore:
 """Synthetic transaction fixture, no durable filesystem or PG claim."""
 def __init__(self):
  self.conn=sqlite3.connect(':memory:',isolation_level=None);self.allocated=False;self.writes=0
 def allocate(self):
  if self.allocated:raise PermissionError()
  self.allocated=True;return ['fixture']
 @contextmanager
 def connection(self,ident,*,readonly):
  assert ident==['fixture']
  self.conn.execute('PRAGMA query_only='+('ON' if readonly else 'OFF'))
  try:yield self.conn
  finally:
   if self.conn.in_transaction:self.conn.rollback()
   self.conn.execute('PRAGMA query_only=OFF')
 def prepare_write(self,db,ident):self.writes+=1
 def verify(self,ident,rollback=False):assert ident==['fixture']
class Tests(unittest.TestCase):
 def setUp(self):
  c=cycle();b=baseline_fixture(c);pin=digest(sorted(b['receipts'],key=lambda v:v['receipt_id']))
  self.pp=patch.object(p,'BASE_RECEIPTS',pin);self.pp.start();self.addCleanup(self.pp.stop)
  after,ops,attempts=cycle_fixture(c,b);summary=p.verify_delta(c,b,after,ops,attempts)
  rows=[];issues={}
  for role in ('micelio',)+p.LEARNERS:
   for q,res in ops[role]:
    match=next((x for k,x in attempts.items() if k[0]==role and p.answer_args(c,role,x[0],hashlib.sha256(x[1]).hexdigest())==q['args']),None)
    ch,ans,src=match if match else (None,None,None);n=len(rows)
    if ch is not None:issues[n]=ch
    rows.append((dict(ordinal=n,role=role,parameter=q,challenge=ch,answer=ans.decode() if ans else None,source=src.decode() if src else None),res))
  self.c=c;self.after=after;self.chain='a'*64;self.receipt_set=summary['receipt_set_digest']
  self.audit=({'plan':j.plan(c),'before':b,'identity':['fixture']},'b'*64,'COMPLETE',self.chain,issues,rows,False,j.pack(summary))
  self.now=r.NOT_BEFORE+timedelta(minutes=1);self.lease=True;self.store=MemoryOnlyStore();self.addCleanup(self.store.conn.close)
  prior=r._recover(self.audit,after,chain=self.chain,receipt_set=self.receipt_set,observed_at=self.now)
  for target,value in [('D1_CHAIN',self.chain),('D1_RECEIPTS',self.receipt_set)]:
   obj=patch.object(r,target,value);obj.start();self.addCleanup(obj.stop)
  self.db=Mock();self.db.execute.return_value.fetchone.return_value=(1,)
  for obj,name,value in [(j,'private',['fixture']),(j,'connect',self.db),(j,'audit',self.audit),(r,'read_d1',prior),(d,'now',None)]:
   pp=patch.object(obj,name,return_value=value) if name!='now' else patch.object(obj,name,return_value=self.now)
   m=pp.start();self.addCleanup(pp.stop)
  self.log=d.Ledger.create(self.store,'D1-fixture',after,lambda:self.lease)
  self.c2=self.log.cycle;self.extra=copy.deepcopy(after);self.serial=0
 def op(self,role,action,args,attempt=None):
  self.serial+=1;q=param(self.c2,role,action,args,self.now,10000+self.serial)
  if action in ('open','close'):data=self.c2.sessions[role]
  elif action=='read_memory':data=[[self.c.memory()['key'],1,{'ref':p.LESSON_REF}]]
  else:data={'key':args['key'],'version':1}
  result=observed(self.c2,role,q,data,self.now,50000+self.serial)
  with patch.object(d,'capture_once',side_effect=lambda broker,request,admit:(admit(q) and {'parameter':q,'result':result})):
   self.log.perform(None,None,role,attempt)
  self.extra['receipts'].append(result['receipt'])
  if action=='close':self.extra['sessions'].append({'session_id':self.c2.sessions[role],'agent_id':self.c2.ring.member(role),'closed':True})
  if action=='put_memory':self.extra['memories'].append({'agent_id':self.c2.ring.member(role),'key':args['key'],'version':1,'ref':args['value']})
 def test_complete_36_fixture(self):
  for role in ROLES:
   self.op(role,'open',{});self.op(role,'read_memory',{})
   source,ch=self.log.recover_and_issue(role)
   answer=canonical(solve(ch,json.loads(source)));args=p.answer_args(self.c2,role,ch,hashlib.sha256(answer).hexdigest())
   self.op(role,'put_memory',args,(ch,answer));self.op(role,'close',{})
  result=self.log.finish(self.extra);self.assertTrue(result['memory_backed_retention_proven'])
  self.assertEqual(result['receipts'],36);a=d.audit(self.store.conn);self.assertEqual(a[2],'COMPLETE')
  self.assertEqual(len(a[4]),9);self.assertFalse(a[6])
 def test_immutable_baseline_and_final_early_challenge_contradiction(self):
  original=self.c2.prior.baseline
  stolen=self.c2.prior.baseline;stolen['receipts'][0]['fixture']=False
  self.assertEqual(self.c2.prior.baseline,original)
  for role in ROLES:
   self.op(role,'open',{});self.op(role,'read_memory',{})
   source,ch=self.log.recover_and_issue(role)
   answer=canonical(solve(ch,json.loads(source)));args=p.answer_args(self.c2,role,ch,hashlib.sha256(answer).hexdigest())
   self.op(role,'put_memory',args,(ch,answer));self.op(role,'close',{})
  _,_,_,_,issues,rows,pending,_=d.audit(self.store.conn)
  self.assertEqual(d.verify_delta(self.c2,self.after,self.extra,rows,issues)['retention_assessments'],9)
  bad_rows=copy.deepcopy(rows);bad_issues=copy.deepcopy(issues);bad_after=copy.deepcopy(self.extra)
  n=2;role='general';claim,result=bad_rows[n];oldkey=claim['parameter']['args']['key'];rid=result['receipt']['receipt_id']
  early=self.c2.challenge(role,self.now-timedelta(seconds=1))
  source=claim['source'].encode();answer=canonical(solve(early,json.loads(source)))
  args=p.answer_args(self.c2,role,early,hashlib.sha256(answer).hexdigest())
  q=param(self.c2,role,'put_memory',args,self.now,10003)
  replacement=observed(self.c2,role,q,{'key':args['key'],'version':1},self.now,50003)
  claim.update(parameter=q,challenge=early,answer=answer.decode());bad_rows[n]=(claim,replacement)
  bad_issues[n]['challenge']=early
  for i,receipt in enumerate(bad_after['receipts']):
   if receipt['receipt_id']==rid:bad_after['receipts'][i]=replacement['receipt']
  for rec in bad_after['memories']:
   if rec['agent_id']==self.c2.ring.member(role) and rec['key']==oldkey:
    rec.update(key=args['key'],ref=args['value'])
  self.assertLess(datetime.fromisoformat(early['issued_at']),datetime.fromisoformat(rows[n-1][1]['receipt']['recorded_at']))
  with self.assertRaises(PermissionError):d.verify_delta(self.c2,self.after,bad_after,bad_rows,bad_issues)
  forged=copy.deepcopy(issues);forged[n]['lookup']['read_result_sha256']='0'*64
  with self.assertRaises(PermissionError):d.verify_delta(self.c2,self.after,self.extra,rows,forged)
 def test_lease_loss_after_issue_commit_never_releases_source(self):
  self.op('general','open',{});self.op('general','read_memory',{})
  orig=self.store.verify
  def verify(ident,rollback=False):
   orig(ident,rollback)
   if not rollback and not self.store.conn.in_transaction and self.store.conn.execute('SELECT count(*) FROM issue').fetchone()==(1,):
    self.lease=False
  with patch.object(self.store,'verify',side_effect=verify):
   with self.assertRaises(PermissionError):self.log.recover_and_issue('general')
  a=d.audit(self.store.conn);self.assertEqual(len(a[4]),1);self.assertEqual(len(a[5]),2);self.assertTrue(self.log.halted)
  self.assertEqual(self.log._delivered,{})
 def test_coordinator_signed_9_actor_channels(self):
  keys={role:Ed25519PrivateKey.generate() for role in ROLES}
  c=self.c2;extra=copy.deepcopy(self.after);serial=[0];threads=[]
  class FakeBroker:
   def prepare(self,req):
    f=req['frame'];role=next(x for x in ROLES if c.ring.member(x)==f['actor'])
    keys[role].public_key().verify(bytes.fromhex(req['signature']),broker_canonical(f))
    return {**f,'generation':2,'space':'e'*64,'role':'general35_'+role,'request_sha256':digest(f)}
  fake=FakeBroker()
  def capture(broker,request,admit):
   q=broker.prepare(request);admit(q);role=q['role'].removeprefix('general35_');action=q['action'];serial[0]+=1
   data=(c.sessions[role] if action in ('open','close') else
         [[self.c.memory()['key'],1,{'ref':p.LESSON_REF}]] if action=='read_memory' else
         {'key':q['args']['key'],'version':1})
   result=observed(c,role,q,data,self.now,70000+serial[0]);extra['receipts'].append(result['receipt'])
   if action=='close':extra['sessions'].append({'session_id':c.sessions[role],'agent_id':c.ring.member(role),'closed':True})
   if action=='put_memory':extra['memories'].append({'agent_id':c.ring.member(role),'key':q['args']['key'],'version':1,'ref':q['args']['value']})
   return {'parameter':q,'result':result}
  @contextmanager
  def channel(role,cycle):
   outgoing=queue.Queue();incoming=queue.Queue();errors=[]
   cfg={'seal':c.ring.seal,'actors':dict(c.ring.actors),'d1_cycle':c.prior.cycle.id,
        'd1_chain':self.chain,'d1_receipts':self.receipt_set,'nonce':c.nonce,'sessions':dict(c.sessions)}
   def run():
    try:actor_module.serve(cfg,role,c.ring.member(role),c.sessions[role],keys[role],lambda n:incoming.get(timeout=3),outgoing.put,now=lambda:self.now)
    except Exception as e:errors.append(e)
   worker=threading.Thread(target=run);worker.start();threads.append(worker)
   try:yield lambda n:outgoing.get(timeout=3),incoming.put
   finally:worker.join(3);self.assertFalse(worker.is_alive());self.assertFalse(errors)
  with patch.object(coord,'check_binding'),patch.object(actor_module,'D1_CHAIN',self.chain),patch.object(actor_module,'D1_RECEIPTS',self.receipt_set),patch.object(broker_module.time,'time',return_value=self.now.timestamp()),patch.object(d,'capture_once',side_effect=capture):
   result=coord._run(c,fake,channel,self.log,lambda:copy.deepcopy(extra),lambda:True)
  self.assertEqual(result['receipts'],36);self.assertEqual(result['retention_assessments'],9)
  self.assertEqual(len(threads),9);self.assertEqual(serial[0],36);self.assertEqual(d.audit(self.store.conn)[2],'COMPLETE')
 def test_issue_before_read_denied_and_halted(self):
  with self.assertRaises(PermissionError):self.log.recover_and_issue('general')
  self.assertTrue(self.log.halted)
  self.assertEqual(len(d.audit(self.store.conn)[5]),0)
 def test_memory_lookup_uncertain_no_challenge(self):
  self.op('general','open',{});self.op('general','read_memory',{})
  with patch.object(r,'resolve_own_memory',side_effect=PermissionError('deny')):
   with self.assertRaises(PermissionError):self.log.recover_and_issue('general')
  a=d.audit(self.store.conn);self.assertEqual(len(a[4]),0);self.assertEqual(len(a[5]),2);self.assertTrue(self.log.halted)
 def test_lost_lease_before_issue_denied(self):
  self.op('general','open',{});self.op('general','read_memory',{});self.lease=False
  with self.assertRaises(PermissionError):self.log.recover_and_issue('general')
  self.assertEqual(len(d.audit(self.store.conn)[4]),0)
 def test_fake_answer_before_lookup_denied(self):
  self.op('general','open',{});self.op('general','read_memory',{})
  ch=self.c2.challenge('general',self.now);answer=canonical(solve(ch,json.loads(p.lesson_bytes())))
  args=p.answer_args(self.c2,'general',ch,hashlib.sha256(answer).hexdigest())
  with self.assertRaises(PermissionError):self.op('general','put_memory',args,(ch,answer))
  self.assertEqual(len(d.audit(self.store.conn)[5]),2)
 def test_capture_uncertain_retains_pending_no_retry(self):
  role='general';q=param(self.c2,role,'open',{},self.now,777);calls=[]
  def fail(broker,request,admit):calls.append(1);admit(q);raise RuntimeError()
  with patch.object(d,'capture_once',side_effect=fail):
   for _ in range(2):
    with self.assertRaises(PermissionError):self.log.perform(None,None,role)
  self.assertEqual(calls,[1]);self.assertTrue(d.audit(self.store.conn)[6])
if __name__=='__main__':unittest.main(verbosity=2)
