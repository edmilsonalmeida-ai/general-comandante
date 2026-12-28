"""Offline synthetic adapter transaction tests: no NTFS or actual authority."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3,unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import d3_native_journal35 as n,d3_public_review_journal35 as j
from core import p2_d3_carry_anchor35 as a
import test_d3_public_scope35 as f

class NativeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.f=f.D3Review();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.events=[]
        self.store=object.__new__(n.FixtureStorage)
        # Deliberately isolated in-memory storage fixture; never actual NTFS.
        self.store.directory=Path('/unused-fixture')
        self.store.halted=False;self.store.allocate=lambda:self.allocate()
        self.store.connection=self.connection;self.store.prepare_write=self.prepare
        self.store.verify=self.verify;self.ident=('synthetic-id',('parent','leaf'))
        self.allocated=False
        patcher=patch.object(n,'_hosted_fixture',return_value=True);patcher.start();self.addCleanup(patcher.stop)
    def allocate(self):
        if self.allocated:raise PermissionError
        self.allocated=True;self.events.append('allocate');return self.ident
    @contextmanager
    def connection(self,ident,*,readonly):
        self.assertEqual(ident,self.ident);self.assertFalse(readonly);self.assertFalse(self.store.halted)
        self.events.append('connection');yield self.db
    def prepare(self,db,ident):
        self.assertTrue(db.in_transaction);self.assertEqual(ident,self.ident)
        self.events.append('pre-private-sidecar-check')
    def verify(self,ident,*,rollback=False):
        self.assertEqual(ident,self.ident);self.events.append('verify-rollback' if rollback else 'verify-clean')
        self.assertEqual(self.db.in_transaction,rollback);return ident
    def req(self,role):
        q=self.f.request(role);return q,self.f.readback(q,role)
    def test_exact_journal_create_claim_settle_and_complete(self):
        journal=n.NativeFixtureJournal.create(self.store,self.f.review)
        self.assertEqual(self.events,['allocate','connection','pre-private-sidecar-check','verify-rollback','verify-clean'])
        for role in n.scope.ASSIGNMENTS:
            q,proof=self.req(role);out=journal.claim(role,q,proof)
            self.assertFalse(out['dispatch_authorized'])
            self.assertEqual(j.audit(self.db,self.ident)[3][-1][1],'PENDING')
            journal.settle_review(role)
        rows=j.audit(self.db,self.ident)[3]
        self.assertEqual(len(rows),7);self.assertTrue(all(row[1]=='REVIEWED_NO_DISPATCH' for row in rows))
        self.assertEqual(len(set(row[0]['task_nonce'] for row in rows)),7)
        self.assertEqual(len(set(row[0]['request_nonce'] for row in rows)),7)
    def test_halt_after_uncertain_commit_no_retry(self):
        journal=n.NativeFixtureJournal.create(self.store,self.f.review)
        original=self.store.verify
        def fail_after(ident,*,rollback=False):
            if not rollback:raise PermissionError('test: post-commit readback lost')
            return original(ident,rollback=rollback)
        self.store.verify=fail_after
        q,proof=self.req('forrageiras')
        with self.assertRaises(PermissionError):journal.claim('forrageiras',q,proof)
        self.assertTrue(journal._halted and self.store.halted)
        self.assertEqual(j.audit(self.db,self.ident)[3][-1][1],'PENDING')
        with self.assertRaises(PermissionError):journal.claim('forrageiras',q,proof)
        with self.assertRaises(PermissionError):n.NativeFixtureJournal.create(self.store,self.f.review)
    def test_rollback_before_commit_halts(self):
        journal=n.NativeFixtureJournal.create(self.store,self.f.review)
        self.store.prepare_write=lambda *args:(_ for _ in ()).throw(KeyboardInterrupt())
        q,proof=self.req('forrageiras')
        with self.assertRaises(KeyboardInterrupt):journal.claim('forrageiras',q,proof)
        self.assertTrue(journal._halted and self.store.halted)
        self.assertEqual(j.audit(self.db,self.ident)[3],[]);self.assertFalse(self.db.in_transaction)
    def test_live_anchor_pinned_and_production_allocation_denied(self):
        proof=a.ReadonlyAnchor(None,lambda:True,lambda:True,n.CARRY_FILE_PIN,n.CARRY_ID_PIN)
        self.assertTrue(n.fixed_anchor(proof.receipt()))
        for key,val in [('prospective_carry_file_sha256','c'*64),('prospective_carry_identity_sha256','c'*64),
                        ('snapshot_sha256','c'*64),('dispatch_authorized',True),('receipts',268),('paid_usd',1),('global_homologation',True)]:
            changed=dict(proof.receipt(),**{key:val})
            with self.assertRaises(PermissionError):n.fixed_anchor(changed)
        @contextmanager
        def completed(*args,**kw):yield proof
        with patch.object(a,'completed_scope',side_effect=completed) as previous,patch.object(n,'FixtureStorage') as forbidden:
            with self.assertRaisesRegex(PermissionError,'D3_NATIVE_AUTHORITY_NOT_INSTALLED'):
                with n.native_storage(None,None,lease=None):self.fail('No native route')
            forbidden.assert_not_called();previous.assert_not_called()
    def test_non_hosted_fixture_refused_before_allocation(self):
        with patch.object(n,'_hosted_fixture',return_value=False):
            with self.assertRaises(PermissionError):n.NativeFixtureJournal.create(self.store,self.f.review)
        self.assertFalse(self.allocated)
if __name__=='__main__':unittest.main()
