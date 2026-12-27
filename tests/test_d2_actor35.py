import sys,types,unittest,copy,json,hashlib
from datetime import datetime,timezone,timedelta
from uuid import UUID
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_delivery35 as p
from core.colony_postgres_broker import canonical,DOMAIN
from core.ring9_runtime import ROLES,digest
from core import colony_postgres_broker as broker
from test_p2_delivery35 import cycle
from core import p2_retention_actor35 as m
class Tests(unittest.TestCase):
 def run_actor(self,bad=False):
  c=cycle();role='general';who=c.ring.member(role);sessions={r:str(UUID(int=5000+i)) for i,r in enumerate(ROLES)}
  cfg={'seal':c.ring.seal,'actors':dict(c.ring.actors),'d1_cycle':c.id,'d1_chain':m.D1_CHAIN,
       'd1_receipts':m.D1_RECEIPTS,'nonce':'c'*32,'sessions':sessions}
  session=sessions[role];ring,cid=m.scope(cfg,role,who,session)
  now=m.NOT_BEFORE+timedelta(minutes=2)
  nonce=digest(['p2-retention-d2',cid,role,session])[:32]
  ch=p.assessment.make_challenge(role,'retention',nonce,now)
  key=Ed25519PrivateKey.generate();pub=key.public_key();actions=[];messages=[]
  def frame(x):return canonical(x)+b'\n'
  messages.append(frame({'mode':'P2_D2_RETENTION','cycle':cid,'role':role,'actor':who,'session':session}))
  def send(raw):
   obj=json.loads(raw)
   if 'state' in obj:actions.append(obj['state']);return
   signed=obj['request'];f=signed['frame'];pub.verify(bytes.fromhex(signed['signature']),canonical(f));op=f['action'];actions.append(op)
   if op in ('open','close'):data=session
   elif op=='read_memory':data=[[c.memory()['key'],1,{'ref':'sha256:'+'0'*64 if bad else p.LESSON_REF}]]
   else:data={'key':f['args']['key'],'version':1}
   result_text=json.dumps(data,ensure_ascii=True,sort_keys=True)
   receipt={'receipt_id':str(UUID(int=6000+len(actions))),'request_sha256':digest(f),'agent_id':who,'session_id':session,
            'generation':2,'action':op,'subject':f['args'].get('key',session),'result_sha256':hashlib.sha256(result_text.encode()).hexdigest(),
            'recorded_at':now.isoformat(),'repeated':False}
   messages.append(frame({'receipt':receipt,'data':data,'result_text':result_text}))
   if op=='read_memory':messages.append(frame({'source_hex':p.lesson_bytes().hex(),'challenge':ch}))
  with patch.object(broker.time,'time',return_value=now.timestamp()):
   if bad:
    with self.assertRaises(PermissionError):m.serve(cfg,role,who,session,key,lambda n:messages.pop(0),send,now=lambda:now)
   else:m.serve(cfg,role,who,session,key,lambda n:messages.pop(0),send,now=lambda:now)
  return actions
 def test_signed_4_operations(self):
  self.assertEqual(self.run_actor(),['open','read_memory','put_memory','close','P2_D2_ACTOR_OK'])
 def test_wrong_own_ref_denies_answer(self):
  self.assertEqual(self.run_actor(True),['open','read_memory'])
 def test_missing_duplicate_wrong_version(self):
  for rows in ([],[['p2.lesson.a',1,{'ref':m.REF}]]*2,[['p2.lesson.a',2,{'ref':m.REF}]]):
   with self.assertRaises(PermissionError):m.check_own_memory('a',rows)
if __name__=='__main__':
 unittest.main(verbosity=2)
