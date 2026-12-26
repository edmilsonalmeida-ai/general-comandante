"""Capture adapter tests: ephemeral Ed25519 actors; fake transport, no real DB."""
import unittest,json
from hashlib import sha256
from uuid import uuid4
from core.p2_capture35 import capture_once
from core.colony_postgres_broker import Broker,sign,SETUP,DISPATCH,canonical
from test_ring9_runtime import RingTests,FixtureConnection

class CaptureTests(unittest.TestCase):
    def setUp(self):
        f=RingTests(); f.setUp(); self.f=f
        self.role='general';self.sid=str(uuid4());self.events=[];self.mode=None
        def conn():
            self.events.append('connect')
            owner=self
            class Traced(FixtureConnection):
                def execute(self,sql,p=None):
                    owner.events.append(sql)
                    return super().execute(sql,p)
                def fetchone(self):
                    owner.events.append('fetch')
                    row=super().fetchone()
                    raw=json.dumps(json.loads(row[0]['result_text']),indent=3,ensure_ascii=False)
                    row[0]['result_text']=raw
                    row[0]['receipt']['result_sha256']=sha256(raw.encode()).hexdigest()
                    if owner.mode=='tamper':row[0]['receipt']['result_sha256']='0'*64
                    return row
                def commit(self):
                    owner.events.append('commit')
                    if owner.mode=='commit':raise RuntimeError('fixture uncertainty')
                def rollback(self):owner.events.append('rollback')
                def close(self):
                    owner.events.append('close')
                    if owner.mode=='close':raise RuntimeError('fixture close loss')
                def __exit__(self,*args):
                    # A misbehaving test cursor may suppress failures; adapter must not.
                    return True
            return Traced(f.db)
        self.broker=Broker(conn,f.broker.auth,f.broker.registry,f.broker.bindings)
    def request(self,op='open',args=None):
        return sign(self.f.keys[self.role],self.broker.seal,self.f.actors[self.role],self.sid,op,args or {})
    def test_exact_raw_text_and_no_change_to_ordinary_api(self):
        capture_once(self.broker,self.request(),lambda p:True)
        logging=self.events[:]
        self.assertEqual(logging,['connect',*SETUP,DISPATCH,'fetch','commit','close'])
        result=capture_once(self.broker,self.request('read_messages'),lambda p:True)
        self.assertEqual(result['result']['data'],[])
        self.assertEqual(result['result']['result_text'],'[]')
        result=capture_once(self.broker,self.request('put_memory',{'key':'k','version':1,'value':'sha256:'+'a'*64}),lambda p:True)
        raw=result['result']['result_text']
        self.assertIn('\n',raw);self.assertNotEqual(raw,canonical(result['result']['data']).decode())
        self.assertEqual(sha256(raw.encode()).hexdigest(),result['result']['receipt']['result_sha256'])
        ordinary=self.broker.execute(self.request('close'));self.assertEqual(set(ordinary),{'data','receipt'})
    def test_denial_or_invalid_sig_before_connection(self):
        with self.assertRaises(PermissionError):capture_once(self.broker,self.request(),lambda p:1)
        req=self.request();req['signature']='0'*128
        with self.assertRaises(PermissionError):capture_once(self.broker,req,lambda p:True)
        self.assertEqual(self.events,[])
    def test_admission_copy_cannot_mutate_verified_frame(self):
        req=self.request()
        def mutate(p):
            p['args']['arbitrary']='forbidden';p['action']='close'
            return True
        out=capture_once(self.broker,req,mutate)
        self.assertEqual(out['parameter']['action'],'open')
        self.assertEqual(out['parameter']['args'],{})
    def test_bad_raw_rollback_and_never_commit(self):
        self.mode='tamper'
        with self.assertRaises(PermissionError):capture_once(self.broker,self.request(),lambda p:True)
        self.assertEqual(self.events.count('fetch'),1);self.assertNotIn('commit',self.events)
        self.assertIn('rollback',self.events);self.assertIn('close',self.events)
    def test_commit_and_close_uncertainty_never_return(self):
        for mode in ('commit','close'):
            with self.subTest(mode=mode):
                self.setUp();self.mode=mode
                with self.assertRaises(PermissionError):capture_once(self.broker,self.request(),lambda p:True)
                self.assertEqual(self.events.count('commit'),1)
                self.assertEqual(self.events.count(DISPATCH),1)
                self.assertEqual(self.events.count('close'),1)
                if mode=='commit':self.assertIn('rollback',self.events)
