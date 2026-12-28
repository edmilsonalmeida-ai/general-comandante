"""Pure pin/structural/latch fixtures only; no native or PG I/O."""
import copy,threading,unittest
from unittest.mock import patch
from core import d3_file_anchor35 as f,p2_d3_carry_anchor35 as a,p2_journal35 as j
from core.ring9_runtime import digest

class FileOnlyTests(unittest.TestCase):
    def test_exact_prospective_pins(self):
        row=a.ReadonlyAnchor(None,lambda:True,lambda:True,f.CARRY_FILE,f.CARRY_ID).receipt()
        self.assertTrue(f.check_preflight(row))
        for k,v in [('prospective_carry_file_sha256','c'*64),('prospective_carry_identity_sha256','c'*64),
                    ('source_d2_run',0),('historical',78),('receipts',268),('sessions',46),
                    ('snapshot_sha256','c'*64),('d2_chain_sha256','c'*64),('d2_receipt_set_sha256','c'*64),
                    ('dispatch_authorized',True),('native_actor_sessions_proven',True),
                    ('native_owner_approval_proven',True),('writes',False),('paid_usd',1),('global_homologation',True)]:
            with self.assertRaises(PermissionError):f.check_preflight(dict(row,**{k:v}))
    def test_complete_carry_structural_pins_and_original_match(self):
        rows=[({'ordinal':n},{'receipt':{'receipt_id':str(n)}}) for n in range(36)]
        full=digest(sorted([r['receipt'] for _,r in rows],key=lambda q:q['receipt_id']))
        pair=digest(sorted([rows[n][1]['receipt'] for n in (0,1)],key=lambda q:q['receipt_id']))
        identity=('synthetic','identity');plan={'test':'fixture'};before={'only':'fixture'}
        original=({'plan':plan,'before':before},None,'ACTIVE',None,{},[rows[0],(rows[1][0],None)],True,None)
        admission={'original_chain':f.rec.D2_CHAIN,'file_sha256':f.rec.D2_FILE,
                   'file_identity_sha256':f.rec.D2_ID,'pending_receipt_set_sha256':pair,'recovery_authorized':False}
        witness={'admission':admission,'carried':[[j.sha(j.pack(rows[n][0])),j.sha(j.pack(rows[n][1]))] for n in (0,1)]}
        manifest={'plan':plan,'before':before,'identity':identity,'carry':witness}
        summary={'receipt_set_digest':full,'status':'P2_D2_CARRY_COMPOSITE_MATCH',
                 'carried_receipts':2,'newly_executed_receipts':34,'plugins_proven':False,'global_homologation':False}
        data=[manifest,None,'COMPLETE',a.D2_CHAIN,{i:None for i in range(9)},rows,False,j.pack(summary)]
        with patch.object(a,'D2_RECEIPTS',full),patch.object(a,'D2_CARRIED',pair):
            self.assertTrue(f.check_carry(data,identity,original))
            for idx,value in [(2,'ACTIVE'),(3,'a'*64),(4,{}),(5,rows[:-1]),(6,True)]:
                other=copy.deepcopy(data);other[idx]=value
                with self.assertRaises(PermissionError):f.check_carry(other,identity,original)
            with self.assertRaises(PermissionError):f.check_carry(data,('changed',),original)
            other=copy.deepcopy(data);other[5][0][1]['receipt']['receipt_id']='wrong'
            with self.assertRaises(PermissionError):f.check_carry(other,identity,original)
    def test_latch_never_retries_after_loss(self):
        states=iter((True,False,True));verify,close=f._latch(lambda:next(states))
        self.assertTrue(verify())
        with self.assertRaises(PermissionError):verify()
        with self.assertRaises(PermissionError):verify()
        self.assertTrue(next(states)) # Third check was never reached.
    def test_concurrent_late_true_cannot_escape_failed_latch(self):
        entered=threading.Event();release=threading.Event();out={}
        def check():
            if threading.current_thread().name=='slow-positive':
                entered.set()
                if not release.wait(5):raise AssertionError('test timeout')
                return True
            return False
        verify,close=f._latch(check)
        def call():
            try:out[threading.current_thread().name]=verify()
            except PermissionError:out[threading.current_thread().name]=False
        slow=threading.Thread(target=call,name='slow-positive')
        fail=threading.Thread(target=call,name='fast-failure')
        slow.start()
        try:
            self.assertTrue(entered.wait(5));fail.start();fail.join(5)
            self.assertFalse(fail.is_alive());self.assertIs(out.get('fast-failure'),False)
        finally:release.set();slow.join(5)
        self.assertFalse(slow.is_alive());self.assertIs(out.get('slow-positive'),False)
        with self.assertRaises(PermissionError):verify()
    def test_close_invalidates_in_flight_positive(self):
        entered=threading.Event();release=threading.Event();out=[]
        def check():
            entered.set()
            if not release.wait(5):raise AssertionError('test timeout')
            return True
        verify,close=f._latch(check)
        def run():
            try:out.append(verify())
            except PermissionError:out.append(False)
        t=threading.Thread(target=run);t.start()
        try:
            self.assertTrue(entered.wait(5));close()
        finally:release.set();t.join(5)
        self.assertFalse(t.is_alive());self.assertEqual(out,[False])
    def test_latch_exit_and_interrupt(self):
        verify,close=f._latch(lambda:True);close()
        with self.assertRaises(PermissionError):verify()
        verify,close=f._latch(lambda:(_ for _ in ()).throw(KeyboardInterrupt()))
        with self.assertRaises(KeyboardInterrupt):verify()
        with self.assertRaises(PermissionError):verify()
    def test_non_native_refuses_before_lease(self):
        with patch.object(f.sys,'platform','linux'),patch.object(f.host,'_lease_guard') as guard:
            with self.assertRaisesRegex(PermissionError,'D3_FILE_ANCHOR_STOP_RECONCILE_READ_ONLY'):
                with f.file_only_after_preflight(None,None,lease=None):self.fail('unexpected')
            guard.assert_not_called()
if __name__=='__main__':unittest.main()
