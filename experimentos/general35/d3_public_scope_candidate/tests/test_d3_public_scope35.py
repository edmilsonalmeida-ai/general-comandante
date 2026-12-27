"""Offline fixture tests of prospective D3 review only; no network/DB/signing key files."""
import copy,time,unittest
from dataclasses import replace
from uuid import uuid4
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core.colony_postgres_broker import Broker,Authenticator,Binding,sign,canonical
from core.colony_registry import ColonyRegistry
from core.ring9_runtime import Ring
from core import d3_public_scope35 as d
import test_ring9_runtime as fixtures

def proof(key,body):return {'body':body,'signature':key.sign(canonical(body)).hex()}

class D3Review(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.RingTests();fixture.setUp();self.f=fixture
        self.calls=0
        def forbidden():
            self.calls+=1;raise AssertionError('DB forbidden')
        self.broker=Broker(forbidden,fixture.broker.auth,fixture.broker.registry,fixture.broker.bindings)
        self.ring=fixture.ring;self.now=int(time.time())
        self.owner=Ed25519PrivateKey.generate();self.reader=Ed25519PrivateKey.generate()
        self.anchor=d.FixtureAnchor(self.owner.public_key().public_bytes_raw(),
                    self.reader.public_key().public_bytes_raw(),'a'*64,'b'*64)
        self.plan=d.build_plan(self.broker,self.ring,{r:str(uuid4()) for r in d.ASSIGNMENTS},
             {r:format(i+1,'032x') for i,r in enumerate(d.ASSIGNMENTS)},issued=self.now-1,
             expires=self.now+120,code_pin=self.anchor.code_pin)
        self.approval=proof(self.owner,d.approval_body(self.plan,self.anchor.evidence_sha))
        self.review=d.Review(self.broker,self.ring,self.plan,self.anchor,self.approval)
    def tearDown(self):self.assertEqual(self.calls,0)
    def request(self,role='forrageiras',*,session=None,args=None,key=None,ttl=30):
        t=self.plan.task(role)
        return sign(key or self.f.keys[role],self.plan.seal,t.actor,session or t.session,
                    'put_memory',args or d.reservation(self.plan,role),ttl=ttl)
    def readback(self,request,role='forrageiras',*,alter=None,key=None,stamp=None):
        q=self.broker.prepare(request)
        body=d.session_body(self.plan,role,q['request_sha256'],int(time.time()) if stamp is None else stamp)
        if alter:body.update(alter)
        return proof(key or self.reader,body)
    def test_seven_exact_roles_no_legacy_grant_or_live_dispatch(self):
        for role,assignment in d.ASSIGNMENTS.items():
            request=self.request(role);r=self.review.review_once(role,request,self.readback(request,role))
            self.assertEqual((r['operation'],r['operands']['municipality']),assignment)
            self.assertFalse(r['dispatch_authorized']);self.assertFalse(r['native_owner_approval_proven'])
            self.assertFalse(r['native_readback_proven']);self.assertFalse(r['durable_fence_proven'])
            self.assertFalse(r['legacy_capability_granted']);self.assertEqual(r['actual_get_calls'],0)
            with self.assertRaises(PermissionError):
                self.broker.registry.context('read',self.ring.member(role),plugin='fontes44.'+assignment[0])
        self.assertFalse(hasattr(self.review,'dispatch'));self.assertFalse(hasattr(self.review,'run'))
    def test_second_attempt_and_unknown_terminal_even_new_nonce(self):
        r=self.request();self.review.review_once('forrageiras',r,self.readback(r))
        self.review.mark_unknown('forrageiras')
        self.assertEqual(self.review.state('forrageiras'),'UNKNOWN_RECONCILE_ONLY')
        second=self.request()
        with self.assertRaises(PermissionError):self.review.review_once('forrageiras',second,self.readback(second))
        with self.assertRaises(PermissionError):self.review.mark_unknown('forrageiras')
    def test_owner_signature_required_and_bound_to_evidence(self):
        for wrong in [proof(self.f.keys['forrageiras'],self.approval['body']),
                      proof(self.owner,dict(self.approval['body'],evidence_sha256='c'*64)),
                      proof(self.owner,dict(self.approval['body'],plan_id='c'*64))]:
            with self.assertRaises(PermissionError):d.Review(self.broker,self.ring,self.plan,self.anchor,wrong)
        wrong=replace(self.anchor,evidence_sha='c'*64)
        with self.assertRaises(PermissionError):d.Review(self.broker,self.ring,self.plan,wrong,self.approval)
    def test_no_agent_key_as_owner_or_readback_anchor(self):
        key=self.f.keys['forrageiras'];pub=key.public_key().public_bytes_raw()
        for anchor in (replace(self.anchor,owner_public=pub),replace(self.anchor,readback_public=pub),
                       replace(self.anchor,owner_public=self.anchor.readback_public)):
            with self.assertRaises(PermissionError):d.Review(self.broker,self.ring,self.plan,anchor,proof(key,self.approval['body']))
    def test_bad_signature_wrong_session_scope_and_pair(self):
        valid=self.request();host=self.readback(valid)
        invalid=copy.deepcopy(valid);invalid['signature']='0'*128
        for request in (invalid,self.request(session=str(uuid4())),
                        self.request(args={'key':'other','version':1,'value':'sha256:'+'0'*64}),
                        self.request(key=self.f.keys['engenharia'])):
            with self.assertRaises(PermissionError):self.review.review_once('forrageiras',request,host)
        for role in ('general','micelio','unknown'):
            with self.assertRaises(PermissionError):self.review.review_once(role,valid,host)
    def test_readback_exact_scope_time_and_independent_key(self):
        req=self.request()
        for changes in ({'open':False},{'role':'vigia'},{'session':str(uuid4())},{'generation':1},
                        {'manifest':'c'*64},{'seal':'c'*64},{'request_sha256':'c'*64},
                        {'runtime':'different'},{'observed':self.now-60}):
            with self.assertRaises(PermissionError):
                self.review.review_once('forrageiras',req,self.readback(req,alter=changes))
        with self.assertRaises(PermissionError):
            self.review.review_once('forrageiras',req,self.readback(req,key=self.owner))
        self.assertEqual(self.review.state('forrageiras'),'UNREVIEWED')
    def test_plan_tampering_denied_even_synthetic_owner_signs(self):
        tasks=list(self.plan.tasks);tasks[0]=replace(tasks[0],municipality=5107040)
        for changed in (replace(self.plan,tasks=tuple(tasks)),replace(self.plan,manifest='c'*64),
                        replace(self.plan,seal='c'*64),replace(self.plan,epoch='other'),
                        replace(self.plan,tasks=tuple(reversed(self.plan.tasks)))):
            owner=proof(self.owner,d.approval_body(changed,self.anchor.evidence_sha))
            with self.assertRaises(PermissionError):d.Review(self.broker,self.ring,changed,self.anchor,owner)
    def test_expiry_and_plan_window(self):
        req=self.request();rb=self.readback(req)
        with patch.object(d.time,'time',return_value=self.plan.expires):
            with self.assertRaises(PermissionError):self.review.review_once('forrageiras',req,rb)
        sessions={t.role:t.session for t in self.plan.tasks}
        nonces={t.role:t.nonce for t in self.plan.tasks}
        with self.assertRaises(PermissionError):
            d.build_plan(self.broker,self.ring,sessions,nonces,issued=self.now,expires=self.now+901,code_pin='a'*64)
        sessions['vigia']=sessions['conselho']
        with self.assertRaises(PermissionError):
            d.build_plan(self.broker,self.ring,sessions,nonces,issued=self.now,expires=self.now+120,code_pin='a'*64)
    def test_no_scope_when_manifest_has_changed_or_default_gate_allows(self):
        from pathlib import Path
        manifest=self.broker.registry.export_manifest()
        for row in manifest['agents']:
            if row['role']=='forrageiras':row['capabilities'].append('fontes44.ibge_municipality_get')
        registry=ColonyRegistry(manifest,inventory_path=Path(fixtures.__file__).resolve().parents[1]/'docs/missoes/role_inventory35.json')
        auth=Authenticator({k:bytes.fromhex(v) for k,v in self.broker.auth.public.items()},
                audience=self.broker.auth.audience,epoch=self.broker.auth.epoch,generation=2,manifest_digest=registry.digest)
        other=Broker(self.broker.connect,auth,registry,self.broker.bindings)
        ring=Ring(other.seal,dict(self.ring.actors))
        with self.assertRaises(PermissionError):
            d.build_plan(other,ring,{t.role:t.session for t in self.plan.tasks},{t.role:t.nonce for t in self.plan.tasks},
                         issued=self.now,expires=self.now+120,code_pin='a'*64)
if __name__=='__main__':unittest.main()
