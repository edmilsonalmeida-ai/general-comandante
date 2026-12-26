import unittest,copy
from datetime import datetime,timezone,timedelta
from uuid import UUID,uuid5
from unittest.mock import patch
from core import p2_delivery35 as p
from core.p2_delivery_actor35 import LocalScope,make_answer
from core.ring9_runtime import Ring,ROLES,digest

DT=datetime(2026,12,26,18,45,tzinfo=timezone.utc)
def cycle():
    return p.Cycle(Ring('a'*64,{r:'actor'+str(i) for i,r in enumerate(ROLES)}),
        'b'*32,{r:str(UUID(int=i+1)) for i,r in enumerate(ROLES)})
def param(c,r,op,args):
    return {'actor':c.ring.member(r),'session':c.sessions[r],'generation':2,'seal':c.ring.seal,
            'action':op,'args':args,'request_sha256':'f'*64}
def read(c,r,rows):
    q=param(c,r,'read_messages',{})
    return q,{'receipt':{'request_sha256':'f'*64,'agent_id':c.ring.member(r),'session_id':c.sessions[r],
                          'generation':2,'action':'read_messages','repeated':False},'data':rows}

class DeliveryContractTests(unittest.TestCase):
    def test_exact_one_lesson_scope_among_unresolved_refs(self):
        c=cycle();r='ciencias'
        other={'message_id':'unrelated','payload':{'ref':'sha256:'+'0'*64}}
        q,o=read(c,r,[other,{**c.message(r),'acknowledged':False}])
        seen=[]
        raw=p.resolve_one_delivery(c,r,q,o,lambda scope: seen.append(scope) or True)
        self.assertEqual(raw,p.lesson_bytes())
        self.assertEqual(len(seen),2)
        self.assertTrue(all(x.subject==c.message_id(r) and x.reference==p.LESSON_REF for x in seen))
    def test_recipient_swap_duplicate_authority_and_ack_refused(self):
        c=cycle();r='ciencias'
        target={**c.message(r),'acknowledged':False}
        for rows in ([target,target],[dict(target,recipient=c.ring.member('vigia'))],
                     [dict(target,acknowledged=True)], [dict(target,payload={'ref':'sha256:'+'0'*64})], []):
            q,o=read(c,r,rows)
            with self.assertRaises(PermissionError): p.resolve_one_delivery(c,r,q,o,lambda scope:True)
        q,o=read(c,r,[target])
        with self.assertRaises(PermissionError):p.resolve_one_delivery(c,r,q,o,lambda scope:False)
        answers=iter([True,False])
        with self.assertRaises(PermissionError):p.resolve_one_delivery(c,r,q,o,lambda scope:next(answers))
    def test_role_session_challenge_binding_actual_bytes_and_grade(self):
        c=cycle();raw=p.lesson_bytes()
        for r in ROLES:
            prior=(); used=frozenset()
            for j,s in enumerate(p.STAGES):
                t=DT+timedelta(seconds=j)
                ch=c.challenge(r,s,t);local=LocalScope(c.id,r,c.ring.member(r),c.sessions[r])
                ans,args=make_answer(local,ch,raw)
                grade,out=p.verify_signed_answer(c,r,ch,ans,raw,param(c,r,'put_memory',args),
                    now=t,prior=prior,used_ids=used)
                self.assertEqual(args,out);self.assertEqual(grade.stage,s)
                prior+=(grade,);used|={grade.assessment_id}
            self.assertEqual(len(used),2)
    def test_wrong_bytes_signature_scope_and_replay(self):
        c=cycle();r='vigia';raw=p.lesson_bytes();ch=c.challenge(r,'comprehension',DT)
        ans,args=make_answer(LocalScope(c.id,r,c.ring.member(r),c.sessions[r]),ch,raw)
        q=param(c,r,'put_memory',args)
        for qq,aa,ss,uu in [(q,ans+b' ',raw,frozenset()),(dict(q,actor='other'),ans,raw,frozenset()),
                (dict(q,args=dict(args,value='sha256:'+'1'*64)),ans,raw,frozenset()),
                (q,ans,raw+b' ',frozenset()),(q,ans,raw,frozenset({ch['assessment_id']}))]:
            with self.assertRaises((PermissionError,ValueError)):
                p.verify_signed_answer(c,r,ch,aa,ss,qq,now=DT,prior=(),used_ids=uu)
        with self.assertRaises(PermissionError):make_answer(LocalScope(c.id,r,c.ring.member(r),c.sessions['conselho']),ch,raw)
    def test_append_only_refuses_old_row_replacement_and_duplicate(self):
        before={'seal':'a'*64,'old_receipt_count':77,'old_receipt_digest':p.OLD_RECEIPT_PIN}
        extra={};after=dict(before)
        for k,n in p.BASE.items():
            key=p._index
            def rows(start,stop):
                if k=='sessions':return [{'session_id':str(i),'closed':True} for i in range(start,stop)]
                if k=='receipts':return [{'receipt_id':str(i),'marker':True} for i in range(start,stop)]
                if k=='memories':return [{'agent_id':'a','key':str(i),'version':1,'ref':'r'} for i in range(start,stop)]
                return [{'message_id':str(i),'marker':True} for i in range(start,stop)]
            before[k]=rows(0,n);extra[k]=rows(n,n+p.DELTA[k]);after[k]=copy.deepcopy(before[k])+copy.deepcopy(extra[k])
        self.assertEqual(p.append_only(before,after),extra)
        bad=copy.deepcopy(after);bad['receipts'][0]['marker']=False
        with self.assertRaises(PermissionError):p.append_only(before,bad)
        bad=copy.deepcopy(after);bad['memories'][-1]=bad['memories'][0]
        with self.assertRaises(PermissionError):p.append_only(before,bad)
        with self.assertRaises(PermissionError):p.validate_start(cycle(),before)
    def test_expected_op_counts_and_messages(self):
        c=cycle();counts=[]
        for r in ROLES:
            ans={s:{'key':'k'+str(i),'value':'sha256:'+'0'*64,'version':1} for i,s in enumerate(p.STAGES)}
            counts.append(len(p.steps(c,r,ans)))
        self.assertEqual(sum(counts),69);self.assertEqual(len({c.message_id(r) for r in p.LEARNERS}),8)
        with self.assertRaises(PermissionError):c.message_id('micelio')
