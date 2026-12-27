import copy,json,unittest
from datetime import timedelta
from hashlib import sha256
from uuid import UUID
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_retention_carry_actor35 as m,p2_retention_rows35 as rows
from core import colony_postgres_broker as broker,p2_delivery35 as p
from core.ring9_runtime import ROLES,digest
from test_p2_delivery35 import cycle,observed

class Tests(unittest.TestCase):
    def run_role(self,role,mut=None):
        c=cycle();actor=c.ring.member(role);sessions={r:str(UUID(int=5000+i)) for i,r in enumerate(ROLES)}
        session=sessions[role];now=m.old.NOT_BEFORE+timedelta(minutes=5)
        base={'seal':c.ring.seal,'actors':dict(c.ring.actors),'d1_cycle':c.id,
              'd1_chain':m.old.D1_CHAIN,'d1_receipts':m.old.D1_RECEIPTS,'nonce':'c'*32,'sessions':sessions}
        _,cid=m.old.scope(base,role,actor,session)
        first=ROLES[0];fp={'domain':broker.DOMAIN,'seal':c.ring.seal,'actor':c.ring.member(first),
             'session':sessions[first],'action':'read_memory','args':{},'issued':int(now.timestamp())-30,
             'expires':int(now.timestamp())+30,'nonce':'d'*48}
        legacy=[['prior.one',1,{'ref':'opaque-one'}],['prior.two',2,{'ref':'opaque-two'}]] if role==first else [['prior.three',1,{'ref':'opaque-three'}]]
        data=[[c.memory()['key'],1,{'ref':p.LESSON_REF}],*legacy]
        def result(f,d,serial,stamp=now):
            raw=json.dumps(d,ensure_ascii=True,sort_keys=True)
            return {'receipt':{'receipt_id':str(UUID(int=serial)),'request_sha256':digest(f),
                       'agent_id':f['actor'],'session_id':f['session'],'generation':2,'action':f['action'],
                       'subject':f['args'].get('key',f['session']),'result_sha256':sha256(raw.encode()).hexdigest(),
                       'recorded_at':stamp.isoformat(),'repeated':False},'data':d,'result_text':raw}
        o=result(fp,data,9000,now-timedelta(seconds=10))
        pins={'plan_sha256':'a'*64,'request_sha256':digest(fp),'result_sha256':o['receipt']['result_sha256'],'receipt_id':o['receipt']['receipt_id']}
        cfg={'retention':base,'carry':pins if role==first else {'plan_sha256':pins['plan_sha256']},'legacy':sorted(rows.legacy_pin(x) for x in legacy)}
        proof={'domain':m.CARRY_DOMAIN,'cycle':cid,'role':role,'actor':actor,'session':session,'nonce':'e'*64,**pins}
        initial=({'mode':'P2_D2_CARRY_SIGNER','challenge':proof,'frame':fp,'result':o} if role==first else
                 {'mode':'P2_D2_RETENTION','cycle':cid,'role':role,'actor':actor,'session':session})
        nonce=digest(['p2-retention-d2',cid,role,session])[:32]
        ch=p.assessment.make_challenge(role,'retention',nonce,now)
        src={'source_hex':p.lesson_bytes().hex(),'challenge':ch}
        if mut:mut(cfg,initial,data,src)
        messages=[];actions=[];key=Ed25519PrivateKey.generate();pub=key.public_key()
        def frame(x):return broker.canonical(x)+bytes([10])
        messages.append(frame(initial))
        if role==first:messages.append(frame(src))
        def send(raw):
            packet=json.loads(raw)
            if 'possession' in packet:
                q=packet['possession'];self.assertEqual(q['challenge'],proof)
                pub.verify(bytes.fromhex(q['signature']),broker.canonical(proof));actions.append('possession');return
            if 'state' in packet:actions.append(packet['state']);return
            q=packet['request'];f=q['frame'];pub.verify(bytes.fromhex(q['signature']),broker.canonical(f))
            op=f['action'];actions.append(op)
            value=(session if op in ('open','close') else data if op=='read_memory' else {'key':f['args']['key'],'version':1})
            messages.append(frame(result(f,value,10000+len(actions))))
            if op=='read_memory':messages.append(frame(src))
        with patch.object(broker.time,'time',return_value=now.timestamp()):
            if mut:
                with self.assertRaises((PermissionError,ValueError,TypeError)):m.serve(cfg,role,actor,session,key,lambda n:messages.pop(0),send,now=lambda:now)
            else:m.serve(cfg,role,actor,session,key,lambda n:messages.pop(0),send,now=lambda:now)
        return actions
    def test_first_2_only_and_nonbroker_possession(self):
        self.assertEqual(self.run_role(ROLES[0]),['possession','put_memory','close','P2_D2_ACTOR_OK'])
    def test_remaining_8_normal_4(self):
        for role in ROLES[1:]:
            self.assertEqual(self.run_role(role),['open','read_memory','put_memory','close','P2_D2_ACTOR_OK'])
    def test_first_wrong_pin_nonce_role_and_raw(self):
        for mutate in (
            lambda c,i,d,s:i['challenge'].update(plan_sha256='f'*64),
            lambda c,i,d,s:i['challenge'].update(domain=broker.DOMAIN),
            lambda c,i,d,s:i['challenge'].update(role='vigia'),
            lambda c,i,d,s:i['challenge'].update(nonce='x'),
            lambda c,i,d,s:i['frame'].update(nonce='a'*48),
            lambda c,i,d,s:i['result'].update(result_text='[]'),
            lambda c,i,d,s:i['result']['receipt'].update(receipt_id=str(UUID(int=3))),
            lambda c,i,d,s:c.update(legacy=['b'*64,'f'*64]),
            lambda c,i,d,s:i['result']['receipt'].update(repeated=True),
        ):self.assertEqual(self.run_role(ROLES[0],mutate),[])
    def test_first_wrong_recovered_source_no_broker_action(self):
        self.assertEqual(self.run_role(ROLES[0],lambda c,i,d,s:s.update(source_hex='00')),['possession'])
    def test_regular_legacy_and_target_denied(self):
        for mutate in (
            lambda c,i,d,s:d[0][2].update(ref='sha256:'+'0'*64),
            lambda c,i,d,s:d.append(copy.deepcopy(d[1])),
            lambda c,i,d,s:d[1][2].update(ref='unknown-opaque'),
            lambda c,i,d,s:d.pop(),
        ):self.assertEqual(self.run_role(ROLES[1],mutate),['open','read_memory'])
    def test_other_roles_never_receive_first_receipt(self):
        self.assertEqual(self.run_role(ROLES[1],lambda c,i,d,s:c['carry'].update(receipt_id=str(UUID(int=1)))),[])
    def test_extra_fields_or_unknown_config_denied(self):
        self.assertEqual(self.run_role(ROLES[0],lambda c,i,d,s:i['challenge'].update(extra=True)),[])
        self.assertEqual(self.run_role(ROLES[0],lambda c,i,d,s:c.update(anything=True)),[])
if __name__=='__main__':unittest.main(verbosity=2)
