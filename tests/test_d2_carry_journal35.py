import copy,unittest
from unittest.mock import patch
from hashlib import sha256
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_retention_carry_journal35 as c,p2_retention_journal35 as d
from core import p2_delivery35 as p,p2_journal35 as j,p2_retention35 as r
from core.p2_solver35 import solve,canonical
from core.colony_postgres_broker import canonical as broker_canonical
from core.ring9_runtime import ROLES
from test_p2_delivery35 import param,observed
class TestCarry(unittest.TestCase):
    def setUp(self):
        import test_d2_reconcile35,test_d2_retention35
        f=test_d2_reconcile35.TestReconcile();f.setUp();self.addCleanup(f.doCleanups)
        self.f=f;self.store=test_d2_retention35.MemoryOnlyStore();self.addCleanup(self.store.conn.close)
        self.c=f.c;self.after=copy.deepcopy(f.after);self.opaque={role:frozenset() for role in ROLES};self.opaque[ROLES[0]]=f.pins
        self.key=Ed25519PrivateKey.generate();self.public=self.key.public_key().public_bytes_raw().hex()
        self.challenge=c.possession_challenge(self.c,self.after,f.read_result,self.opaque,'a'*64)
        self.proof={'challenge':self.challenge,'signature':self.key.sign(broker_canonical(self.challenge)).hex()}
        self.lease=True;self.original=True;self.calls=[];self.serial=0
        self.source_patch=patch.object(r,'_read_scoped_source',side_effect=lambda path,cycle,role,scope,lease:cycle.prior.roles[role].source)
        self.source_patch.start();self.addCleanup(self.source_patch.stop)
    def create(self,**kw):
        v=dict(store=self.store,cycle=self.c,original=self.f.orig,pg_current=self.after,pg_read=self.f.read_result,
               pg_nonce=self.f.q1['nonce'],opaque=self.opaque,lease=lambda:self.lease,original_verify=lambda:self.original,
               d1_path='fixture-D1',challenge=self.challenge,proof=self.proof,public=self.public)
        v.update(kw);return c.CarryLedger.create(**v)
    def effect(self,ledger,role,op,args,attempt=None):
        self.serial+=1;sid=self.c.sessions[role];actor=self.c.ring.member(role)
        q=param(self.c,role,op,args,self.f.now,20000+self.serial)
        if op in ('open','close'):data=sid
        elif op=='read_memory':data=[[self.c.prior.cycle.memory()['key'],1,{'ref':p.LESSON_REF}]]
        else:data={'key':args['key'],'version':1}
        res=observed(self.c,role,q,data,self.f.now,90000+self.serial)
        def capture(broker,request,admit):
            admit(q);self.calls.append((role,op));return {'parameter':q,'result':res}
        with patch.object(c,'capture_once',side_effect=capture):ledger.perform(None,None,role,attempt)
        self.after['receipts'].append(res['receipt'])
        if op=='open':self.after['sessions'].append({'session_id':sid,'agent_id':actor,'closed':False})
        elif op=='close':
            next(s for s in self.after['sessions'] if s['session_id']==sid)['closed']=True
        elif op=='put_memory':self.after['memories'].append({'agent_id':actor,'key':args['key'],'version':1,'ref':args['value']})
    def test_two_carried_and_34_new_composite(self):
        ledger=self.create()
        for role in ROLES:
            if role!=ROLES[0]:
                self.effect(ledger,role,'open',{});self.effect(ledger,role,'read_memory',{})
            source,ch=ledger.recover_and_issue(role);answer=canonical(solve(ch,__import__('json').loads(source)))
            args=p.answer_args(self.c,role,ch,sha256(answer).hexdigest())
            self.effect(ledger,role,'put_memory',args,(ch,answer));self.effect(ledger,role,'close',{})
        result=ledger.finish(self.after)
        self.assertEqual((len(self.calls),result['carried_receipts'],result['newly_executed_receipts']),(34,2,34))
        self.assertNotIn((ROLES[0],'open'),self.calls);self.assertNotIn((ROLES[0],'read_memory'),self.calls)
        self.assertEqual(d.audit(self.store.conn)[2],'COMPLETE');self.assertEqual(len(self.after['receipts']),267)
    def test_wrong_signer_no_new_file(self):
        other=Ed25519PrivateKey.generate()
        proof={'challenge':self.challenge,'signature':other.sign(broker_canonical(self.challenge)).hex()}
        with self.assertRaises(Exception):self.create(proof=proof)
        self.assertFalse(self.store.allocated)
    def test_original_loss_no_new_file(self):
        self.original=False
        with self.assertRaises(PermissionError):self.create()
        self.assertFalse(self.store.allocated)
    def test_no_replay_open_and_no_retry(self):
        ledger=self.create()
        role=ROLES[0];q=param(self.c,role,'open',{},self.f.now,21000)
        def capture(broker,request,admit):
            self.calls.append(1);admit(q)
        with patch.object(c,'capture_once',side_effect=capture):
            for _ in range(2):
                with self.assertRaises(PermissionError):ledger.perform(None,None,role)
        self.assertEqual(len(self.calls),1);self.assertEqual(len(d.audit(self.store.conn)[5]),2)
    def test_lease_loss_after_claim_keeps_pending_no_retry(self):
        ledger=self.create();role=ROLES[0];source,ch=ledger.recover_and_issue(role)
        answer=canonical(solve(ch,__import__('json').loads(source)));args=p.answer_args(self.c,role,ch,sha256(answer).hexdigest())
        q=param(self.c,role,'put_memory',args,self.f.now,23000)
        def capture(broker,request,admit):
            admit(q);self.calls.append(1);self.lease=False;raise RuntimeError()
        with patch.object(c,'capture_once',side_effect=capture):
            for _ in range(2):
                with self.assertRaises(PermissionError):ledger.perform(None,None,role,(ch,answer))
        self.assertEqual(self.calls,[1]);data=d.audit(self.store.conn);self.assertEqual(len(data[5]),3);self.assertTrue(data[6])
