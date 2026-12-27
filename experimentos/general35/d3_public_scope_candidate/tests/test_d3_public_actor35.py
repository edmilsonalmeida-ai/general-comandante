"""D3 actor fixture tests; no network, DB or real identities."""
import hashlib,unittest,json
from uuid import uuid4
from datetime import datetime,timezone
from collections import deque
from dataclasses import asdict,replace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import d3_public_actor35 as m
class Test(unittest.TestCase):
 def setUp(self):
  self.keys={r:Ed25519PrivateKey.generate() for r in m.scope.ASSIGNMENTS};now=int(m.time.time())
  self.p=m.scope.Plan('a'*64,'b'*64,'c'*64,now-1,now+300,'d'*64,tuple(m.scope.Task(r,'new35-'+uuid4().hex,hashlib.sha256(r.encode()).hexdigest(),self.keys[r].public_key().public_bytes_raw().hex(),str(uuid4()),op,code,uuid4().hex) for r,(op,code) in m.scope.ASSIGNMENTS.items()))
 def binding(self,role):
  t=self.p.task(role);return m.LaunchBinding(t.role,t.actor,t.runtime,t.session,t.actor_public,self.p.seal,self.p.manifest,self.p.epoch,self.p.id,self.p.code_pin)
 def packet(self,role,r):
  t=self.p.task(role)
  if t.operation=='ibge_municipality_get':obj={'id':t.municipality,'nome':'Fixture','microrregiao':{'mesorregiao':{'UF':{'id':51,'sigla':'MT'}}}}
  else:obj=[m.ibge.SIDRA_HEADER,dict(NC='6',NN='Município',MC='45',MN='Pessoas',V='100',D1C=str(t.municipality),D1N='Fixture (MT)',D2C='93',D2N='População residente',D3C='2022',D3N='2022')]
  raw=json.dumps(obj).encode();adapter=m.ibge.IbgeLab(fixture_transport=lambda u:m.RawResponse(u,200,'application/json',raw))
  x=adapter.municipality(t.municipality) if t.operation=='ibge_municipality_get' else adapter.population_2022(t.municipality)
  return dict(plan_id=self.p.id,role=role,actor=t.actor,session=t.session,operation=t.operation,municipality=t.municipality,code_pin=self.p.code_pin,reservation_request_sha256=r['request_sha256'],reservation_receipt_id=r['receipt_id'],raw_hex=raw.hex(),content_type='application/json',value=asdict(x.value),evidence=asdict(x.evidence))
 def run_actor(self,role,mutate=None,mode="fixture",version=1):
  binding=replace(self.binding(role),mode=mode);t=self.p.task(role);outs=[];inbox=deque([m.canonical(dict(mode='D3_BROKER_MEDIATED_PUBLIC',plan_id=self.p.id,role=role,session=t.session))+b'\n'])
  def receive(n):return inbox.popleft()
  def send(raw):
   msg=json.loads(raw);outs.append(msg)
   if 'request' not in msg:return
   f=msg['request']['frame'];args=f['args'];value=t.session if f['action'] in ('open','close') else dict(key=args['key'],version=version)
   text=json.dumps(value,sort_keys=True);receipt=dict(receipt_id=str(uuid4()),generation=2,agent_id=t.actor,session_id=t.session,action=f['action'],subject=args.get('key',t.session),request_sha256=m.scope.hash_obj(f),result_sha256=hashlib.sha256(text.encode()).hexdigest(),repeated=False,recorded_at=datetime.now(timezone.utc).isoformat())
   inbox.append(m.canonical(dict(receipt=receipt,data=value,result_text=text))+b'\n')
   if args==m.scope.reservation(self.p,role):
    packet=self.packet(role,receipt)
    if mutate:mutate(packet)
    inbox.append(m.canonical(packet)+b'\n')
  try:m.serve(self.p.body,binding,self.keys[role],receive,send)
  except Exception as e:return outs,e
  return outs,None
 def test_all_seven_fixed_roles(self):
  for role in m.scope.ASSIGNMENTS:
   outs,error=self.run_actor(role);self.assertIsNone(error,repr(error));self.assertEqual([x['request']['frame']['action'] for x in outs[:4]],['open','put_memory','put_memory','close']);self.assertFalse(outs[-1]['native_plugin_grant'])
 def test_cross_and_tamper_stop_no_retry(self):
  for mutate in (lambda p:p.update(role='vigia'),lambda p:p.update(raw_hex='00'),lambda p:p['evidence'].update(source_url='https://evil.test'),lambda p:p.update(reservation_receipt_id=str(uuid4())),lambda p:p['value'].update(code=1),lambda p:p.update(code_pin='0'*64)):
   outs,error=self.run_actor('forrageiras',mutate);self.assertIsNotNone(error);self.assertEqual(len(outs),2)
 def test_fake_live_source_is_not_native_proof(self):
  def live_claim(p):p["evidence"].update(transport="live_http",cost_mode="unmetered_public_get")
  outs,error=self.run_actor("forrageiras",live_claim,mode="live_http")
  self.assertIsNone(error)
  self.assertEqual(outs[-1]["input_source_mode_claim"],"live_http")
  for flag in ("native_source_proven","native_host_attestation_proven","native_owner_approval_proven","native_plugin_grant","durable_fence_proven","semantic_learning_proven"):
   self.assertFalse(outs[-1][flag])
 def test_broker_version_must_be_exact_int(self):
  for wrong in (True,1.0,"1"):
   outs,error=self.run_actor("forrageiras",version=wrong)
   self.assertIsNotNone(error)
   self.assertEqual(len(outs),2)
 def test_binding_wrong_key_role_pin(self):
  b=self.binding('forrageiras')
  for bad,key in ((replace(b,actor='other'),self.keys['forrageiras']),(replace(b,plan_id='f'*64),self.keys['forrageiras']),(b,self.keys['vigia'])):
   with self.assertRaises(Exception):m.bind(self.p.body,bad,key,int(m.time.time()))
 def test_plan_bad_task_url(self):
  body=self.p.body;body['tasks'][0]['operands']['url']='https://evil.test'
  with self.assertRaises(Exception):m.plan_from_body(body)
if __name__=="__main__":unittest.main(verbosity=2)
