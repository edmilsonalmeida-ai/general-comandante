"""Protocol-only fixture: real Ed25519 signatures, in-memory DB transport (not Neon)."""
import io
from contextlib import contextmanager
import json
import queue
import threading
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from core.colony_registry import ColonyRegistry
from core.colony_postgres_broker import Authenticator, Binding, Broker, canonical, sign
from core.ring9_runtime import ROLES, Ring, EXPECTED, drive, worker, recv_frame, send_frame, digest, execute_plan
from core.ring9_actor_session import serve

class FixtureDB:
    def __init__(self):
        self.sessions, self.messages, self.acks, self.memory, self.receipts = {}, {}, set(), {}, []
        self.nonces = set()
    def connect(self):
        return FixtureConnection(self)
    def dispatch(self,p):
        op, a, s, d = p['action'], p['actor'], p['session'], p['args']
        if p['nonce'] in self.nonces or p['generation'] != 2:
            raise PermissionError('fixture replay')
        self.nonces.add(p['nonce'])
        if op != 'open' and self.sessions.get(s) != (a,False):
            raise PermissionError('fixture session')
        if op == 'open':
            if s in self.sessions: raise PermissionError('fixture reused session')
            self.sessions[s] = (a,False); value=s
        elif op == 'close':
            self.sessions[s] = (a,True); value=s
        elif op == 'read_memory':
            value=[[k,v,{'ref':r}] for (actor,k,v),r in self.memory.items() if actor==a]
        elif op == 'put_memory':
            self.memory[a,d['key'],d['version']]=d['value']; value={'key':d['key'],'version':d['version']}
        elif op in ('send','reply'):
            if op == 'reply':
                parent=self.messages[d['reply_to']]
                if (parent['sender'],parent['recipient'],parent['reply_to']) != (d['peer'],a,None):
                    raise PermissionError('fixture reply relation')
            mid=d['message_id']; self.messages[mid]={'message_id':mid,'sender':a,'recipient':d['peer'],
                     'reply_to':d.get('reply_to'),'payload':{'ref':d['value']}}; value=mid
        elif op == 'ack':
            mid=d['message_id']; assert self.messages[mid]['recipient']==a; self.acks.add(mid); value=mid
        elif op == 'read_messages':
            value=[{**m,'acknowledged':m['message_id'] in self.acks} for m in self.messages.values() if a in (m['sender'],m['recipient'])]
        else:
            raise AssertionError(op)
        raw=canonical(value).decode('ascii')
        receipt={'receipt_id':str(uuid4()),'generation':2,'agent_id':a,'session_id':s,'action':op,
                 'subject':d.get('message_id',d.get('key',s)),'request_sha256':p['request_sha256'],
                 'result_sha256':sha256(raw.encode()).hexdigest(),'repeated':False,
                 'recorded_at':datetime.now(timezone.utc).isoformat()}
        self.receipts.append(receipt)
        return {'result_text':raw,'receipt':receipt}
class FixtureConnection:
    def __init__(self, db):self.db=db;self.result=None;self.autocommit=None
    def cursor(self):return self
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,sql,p=None):
        if p is not None:self.result=self.db.dispatch(json.loads(p[0]))
    def fetchone(self):return (self.result,)
    def commit(self):pass
    def rollback(self):pass
    def close(self):pass

class RingTests(unittest.TestCase):
    def setUp(self):
        self.actors={r:'fixture-'+r for r in ROLES}
        self.keys={r:Ed25519PrivateKey.generate() for r in ROLES}
        public={self.actors[r]:self.keys[r].public_key().public_bytes(Encoding.Raw,PublicFormat.Raw) for r in ROLES}
        manifest={'version':'fixture-gen2','agents':[dict(agent_id=self.actors[r],role=r,status='BOUND',runtime_binding='fixture-'+r,memory_ref='fixture-mem-'+r,capabilities=['broker35']) for r in ROLES]}
        inventory=Path(__file__).resolve().parents[1]/'docs/missoes/role_inventory35.json'
        registry=ColonyRegistry(manifest,inventory_path=inventory)
        auth=Authenticator(public,audience='fixture',epoch='fixture-gen2',generation=2,manifest_digest=registry.digest)
        self.db=FixtureDB()
        bindings={self.actors[r]:Binding(self.actors[r],'general35_'+r,'fixture-'+r) for r in ROLES}
        self.broker=Broker(self.db.connect,auth,registry,bindings)
        self.ring=Ring(self.broker.seal,self.actors)
    @contextmanager
    def channel(self,role,phase,session,alter=None):
        incoming,outgoing=queue.Queue(),queue.Queue(); failures=[]
        def run_worker():
            try:
                def actor_send(raw):
                    if alter:
                        packet=json.loads(raw)
                        if "request" in packet:raw=canonical({"request":alter(packet["request"])})+b"\n"
                    incoming.put(raw)
                serve(self.ring,role,phase,session,self.keys[role],lambda n:outgoing.get(timeout=2),actor_send)
            except BaseException as exc:failures.append(exc)
        t=threading.Thread(target=run_worker,daemon=True); t.start()
        try: yield (lambda n:incoming.get(timeout=2),outgoing.put)
        finally:t.join(3)
        if failures:raise failures[0]
    def run_phase(self,role,phase,session=None,alter=None):
        session=session or str(uuid4())
        with self.channel(role,phase,session,alter) as (receive,send):
            return drive(self.broker,self.ring,role,phase,session,receive,send)
    def readback(self):
        return {"seal":self.ring.seal,"old_receipt_count":77,"old_receipt_digest":"a"*64,
                "sessions":[{"session_id":s,"agent_id":a,"closed":closed} for s,(a,closed) in self.db.sessions.items()],
                "receipts":list(self.db.receipts),"messages":list(self.db.messages.values()),
                "acks":[{"message_id":m,"recipient":self.db.messages[m]["recipient"]} for m in self.db.acks],
                "memories":[{"agent_id":a,"key":k,"version":v,"ref":ref} for (a,k,v),ref in self.db.memory.items()]}
    def test_plan_readback_and_no_retry(self):
        summary=execute_plan(self.broker,self.ring,self.channel,lambda:str(uuid4()),self.readback)
        self.assertEqual(summary["status"],"TECHNICAL_READBACK_MATCH")
        self.assertEqual(summary["receipts"],162)
        with self.assertRaises(PermissionError):
            execute_plan(self.broker,self.ring,self.channel,lambda:str(uuid4()),self.readback)
        self.assertEqual(len(self.db.receipts),162)
    def test_swapped_future_roles_denied_before_effect(self):
        actors=dict(self.actors); actors["micelio"],actors["vigia"]=actors["vigia"],actors["micelio"]
        bad=Ring(self.ring.seal,actors); out=[]
        with self.assertRaises(PermissionError):drive(self.broker,bad,"general",1,str(uuid4()),lambda n: b"",out.append)
        self.assertEqual(out,[]); self.assertEqual(self.db.receipts,[])
    def test_readback_missing_reply_is_not_success(self):
        def bad():
            result=self.readback()
            if result["messages"]:result["messages"].pop()
            return result
        with self.assertRaises(PermissionError):execute_plan(self.broker,self.ring,self.channel,lambda:str(uuid4()),bad)
        self.assertEqual(len(self.db.receipts),162)
    def test_full_signed_ring(self):
        receipts=[]
        for phase in (1,2,3):
            for role in ROLES:receipts.extend(self.run_phase(role,phase))
        self.assertEqual(dict(sessions=len(self.db.sessions),receipts=len(receipts),messages=len(self.db.messages),acks=len(self.db.acks),memories=len(self.db.memory)),EXPECTED)
        self.assertEqual(len(set(r['receipt_id'] for r in receipts)),162)
        self.assertTrue(all(closed for _,closed in self.db.sessions.values()))
        self.assertEqual(sum(m['reply_to'] is not None for m in self.db.messages.values()),9)
        for r in ROLES:
            mine=[x for x in self.db.sessions.values() if x[0]==self.actors[r]]
            self.assertEqual(len(mine),3)
    def test_actor_denies_peer_override_before_sign(self):
        role="general"; sid=str(uuid4()); wrong={"seal":self.ring.seal,"actors":dict(self.ring.actors),"role":"vigia","phase":1,"session":sid};out=[]
        class NeverSigner:
            def sign(self,raw):raise AssertionError("must not sign peer override")
        with self.assertRaises(PermissionError):serve(self.ring,role,1,sid,NeverSigner(),lambda n:canonical(wrong)+b"\n",out.append)
        self.assertEqual(out,[])
        wrong["role"]=role; wrong["phase"]=True
        with self.assertRaises(PermissionError):serve(self.ring,role,1,sid,NeverSigner(),lambda n:canonical(wrong)+b"\n",out.append)
        self.assertEqual(out,[])
    def test_wrong_identity_rejects_before_db(self):
        r=ROLES[0]; s=str(uuid4()); bad=sign(self.keys[ROLES[1]],self.ring.seal,self.actors[r],s,'open',{})
        with self.assertRaises(PermissionError):self.broker.prepare(bad)
        self.assertEqual(len(self.db.sessions),0)
    def test_old_generation_seal_rejected(self):
        r=ROLES[0]; bad=sign(self.keys[r],'0'*64,self.actors[r],str(uuid4()),'open',{})
        with self.assertRaises(PermissionError):self.broker.prepare(bad)
    def test_malformed_or_duplicate_frame(self):
        for raw in (b'{"a":1,"a":2}\n',b'{ "a":1}\n',b'{"a":1}',b'{}\n\n',b' '*16384+b'\n'):
            with self.subTest(raw=raw[:20]),self.assertRaises((PermissionError,ValueError)):
                recv_frame(lambda n:raw)
    def test_role_plan_is_immutable(self):
        self.actors['general']='changed';self.assertEqual(self.ring.member('general'),'fixture-general')
        with self.assertRaises(TypeError):self.ring.actors['general']='changed'
    def test_read_memory_drift(self):
        role='general'; self.run_phase(role,1)
        with self.assertRaises(PermissionError):self.ring.check_memory(role,2,[[self.ring.task,2,{'ref':'bad'}]])
        with self.assertRaises(PermissionError):self.ring.check_memory(role,1,[[self.ring.task,1,{'ref':'bad'}]])
    def test_missing_reply_and_forged_ack(self):
        role='general'; expected=self.ring.expected_messages(role,3,4)
        rows=list(expected.values()); self.ring.check_messages(role,3,4,rows)
        with self.assertRaises(PermissionError):self.ring.check_messages(role,3,4,rows[:-1])
        forged=[dict(r) for r in rows]; forged[0]['acknowledged']=not forged[0]['acknowledged']
        with self.assertRaises(PermissionError):self.ring.check_messages(role,3,4,forged)
        reply=[dict(r) for r in rows]; next(r for r in reply if r['reply_to'])['reply_to']=str(uuid4())
        with self.assertRaises(PermissionError):self.ring.check_messages(role,3,4,reply)
    def test_early_phase_blocks_without_recovery_claim(self):
        with self.assertRaises(PermissionError):self.ring.check_memory('general',2,[])
    def test_wrong_role_step_blocks_before_effect(self):
        role='general'; session=str(uuid4()); rec=[]
        wrong=sign(self.keys[role],self.ring.seal,self.actors[role],session,'read_messages',{})
        raw=canonical({'request':wrong})+b'\n'
        with self.assertRaises(PermissionError):drive(self.broker,self.ring,role,1,session,lambda n:raw,rec.append)
        self.assertEqual(self.db.receipts,[])

if __name__=='__main__': unittest.main()
