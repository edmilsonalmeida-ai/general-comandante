import unittest,copy,json
from hashlib import sha256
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
def param(c,r,op,args,t=DT,serial=1):
    frame={'domain':p.DOMAIN,'actor':c.ring.member(r),'session':c.sessions[r],'seal':c.ring.seal,
           'action':op,'args':args,'issued':int(t.timestamp()),'expires':int(t.timestamp())+30,
           'nonce':format(serial,'048x')}
    return {**frame,'generation':2,'space':'e'*64,'role':'general35_'+r,'request_sha256':digest(frame)}
def observed(c,r,q,data,t=DT,serial=1000):
    raw=json.dumps(data,ensure_ascii=True,sort_keys=True)
    return {'receipt':{'receipt_id':str(UUID(int=serial)),'request_sha256':q['request_sha256'],
                       'agent_id':c.ring.member(r),'session_id':c.sessions[r],
                       'generation':2,'action':q['action'],'subject':q['args'].get('message_id',q['args'].get('key',c.sessions[r])),
                       'result_sha256':sha256(raw.encode()).hexdigest(),'recorded_at':t.isoformat(),'repeated':False},
            'data':data,'result_text':raw}
def read(c,r,rows):
    q=param(c,r,'read_messages',{})
    return q,observed(c,r,q,rows)

def baseline_fixture(c):
    # Deliberately synthetic prior receipts; only test patches the frozen LIVE digest.
    ring=c.ring
    old={'seal':ring.seal,'old_receipt_count':77,'old_receipt_digest':p.OLD_RECEIPT_PIN,
       'sessions':[{'session_id':str(UUID(int=100+i*3+j)),'agent_id':ring.member(r),'closed':True}
                   for i,r in enumerate(ROLES) for j in range(3)],
       'receipts':[{'receipt_id':str(UUID(int=2000+i)),'fixture':True} for i in range(162)],
       'messages':[],'acks':[],'memories':[]}
    for r in ROLES:
        for a in (ring.question(r),ring.reply(r)):
            old['messages'].append({'message_id':a['message_id'],'sender':ring.member(r),
                'recipient':a['peer'],'reply_to':a.get('reply_to'),'payload':{'ref':a['value']}})
            old['acks'].append({'message_id':a['message_id'],'recipient':a['peer']})
        old['memories'].append({'agent_id':ring.member(r),'key':ring.task,'version':1,'ref':ring.memory(r)['value']})
    return old

def cycle_fixture(c,before):
    after=copy.deepcopy(before);attempts={};ops={};n=0;lesson=p.lesson_bytes()
    for r in ('micelio',)+p.LEARNERS:
        prefix=p.steps(c,r,{s:{} for s in p.STAGES})[:-3];answers={};scope=LocalScope(c.id,r,c.ring.member(r),c.sessions[r])
        for j,s in enumerate(p.STAGES):
            ch=c.challenge(r,s,DT+timedelta(seconds=n+len(prefix)+j))
            raw,args=make_answer(scope,ch,lesson);attempts[(r,s)]=(ch,raw,lesson);answers[s]=args
        ops[r]=[]
        for action,args in p.steps(c,r,answers):
            t=DT+timedelta(seconds=n);q=param(c,r,action,args,t,n+1)
            if action in ('open','close'):data=c.sessions[r]
            elif action in ('send','ack'):data=args['message_id']
            elif action=='put_memory':
                data={'key':args['key'],'version':args['version']}
                after['memories'].append({'agent_id':c.ring.member(r),**data,'ref':args['value']})
            else:data=[{**c.message(r),'acknowledged':False}]
            result=observed(c,r,q,data,t,1000+n);ops[r].append((q,result));after['receipts'].append(copy.deepcopy(result['receipt']));n+=1
        after['sessions'].append({'session_id':c.sessions[r],'agent_id':c.ring.member(r),'closed':True})
    for r in p.LEARNERS:
        after['messages'].append(c.message(r));after['acks'].append({'message_id':c.message_id(r),'recipient':c.ring.member(r)})
    return after,ops,attempts

class DeliveryContractTests(unittest.TestCase):
    def test_exact_one_lesson_scope_among_unresolved_refs(self):
        c=cycle();r='ciencias'
        a=c.ring.question(r)
        other={'message_id':a['message_id'],'sender':c.ring.member(r),'recipient':a['peer'],
               'reply_to':None,'payload':{'ref':a['value']},'acknowledged':True}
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
    def test_complete_synthetic_delta_and_adversarial_variants(self):
        c=cycle();before=baseline_fixture(c)
        fixture_pin=digest(sorted(before['receipts'],key=lambda r:r['receipt_id']))
        with patch.object(p,'BASE_RECEIPTS',fixture_pin):
            after,ops,attempts=cycle_fixture(c,before)
            summary=p.verify_delta(c,before,after,ops,attempts)
            self.assertEqual({k:summary[k] for k in p.DELTA},p.DELTA)
            self.assertEqual(summary['assessments'],18);self.assertFalse(summary['retention_proven'])
            for problem in ('old_replacement','missing_ack','duplicate_ack','readback_float','grade_object','wrong_answer','future_challenge','receipt_float','subject','request_digest','result_digest','request_param'):
                aa,oo,tt=copy.deepcopy(after),copy.deepcopy(ops),copy.deepcopy(attempts)
                if problem=='old_replacement':aa['receipts'][0]['fixture']=False
                elif problem=='missing_ack':aa['acks'].pop()
                elif problem=='duplicate_ack':aa['acks'][-1]=copy.deepcopy(aa['acks'][0])
                elif problem=='readback_float':aa['receipts'][162]['generation']=2.0
                elif problem=='grade_object':tt[('general','practice')]=({'bogus':True},)
                elif problem=='wrong_answer':
                    ch,raw,lesson=tt[('general','practice')];tt[('general','practice')]=(ch,b'{}',lesson)
                elif problem=='future_challenge':
                    ch,raw,lesson=tt[('general','practice')];tt[('general','practice')]=(c.challenge('general','practice',DT+timedelta(hours=1)),raw,lesson)
                else:
                    q,result=oo['micelio'][0];rr=result['receipt']
                    if problem=='receipt_float':rr['generation']=2.0
                    elif problem=='subject':rr['subject']='wrong'
                    elif problem=='request_digest':rr['request_sha256']='a'*64
                    elif problem=='result_digest':rr['result_sha256']='a'*64
                    elif problem=='request_param':q['request_sha256']='a'*64
                    aa['receipts'][162]=copy.deepcopy(rr)
                with self.subTest(problem=problem),self.assertRaises((ValueError,PermissionError,TypeError,KeyError)):
                    p.verify_delta(c,before,aa,oo,tt)
    def test_expected_op_counts_and_messages(self):
        c=cycle();counts=[]
        for r in ROLES:
            ans={s:{'key':'k'+str(i),'value':'sha256:'+'0'*64,'version':1} for i,s in enumerate(p.STAGES)}
            counts.append(len(p.steps(c,r,ans)))
        self.assertEqual(sum(counts),69);self.assertEqual(len({c.message_id(r) for r in p.LEARNERS}),8)
        with self.assertRaises(PermissionError):c.message_id('micelio')
