"""Inactive D3 admission fixture tests; signatures and snapshots are synthetic."""
import hashlib, unittest, copy, time
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4
from core import d3_native_admission_review35 as g
from core import d3_public_scope35 as scope,p2_d3_carry_anchor35 as anchor,d3_file_anchor35 as files
from core.colony_postgres_broker import sign,canonical
from core.ring9_host_readback import OLD_RECEIPT_PIN
import test_d3_github_https_reader35 as htt
import test_d3_public_scope35 as sct
class Admission(unittest.TestCase):
 def setUp(self):
  self.h=htt.HttpsReaderTests();self.h.setUp();self.now=self.h.now
  self.s=sct.D3Review();self.s.setUp();self.plan=replace(self.s.plan,issued=self.now,expires=self.now+120)
  self.w=g.ReviewWindow(self.h.job,self.plan.code_pin,self.now-20,self.now+180)
  j=self.w.job;a=g.a
  self.env={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REPOSITORY':a.REPO,'GITHUB_REPOSITORY_ID':str(a.REPO_ID),'GITHUB_REPOSITORY_OWNER':a.OWNER,'GITHUB_ACTOR':a.OWNER,'GITHUB_ACTOR_ID':str(a.OWNER_ID),'GITHUB_TRIGGERING_ACTOR':a.OWNER,'GITHUB_REF':'refs/heads/main','GITHUB_SHA':j.head_sha,'GITHUB_WORKFLOW_SHA':j.head_sha,'GITHUB_RUN_ID':str(j.run_id),'GITHUB_RUN_ATTEMPT':'1','GITHUB_WORKFLOW_REF':a.REPO+'/'+a.PATH+'@refs/heads/main','RUNNER_NAME':g.RUNNER,'RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'self-hosted'}
  self.package=self.h.package()
  self.pre={'status':'D3_CARRY_ANCHOR_READONLY','source_d2_run':anchor.D2_RUN,'prospective_carry_file_sha256':files.CARRY_FILE,'prospective_carry_identity_sha256':files.CARRY_ID,'snapshot_sha256':anchor.CURRENT_PIN,'snapshot_receipts_sha256':anchor.CURRENT_RECEIPTS,'d2_chain_sha256':anchor.D2_CHAIN,'d2_receipt_set_sha256':anchor.D2_RECEIPTS,'d2_carried_receipt_set_sha256':anchor.D2_CARRIED,**anchor.COUNTS,'historical':77,'carry_anchor_is_prospective':True,'dispatch_authorized':False,'native_owner_approval_proven':False,'native_actor_sessions_proven':False,'protected_host_attestation_proven':False,'writes':0,'provider_calls':0}
 def tearDown(self):self.s.tearDown()
 def review(self,plan=None,env=None,package=None,pre=None,host=g.HOST,window=None,finished=None):
  return g.review_plan(window or self.w,plan or self.plan,self.s.broker,self.s.ring,env or self.env,host,'win32',package or self.package,self.now-1,self.now if finished is None else finished,self.now,pre or self.pre)
 def test_match(self):
  r=self.review();self.assertEqual(r['status'],'D3_PROSPECTIVE_ADMISSION_CONTRACT_MATCH');self.assertFalse(r['dispatch_authorized'])
  self.assertEqual(r['writes'],0)
 def test_context(self):
  for k,v in [('GITHUB_RUN_ATTEMPT','2'),('GITHUB_RUN_ID','52102412847'),('GITHUB_ACTOR_ID','1'),('GITHUB_WORKFLOW_SHA','0'*40),('RUNNER_ENVIRONMENT','github-hosted')]:
   with self.assertRaises(PermissionError):self.review(env=dict(self.env,**{k:v}))
  with self.assertRaises(PermissionError):self.review(host='other')
  with self.assertRaises(PermissionError):self.review(window=replace(self.w,job=replace(self.w.job,run_id=g.PREFLIGHT_RUN)))
 def test_time(self):
  for plan in (replace(self.plan,issued=self.now-1),replace(self.plan,expires=self.w.expires+1),replace(self.plan,code_pin='0'*64)):
   with self.assertRaises(PermissionError):self.review(plan=plan)
  with self.assertRaises(PermissionError):self.review(window=replace(self.w,expires=self.now))
 def test_package(self):
  for k,v in [('observed',self.now-31),('url','https://api.github.com/repos/other/repo')]:
   bad=copy.deepcopy(self.package);bad['approval'][k]=v
   with self.assertRaises(PermissionError):self.review(package=bad)
  with self.assertRaises(PermissionError):self.review(finished=self.now-1)
 def test_carry(self):
  with self.assertRaises(PermissionError):self.review(pre=dict(self.pre,prospective_carry_file_sha256='0'*64))
  t=list(self.plan.tasks);t[0]=replace(t[0],municipality=5107040)
  with self.assertRaises(PermissionError):self.review(plan=replace(self.plan,tasks=tuple(t)))
 def delta(self,before,after,req,raw,broker,plan,role,phase,now,**kw):
  kw.setdefault('expected_plan_id',self.plan.id)
  kw.setdefault('expected_before_sha256',scope.hash_obj(g.stable_snapshot(before)))
  return g.incremental(before,after,req,raw,broker,plan,role,phase,now,**kw)
 def effect(self,op,args,base):
  t=self.plan.task('forrageiras');req=sign(self.s.f.keys[t.role],self.plan.seal,t.actor,t.session,op,args,ttl=30)
  q=self.s.broker.prepare(req);now=int(time.time());raw=canonical(t.session if op in ('open','close') else {'key':args['key'],'version':1}).decode()
  r={'receipt_id':str(uuid4()),'generation':2,'agent_id':t.actor,'session_id':t.session,'action':op,'subject':args.get('key',t.session),'request_sha256':q['request_sha256'],'result_sha256':hashlib.sha256(raw.encode()).hexdigest(),'repeated':False,'recorded_at':datetime.now(timezone.utc).isoformat()}
  nxt=copy.deepcopy(base);nxt['receipts'].append(r)
  if op=='open':nxt['sessions'].append({'session_id':t.session,'agent_id':t.actor,'closed':False})
  elif op=='close':
   nxt['sessions'].remove({'session_id':t.session,'agent_id':t.actor,'closed':False})
   nxt['sessions'].append({'session_id':t.session,'agent_id':t.actor,'closed':True})
  else:nxt['memories'].append({'agent_id':t.actor,'key':args['key'],'version':1,'ref':args['value']})
  return req,{'receipt':r,'result_text':raw},nxt,now
 def test_delta(self):
  base={'seal':self.plan.seal,'old_receipt_count':77,'old_receipt_digest':OLD_RECEIPT_PIN,'sessions':[],'receipts':[],'messages':[],'acks':[],'memories':[]}
  req,r,nxt,now=self.effect('open',{},base)
  self.assertTrue(self.delta(base,nxt,req,r,self.s.broker,self.plan,'forrageiras','open',now))
  bad=copy.deepcopy(nxt);bad['messages'].append({'synthetic':'unexpected'})
  with self.assertRaises(PermissionError):self.delta(base,bad,req,r,self.s.broker,self.plan,'forrageiras','open',now)
  with self.assertRaises(PermissionError):self.delta(base,nxt,req,r,self.s.broker,self.plan,'engenharia','open',now)
  req,r,after,now=self.effect('put_memory',scope.reservation(self.plan,'forrageiras'),nxt)
  self.assertTrue(self.delta(nxt,after,req,r,self.s.broker,self.plan,'forrageiras','reserve',now))
  with self.assertRaises(PermissionError):self.delta(nxt,after,req,r,self.s.broker,self.plan,'forrageiras','result',now)
 def complete(self):
  base={'seal':self.plan.seal,'old_receipt_count':77,'old_receipt_digest':OLD_RECEIPT_PIN,'sessions':[],'receipts':[],'messages':[],'acks':[],'memories':[]}
  role='forrageiras';result={'key':'d3result.'+self.plan.id+'.'+role,'version':1,'value':'sha256:'+'a'*64}
  states=[base];effects=[]
  for phase,op,args in (('open','open',{}),('reserve','put_memory',scope.reservation(self.plan,role)),('result','put_memory',result),('close','close',{})):
   req,r,after,now=self.effect(op,args,states[-1]);effects.append((phase,req,r,now));states.append(after)
  return states,effects,result
 def check_delta(self,before,after,effect,result):
  phase,req,r,now=effect
  return self.delta(before,after,req,r,self.s.broker,self.plan,'forrageiras',phase,now,expected_result_args=result)
 def test_complete(self):
  states,effects,result=self.complete()
  for i,effect in enumerate(effects):self.assertTrue(self.check_delta(states[i],states[i+1],effect,result))
 def test_wrong_memory_rows(self):
  states,effects,result=self.complete()
  for step,index in ((2,0),(3,0),(3,1)):
   for key,value in (('version',2),('version',True),('ref','sha256:'+'0'*64)):
    before,after=copy.deepcopy(states[step]),copy.deepcopy(states[step+1])
    before['memories'][index][key]=value;after['memories'][index][key]=value
    with self.assertRaises(PermissionError):self.check_delta(before,after,effects[step],result)
  with self.assertRaises(PermissionError):self.check_delta(states[3],states[4],effects[3],None)
  with self.assertRaises(PermissionError):self.check_delta(states[3],states[4],effects[3],dict(result,value='sha256:'+'0'*64))
 def test_duplicate_memory_and_request_hash(self):
  states,effects,result=self.complete()
  before,after=copy.deepcopy(states[2]),copy.deepcopy(states[3])
  before['memories'].append(copy.deepcopy(before['memories'][0]));after['memories'].append(copy.deepcopy(after['memories'][0]))
  with self.assertRaises(PermissionError):self.check_delta(before,after,effects[2],result)
  before,after=copy.deepcopy(states[1]),copy.deepcopy(states[2])
  new=after['receipts'][-1]['request_sha256'];before['receipts'][0]['request_sha256']=new;after['receipts'][0]['request_sha256']=new
  with self.assertRaises(PermissionError):self.check_delta(before,after,effects[1],result)
 def test_reviewed_plan_and_durable_predecessor_pins(self):
  states,effects,result=self.complete();phase,request,raw,now=effects[0]
  tasks=list(self.plan.tasks);tasks[0]=replace(tasks[0],municipality=5107040)
  for wrong in (replace(self.plan,tasks=tuple(tasks)),replace(self.plan,code_pin='c'*64)):
   with self.assertRaises(PermissionError):self.delta(states[0],states[1],request,raw,self.s.broker,wrong,'forrageiras',phase,now)
  with self.assertRaises(PermissionError):self.delta(states[0],states[1],request,raw,self.s.broker,self.plan,'forrageiras',phase,now,expected_before_sha256='0'*64)
 def test_unrelated_snapshot_duplicate_composite_keys(self):
  states,effects,_=self.complete();phase,request,raw,now=effects[0]
  old={'agent_id':'historical-fixture','key':'unrelated','version':1,'ref':'sha256:'+'b'*64}
  for key,rows in (('memories',[old,old]),('sessions',[{'session_id':'old','agent_id':'x','closed':True}]*2),('messages',[{'message_id':'old'}]*2),('acks',[{'message_id':'old','recipient':'x'},{'message_id':'old','recipient':'y'}]),('receipts',[{'receipt_id':'old','request_sha256':'a'*64}]*2)):
   before,after=copy.deepcopy(states[0]),copy.deepcopy(states[1])
   before[key]+=copy.deepcopy(rows);after[key]+=copy.deepcopy(rows)
   with self.assertRaises(PermissionError):self.delta(before,after,request,raw,self.s.broker,self.plan,'forrageiras',phase,now)
if __name__ == "__main__":
    unittest.main()
