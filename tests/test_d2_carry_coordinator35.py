import unittest,copy,queue,threading
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_retention_carry_coordinator35 as co,p2_retention_carry_journal35 as c
from core import p2_retention_carry_actor35 as actor,p2_retention_actor35 as old,p2_retention35 as r
from core import colony_postgres_broker as cb,p2_delivery35 as p
from core.ring9_runtime import ROLES,digest
from test_p2_delivery35 import observed

class TestIntegratedCarry(unittest.TestCase):
    def test_nine_authenticated_actor_threads_two_carried_34_new(self):
        import test_d2_reconcile35,test_d2_retention35
        f=test_d2_reconcile35.TestReconcile();f.setUp();self.addCleanup(f.doCleanups)
        store=test_d2_retention35.MemoryOnlyStore();self.addCleanup(store.conn.close)
        cy=f.c;after=copy.deepcopy(f.after);opaque={role:frozenset() for role in ROLES};opaque[ROLES[0]]=f.pins
        keys={role:Ed25519PrivateKey.generate() for role in ROLES}
        calls=[];threads=[];hist='a'*64
        class Fake:
            auth=SimpleNamespace(public={cy.ring.member(k):v.public_key().public_bytes_raw().hex() for k,v in keys.items()})
            registry=None;bindings=None
            def prepare(self,request):
                frame=request['frame'];role=next(k for k in ROLES if cy.ring.member(k)==frame['actor'])
                keys[role].public_key().verify(bytes.fromhex(request['signature']),cb.canonical(frame))
                return {**frame,'generation':2,'space':'e'*64,'role':'general35_'+role,'request_sha256':digest(frame)}
        fake=Fake()
        class Snapshot:
            _history=hist
            def __call__(self):return copy.deepcopy(after)
        origin=SimpleNamespace(d2_audit=f.orig,d1_path='fixture')
        admission=SimpleNamespace(cycle=cy,lease=lambda:True,verify_original=lambda:True,pg_current=co.stable_snapshot(copy.deepcopy(after)),
            history_digest=hist,read_result=f.read_result,read_parameter=f.q1,read_nonce=f.q1['nonce'],opaque_by_role=opaque,origin=origin)
        class Channel:
            @contextmanager
            def carry_channel(self,role,cycle,plan,receipt,pins):
                outgoing=queue.Queue();incoming=queue.Queue();errors=[]
                retention={'seal':cy.ring.seal,'actors':dict(cy.ring.actors),'d1_cycle':cy.prior.cycle.id,
                           'd1_chain':cy.prior.chain,'d1_receipts':cy.prior.receipt_set,'nonce':cy.nonce,'sessions':dict(cy.sessions)}
                meta={'plan_sha256':plan}
                if role==ROLES[0]:meta.update({k:receipt[k] for k in ('request_sha256','result_sha256','receipt_id')})
                else:self_ref.assertIsNone(receipt)
                cfg={'retention':retention,'carry':meta,'legacy':sorted(pins)}
                def worker():
                    try:actor.serve(cfg,role,cy.ring.member(role),cy.sessions[role],keys[role],
                        lambda n:incoming.get(timeout=6),outgoing.put,now=lambda:f.now)
                    except BaseException as e:errors.append(e)
                t=threading.Thread(target=worker);threads.append(t);t.start()
                try:yield lambda n:outgoing.get(timeout=6),incoming.put
                finally:t.join(6);self_ref.assertFalse(t.is_alive());self_ref.assertFalse(errors)
        self_ref=self
        def capture(broker,request,admit):
            q=broker.prepare(request);admit(q);role=q['role'].removeprefix('general35_');op=q['action'];a=q['args'];sid=q['session']
            calls.append((role,op))
            data=(sid if op in ('open','close') else [[cy.prior.cycle.memory()['key'],1,{'ref':p.LESSON_REF}]] if op=='read_memory' else {'key':a['key'],'version':1})
            res=observed(cy,role,q,data,f.now,90100+len(calls));after['receipts'].append(res['receipt'])
            if op=='open':after['sessions'].append({'session_id':sid,'agent_id':q['actor'],'closed':False})
            elif op=='close':next(s for s in after['sessions'] if s['session_id']==sid)['closed']=True
            elif op=='put_memory':after['memories'].append({'agent_id':q['actor'],'key':a['key'],'version':1,'ref':a['value']})
            return {'parameter':q,'result':res}
        with patch.object(co,'check_binding'),patch.object(co,'Broker',return_value=fake),patch.object(co,'HostReadback',return_value=Snapshot()),patch.object(c,'capture_once',side_effect=capture),patch.object(r,'_read_scoped_source',side_effect=lambda path,cycle,role,scope,lease:cycle.prior.roles[role].source),patch.object(old,'D1_CHAIN',cy.prior.chain),patch.object(old,'D1_RECEIPTS',cy.prior.receipt_set),patch.object(cb.time,'time',return_value=f.now.timestamp()):
            result,_=co.coordinate(None,fake,Channel(),admission,store)
        self.assertEqual((len(threads),len(calls),result['carried_receipts'],result['newly_executed_receipts']),(9,34,2,34))
        self.assertNotIn((ROLES[0],'open'),calls);self.assertNotIn((ROLES[0],'read_memory'),calls)
        self.assertEqual(len(after['receipts']),267)
