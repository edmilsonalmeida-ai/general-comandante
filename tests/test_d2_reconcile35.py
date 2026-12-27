import copy,unittest,hashlib
from unittest.mock import patch
from core import p2_retention_reconcile35 as x,p2_retention35 as r,p2_delivery35 as p
from test_p2_delivery35 import param,observed
from core.ring9_runtime import digest
from core import p2_journal35 as j
class TestLegacy(unittest.TestCase):
    def setUp(self):
        self.key='p2.lesson.'+'a'*64
        self.target=[self.key,1,{'ref':p.LESSON_REF}]
        self.legacy=[['legacy.a',1,{'ref':'old-opaque-A'}],['legacy.b',1,{'ref':'sha256:historic-placeholder'}]]
        self.pins=frozenset(x.legacy_pin(v) for v in self.legacy)
        self.rows=[self.target,*self.legacy,*[['other-'+str(n),1,{'ref':'sha256:'+'b'*64}] for n in range(7)]]
    def test_ten_row_result(self):
        self.assertEqual(x.validate_rows(self.rows,self.key,p.LESSON_REF,self.pins),2)
    def test_exact_target_and_legacy(self):
        for rows,pins in [(self.rows[1:],self.pins),(self.rows+[self.target],self.pins),
                          ([self.target[0:1]+[2,self.target[2]],*self.rows[1:]],self.pins),
                          ([self.target[:2]+[{'ref':'sha256:'+'c'*64}],*self.rows[1:]],self.pins),
                          (self.rows,frozenset()),(self.rows+[["extra",1,{'ref':'unknown'}]],self.pins),
                          (self.rows[:-1]+[['unsafe',1,{'ref':'secret with spaces'}]],self.pins),
                          (self.rows,[*self.pins])]:
            with self.subTest(n=len(rows)):
                with self.assertRaises(PermissionError):x.validate_rows(rows,self.key,p.LESSON_REF,pins)

class TestReconcile(unittest.TestCase):
    def setUp(self):
        import test_d2_retention35
        setup=test_d2_retention35.Tests()
        setup.setUp();self.addCleanup(setup.doCleanups)
        self.c=setup.c2;self.now=setup.now
        self.before=copy.deepcopy(self.c.prior.baseline)
        self.after=copy.deepcopy(self.before)
        role='general';sid=self.c.sessions[role];actor=self.c.ring.member(role)
        self.q0=param(self.c,role,'open',{},self.now,10001)
        self.q1=param(self.c,role,'read_memory',{},self.now,10002)
        self.open_result=observed(self.c,role,self.q0,sid,self.now,50001)
        target=[self.c.prior.cycle.memory()['key'],1,{'ref':p.LESSON_REF}]
        legacy=[['prior.opaque',1,{'ref':'opaque-old'}],['prior.other',1,{'ref':'opaque-second'}]]
        self.pins=frozenset(x.legacy_pin(row) for row in legacy)
        self.read_result=observed(self.c,role,self.q1,[target,*legacy],self.now,50002)
        self.identity=[['fixture-id'],['fixture-parent']]
        self.id_digest=hashlib.sha256(j.pack(self.identity)).hexdigest()
        self.file_digest='1'*64;self.chain='2'*64
        self.claims=[({'ordinal':n,'role':role,'parameter':q,'challenge':None,'answer':None,'source':None},result)
                     for n,q,result in ((0,self.q0,self.open_result),(1,self.q1,None))]
        self.orig=({'plan':x.d.plan(self.c),'before':self.before,'identity':self.identity},'unused','ACTIVE',self.chain,{},self.claims,True,None)
        self.after['sessions'].append({'session_id':sid,'agent_id':actor,'closed':False})
        self.after['receipts'] += [self.open_result['receipt'],self.read_result['receipt']]
        for k,v in [('D2_ID',self.id_digest),('D2_FILE',self.file_digest),('D2_CHAIN',self.chain)]:
            pp=patch.object(x,k,v);pp.start();self.addCleanup(pp.stop)
    def check(self,**kw):
        kwargs=dict(cycle=self.c,original=self.orig,identity_digest=self.id_digest,file_digest=self.file_digest,
                    pg_after=self.after,pg_read=self.read_result,pg_nonce=self.q1['nonce'],opaque_allowlist=self.pins)
        kwargs.update(kw)
        return x.reconcile(**kwargs)
    def test_exact_two_carry_no_replay(self):
        out=self.check()
        self.assertEqual((out['matched_committed_receipts'],out['remaining_effects'],out['writes'],out['opaque_legacy_unresolved']),(2,34,0,2))
        self.assertFalse(out['recovery_authorized'])
    def test_wrong_hash_nonce_or_snapshot_deny(self):
        for kwargs in ({'identity_digest':'0'*64},{'file_digest':'0'*64},{'pg_nonce':'0'*32},{'opaque_allowlist':frozenset()}):
            with self.subTest(k=list(kwargs)):
                with self.assertRaises(PermissionError):self.check(**kwargs)
        rogue=copy.deepcopy(self.read_result);rogue['result_text']='[]'
        with self.assertRaises(PermissionError):self.check(pg_read=rogue)
        bad=copy.deepcopy(self.after);bad['sessions'][-1]['closed']=True
        with self.assertRaises(PermissionError):self.check(pg_after=bad)
        bad=copy.deepcopy(self.after);bad['receipts'].pop()
        with self.assertRaises(PermissionError):self.check(pg_after=bad)
        bad=copy.deepcopy(self.after);bad['memories'].pop()
        with self.assertRaises(PermissionError):self.check(pg_after=bad)
    def test_altered_journal_rejected(self):
        for index,value in ((2,'STOP'),(3,'9'*64),(4,{2:{}}),(6,False)):
            orig=list(self.orig);orig[index]=value
            with self.subTest(index=index):
                with self.assertRaises(PermissionError):self.check(original=tuple(orig))

    def test_truncated_prior_rejected_even_if_manifest_and_pg_agree(self):
        from dataclasses import replace
        b=copy.deepcopy(self.before);removed=b['receipts'].pop()
        newprior=replace(self.c.prior,baseline_raw=j.pack(b))
        altered=r.Retention(newprior,self.c.nonce,dict(self.c.sessions))
        orig=list(self.orig);orig[0]={**orig[0],'before':b,'plan':x.d.plan(altered)}
        bad=copy.deepcopy(self.after);bad['receipts'].remove(removed)
        with self.assertRaises(PermissionError):self.check(cycle=altered,original=tuple(orig),pg_after=bad)
        with self.assertRaises(PermissionError):self.check(opaque_allowlist=frozenset({next(iter(self.pins))}))
