"""Coordinator protocol tests with ephemeral signers and in-memory transport."""
import unittest
from uuid import uuid4
from unittest.mock import patch
from core import p2_delivery35 as p,p2_channel_actor35 as actor
from core.p2_coordinator35 import _run
from core.ring9_runtime import ROLES,digest
import test_ring9_runtime as previous
from test_p2_delivery35 import baseline_fixture
from fixtures.p2_coordinator35_fixture import FixtureJournal,channels

class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.f=previous.RingTests();self.f.setUp();f=self.f
        cycle=p.Cycle(f.ring,'b'*32,{r:str(uuid4()) for r in ROLES})
        old=baseline_fixture(cycle);db=f.db
        for s in old['sessions']:db.sessions[s['session_id']]=(s['agent_id'],s['closed'])
        db.receipts=list(old['receipts'])
        db.messages={r['message_id']:r for r in old['messages']}
        db.acks={r['message_id'] for r in old['acks']}
        db.memory={(r['agent_id'],r['key'],r['version']):r['ref'] for r in old['memories']}
        self.before=f.readback()
        self.pin=digest(sorted(self.before['receipts'],key=lambda r:r['receipt_id']))
        self.cycle=cycle;self.journal=FixtureJournal(cycle,self.before)
    def execute(self,alter=None,lock=lambda:None,readback=None):
        f=self.f
        with patch.object(p,'BASE_RECEIPTS',self.pin),patch.object(actor,'BASE_RECEIPTS',self.pin),patch.object(p,'OLD_RECEIPT_PIN',self.before['old_receipt_digest']):
            return _run(self.cycle,f.broker,channels(self.cycle,f.keys,alter),self.journal,readback or f.readback,lock)
    def test_complete(self):
        r=self.execute()
        self.assertEqual({k:r[k] for k in p.DELTA},p.DELTA)
        self.assertEqual(self.journal.calls,69);self.assertEqual(len(self.f.db.receipts),231)
        self.assertEqual(len(self.journal.issued),18);self.assertTrue(self.journal.finished)
        self.assertEqual(len(self.journal.deliveries),16)
        self.assertFalse(r['semantic_learning_proven']);self.assertFalse(r['plugins_proven'])
        with self.assertRaises(PermissionError):self.execute()
        self.assertEqual(self.journal.calls,69)
    def test_bad_signature_pre_effect(self):
        def alter(role,v):
            if 'request' in v:v['request']['signature']='0'*128
            return v
        with self.assertRaises(PermissionError):self.execute(alter)
        self.assertEqual(self.journal.calls,0);self.assertEqual(len(self.f.db.receipts),162)
    def test_valid_signature_wrong_op_pre_effect(self):
        from core.colony_postgres_broker import sign
        def alter(role,v):
            if 'request' in v:v['request']=sign(self.f.keys[role],self.f.ring.seal,self.f.actors[role],self.cycle.sessions[role],'read_messages',{})
            return v
        with self.assertRaises(PermissionError):self.execute(alter)
        self.assertEqual(self.journal.calls,0)
    def test_answer_raw_tamper_no_answer_effect(self):
        def alter(role,v):
            if 'answer_hex' in v:v['answer_hex']='7b7d'
            return v
        with self.assertRaises(PermissionError):self.execute(alter)
        self.assertEqual(self.journal.calls,10)
        self.assertFalse(self.journal.finished)
    def test_denied_origin_stops(self):
        self.journal.authorize_origin=lambda:False
        with self.assertRaises(PermissionError):self.execute()
        self.assertEqual(self.journal.calls,1)
    def test_denied_delivery_stops(self):
        self.journal.authorize_content=lambda scope:False
        with self.assertRaises(PermissionError):self.execute()
        self.assertEqual(self.journal.calls,15)
    def test_lock_loss_pre_effect(self):
        def lock():raise PermissionError
        with self.assertRaises(PermissionError):self.execute(lock=lock)
        self.assertEqual(self.journal.calls,0)
    def test_baseline_drift_pre_effect(self):
        def bad():
            snap=self.f.readback();snap['receipts'].pop();return snap
        with self.assertRaises(PermissionError):self.execute(readback=bad)
        self.assertEqual(self.journal.calls,0)
    def test_arbitrary_packet_refused(self):
        def alter(role,v):
            if 'request' in v:v['operation']='other'
            return v
        with self.assertRaises(PermissionError):self.execute(alter)
        self.assertEqual(self.journal.calls,0)
    def test_captured_parameter_drift_stops_after_effect(self):
        original=self.journal.perform
        def bad(*args,**kwargs):
            out=original(*args,**kwargs);out['parameter']=dict(out['parameter'],session=str(uuid4()));return out
        self.journal.perform=bad
        with self.assertRaises(PermissionError):self.execute()
        self.assertEqual(self.journal.calls,1);self.assertFalse(self.journal.finished)
    def test_challenge_drift_no_answer_effect(self):
        original=self.journal.issue
        def bad(role,stage):
            ch=original(role,stage);return dict(ch,nonce='a'*32)
        self.journal.issue=bad
        with self.assertRaises(PermissionError):self.execute()
        self.assertEqual(self.journal.calls,10)
    def test_lease_loss_after_effect_no_retry(self):
        def lock():
            if self.journal.calls:raise PermissionError('fixture lease lost')
        with self.assertRaises(PermissionError):self.execute(lock=lock)
        self.assertEqual(self.journal.calls,1);self.assertEqual(len(self.f.db.receipts),163)
    def test_after_readback_drift_no_finish(self):
        calls=0
        def bad():
            nonlocal calls
            calls+=1;snap=self.f.readback()
            if calls==2:snap['receipts'].pop()
            return snap
        with self.assertRaises(PermissionError):self.execute(readback=bad)
        self.assertEqual(self.journal.calls,69);self.assertFalse(self.journal.finished)

if __name__=='__main__':unittest.main()
