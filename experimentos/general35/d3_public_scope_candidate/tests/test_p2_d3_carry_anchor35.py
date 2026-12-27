"""Pure bounded tests, no native Windows, PG, or D2 replay."""
import copy,unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
from core import p2_d3_carry_anchor35 as a
from core.ring9_runtime import digest,ROLES
from core.p2_coordinator35 import stable_snapshot
from core import p2_journal35 as j

class AnchorTests(unittest.TestCase):
    def setUp(self):
        # Synthetic rows only. Fixture pins are calculated in this test,
        # never substitute these for externally fixed production pins.
        self.before={'seal':'a'*64,'old_receipt_count':77,'old_receipt_digest':a.OLD_RECEIPT_PIN,
                     **{k:[] for k in a.COUNTS}}
        self.current={**self.before,**{k:[{'value':i} for i in range(n)] for k,n in a.COUNTS.items()}}
        self.current['sessions']=[{'closed':True,'session_id':str(i)} for i in range(45)]
        self.current['receipts']=[{'receipt_id':str(i)} for i in range(267)]
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(a,'CURRENT_PIN',digest(stable_snapshot(self.current))))
        self.stack.enter_context(patch.object(a,'CURRENT_RECEIPTS',digest(sorted(self.current['receipts'],key=lambda q:q['receipt_id']))))
    def test_snapshot_exact_and_order_stable(self):
        rev={**self.current,**{k:list(reversed(self.current[k])) for k in a.COUNTS}}
        self.assertEqual(a.snapshot_pin(rev),stable_snapshot(self.current))
    def test_snapshot_changed_row_closed_old_or_duplicate_refused(self):
        cases=[]
        for key in ('sessions','receipts','messages','acks','memories'):
            v=copy.deepcopy(self.current);v[key].pop();cases.append(v)
        for key,value in (('seal','b'*64),('old_receipt_count',78),('old_receipt_digest','c'*64)):
            v=copy.deepcopy(self.current);v[key]=value;cases.append(v)
        v=copy.deepcopy(self.current);v['sessions'][0]['closed']=False;cases.append(v)
        v=copy.deepcopy(self.current);v['receipts'][0]=v['receipts'][1];cases.append(v)
        v=copy.deepcopy(self.current);v['memories'][0]={'value':900};cases.append(v)
        for v in cases:
            with self.assertRaises(PermissionError):a.snapshot_pin(v)
    def test_completed_readback_exact_anchors_and_no_mock_authorization(self):
        rows=[({'i':i},{'receipt':{'receipt_id':str(i)}}) for i in range(36)]
        origin=SimpleNamespace(file_digest=a.rec.D2_FILE,identity_digest=a.rec.D2_ID,
                d2_audit=(None,None,None,None,None,[rows[0],(rows[1][0],None)]))
        cycle=SimpleNamespace(prior=SimpleNamespace(baseline=self.before))
        opaque={r:frozenset() for r in ROLES};opaque[ROLES[0]]=frozenset(('x','y'));opaque[ROLES[1]]=frozenset(('z','w'))
        pin=digest(sorted([rows[n][1]['receipt'] for n in (0,1)],key=lambda q:q['receipt_id']))
        found={'receipt_set_digest':'e'*64,'status':'P2_D2_CARRY_COMPOSITE_MATCH','carried_receipts':2,
               'newly_executed_receipts':34,'global_homologation':False,'plugins_proven':False}
        plan={'fixture':True};identity=('synthetic','identity')
        admission={'status':'D2_PENDING_READ_EXACT_MATCH','original_chain':a.rec.D2_CHAIN,'file_sha256':a.rec.D2_FILE,
                   'file_identity_sha256':a.rec.D2_ID,'pending_receipt_set_sha256':pin,'recovery_authorized':False}
        witness={'domain':a.carry.DOMAIN,'admission':admission,'opaque':{r:sorted(v) for r,v in opaque.items()},
                 'carried':[[j.sha(j.pack(rows[n][0])),j.sha(j.pack(rows[n][1]))] for n in (0,1)]}
        manifest={'plan':plan,'before':self.before,'identity':identity,'carry':witness}
        data=[manifest,None,'COMPLETE',a.D2_CHAIN,{n:None for n in range(9)},rows,False,j.pack(found)]
        with patch.object(a,'D2_RECEIPTS',found['receipt_set_digest']),patch.object(a,'D2_CARRIED',pin), \
             patch.object(a.d,'plan',return_value=plan), patch.object(a.carry,'verify_final',return_value=found) as full:
            self.assertEqual(a.verify_completed(data,cycle,origin,self.before,self.current,opaque,identity),found)
            full.assert_called_once()
            for index,value in ((2,'ACTIVE'),(3,'f'*64),(5,rows[:-1]),(6,True),(7,b'{}')):
                bad=copy.deepcopy(data);bad[index]=value
                with self.assertRaises(PermissionError):a.verify_completed(bad,cycle,origin,self.before,self.current,opaque,identity)
            for key,value in (('original_chain','0'*64),('pending_receipt_set_sha256','0'*64),('recovery_authorized',True)):
                bad=copy.deepcopy(data);bad[0]['carry']['admission'][key]=value
                with self.assertRaises(PermissionError):a.verify_completed(bad,cycle,origin,self.before,self.current,opaque,identity)
    def test_non_native_no_read_or_lease(self):
        with patch.object(a.sys,'platform','linux'),patch.object(a.host,'_lease_guard') as guard:
            with self.assertRaisesRegex(PermissionError,'D3_CARRY_ANCHOR_STOP_READ_ONLY'):
                with a.completed_scope(None,None,lease=None):self.fail('not native')
            guard.assert_not_called()
    def test_receipt_guard_denial_and_flags(self):
        anchor=a.ReadonlyAnchor(None,lambda:True,lambda:True,'a'*64,'b'*64)
        proof=anchor.receipt()
        self.assertTrue(proof['carry_anchor_is_prospective'])
        self.assertFalse(proof['dispatch_authorized']);self.assertFalse(proof['native_owner_approval_proven'])
        self.assertEqual(proof['writes'],0);self.assertEqual(proof['provider_calls'],0)
        with self.assertRaises(PermissionError):
            a.ReadonlyAnchor(None,lambda:True,lambda:False,'a'*64,'b'*64).receipt()
    def test_receipt_invalid_hash_never_emitted(self):
        for file,ident in (('fixture-not-a-hash','b'*64),('a'*64,'fixture-not-an-id'),(1,'b'*64),('A'*64,'b'*64),('a'*64,None)):
            with self.assertRaises(PermissionError):
                a.ReadonlyAnchor(None,lambda:True,lambda:True,file,ident).receipt()
        self.assertFalse(a.ReadonlyAnchor(None,lambda:True,lambda:True,'a'*64,'b'*64).receipt()['protected_host_attestation_proven'])
if __name__=='__main__':unittest.main()
