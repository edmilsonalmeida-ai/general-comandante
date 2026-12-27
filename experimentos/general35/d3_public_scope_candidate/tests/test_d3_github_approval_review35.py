"""Synthetic API fixtures only. No GET, provider, token or workflow dispatch."""
import copy,time,unittest
from dataclasses import replace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import d3_github_approval_review35 as a
from core.colony_postgres_broker import canonical
from hashlib import sha256

class AuthorityReviewTests(unittest.TestCase):
    def setUp(self):
        self.key=Ed25519PrivateKey.generate();self.now=int(time.time())
        self.source=('# D3_SCOPE_SHA256='+a.scope_pin()+'\n# synthetic fixture only\n').encode()
        self.job=a.ExpectedJob(900000001,900000002,'a'*40,sha256(self.source).hexdigest(),a.scope_pin())
        self.anchor=a.FixtureReaderAnchor(self.key.public_key().public_bytes_raw(),self.job.id)
        self.owner={'id':a.OWNER_ID,'login':a.OWNER,'type':'User'}
        self.repo={'id':a.REPO_ID,'full_name':a.REPO,'owner':self.owner}
        self.env={'id':a.ENV_ID,'name':'lab','can_admins_bypass':False,
                  'created_at':'fixture','updated_at':'fixture','node_id':'fixture',
                  'html_url':'fixture','url':'fixture'}
        self.approved=[{'comment':'fixture private comment','environments':[self.env],'state':'approved','user':self.owner}]
        self.run={'id':self.job.run_id,'workflow_id':self.job.workflow_id,'run_attempt':1,
                  'path':a.PATH,'head_sha':self.job.head_sha,'head_branch':'main','event':'workflow_dispatch',
                  'status':'in_progress','conclusion':None,'actor':self.owner,'triggering_actor':self.owner,
                  'repository':self.repo,'head_repository':self.repo,'referenced_workflows':[]}
    def obs(self,kind,raw,*,job=None,stamp=None,alter=None,key=None):
        job=job or self.job;stamp=self.now if stamp is None else stamp
        body=a.observation_body(job,kind,raw,stamp)
        if alter:body.update(alter)
        return a.FixtureObservation(body,raw,(key or self.key).sign(canonical(body)).hex())
    def pack(self,*,job=None,source=None,approval=None,attempt=None,pending=None):
        job=job or self.job
        return {'approval':self.obs('approval',canonical(self.approved if approval is None else approval),job=job),
                'attempt':self.obs('attempt',canonical(self.run if attempt is None else attempt),job=job),
                'pending':self.obs('pending',canonical([] if pending is None else pending),job=job),
                'workflow_source':self.obs('workflow_source',self.source if source is None else source,job=job)}
    def review(self,observations=None,job=None,anchor=None):
        return a.FixtureReview(job or self.job,anchor or self.anchor).review(observations or self.pack())
    def test_exact_fixture_and_no_live_claims_replay(self):
        c=a.FixtureReview(self.job,self.anchor);p=self.pack();out=c.review(p)
        self.assertEqual(out['status'],'SYNTHETIC_GITHUB_APPROVAL_CONTRACT_MATCH')
        self.assertEqual(out['actual_https_get'],0)
        for flag in ('dispatch_authorized','native_owner_approval_proven','native_actor_sessions_proven',
                     'native_host_lease_proven','durable_fence_proven','historical_d2_accepted'):
            self.assertFalse(out[flag])
        self.assertNotIn('comment',str(out))
        with self.assertRaises(PermissionError):c.review(p)
    def test_historical_d2_never_accepted(self):
        for job in (replace(self.job,run_id=a.HISTORICAL_D2_RUN),replace(self.job,workflow_id=a.HISTORICAL_D2_WORKFLOW)):
            with self.assertRaises(PermissionError):_ = job.id
        old=copy.deepcopy(self.run);old.update(id=a.HISTORICAL_D2_RUN,workflow_id=a.HISTORICAL_D2_WORKFLOW,
                    path='.github/workflows/general35-p2-d2-carry-lab.yml',head_sha='1c3a69a04a712d0c95efffdd12d6c6672b21dfd6',
                    status='completed',conclusion='success')
        with self.assertRaises(PermissionError):self.review(self.pack(attempt=old))
    def test_cross_run_and_commit_replay_denied(self):
        for other in (replace(self.job,run_id=self.job.run_id+1),replace(self.job,head_sha='c'*40),
                      replace(self.job,workflow_id=self.job.workflow_id+1)):
            anchor=a.FixtureReaderAnchor(self.anchor.public,other.id)
            with self.assertRaises(PermissionError):self.review(self.pack(),job=other,anchor=anchor)
            with self.assertRaises(PermissionError):a.FixtureReview(other,self.anchor)
    def test_attempt_exact_pin_and_owner(self):
        for field,value in [('id',self.job.run_id+1),('workflow_id',self.job.workflow_id+1),('run_attempt',2),
                            ('run_attempt',True),('path','other'),('head_sha','c'*40),('head_branch','lab'),
                            ('event','push'),('status','completed'),('status','waiting'),('conclusion','success'),
                            ('actor',dict(self.owner,id=0)),('triggering_actor',dict(self.owner,id=0)),
                            ('repository',dict(self.repo,id=0)),('head_repository',dict(self.repo,id=0)),
                            ('repository',dict(self.repo,owner=dict(self.owner,id=0))),
                            ('referenced_workflows',[{'path':'other'}])]:
            with self.subTest(field=field,value=value),self.assertRaises(PermissionError):
                self.review(self.pack(attempt=dict(self.run,**{field:value})))
        for field in ('actor','triggering_actor','head_repository','conclusion','referenced_workflows'):
            bad=dict(self.run);bad.pop(field)
            with self.assertRaises(PermissionError):self.review(self.pack(attempt=bad))
    def test_approval_exact_single_holder_and_lab_environment(self):
        for entries in ([],self.approved*2,[dict(self.approved[0],state='rejected')],
                        [dict(self.approved[0],user=dict(self.owner,id=0))],
                        [dict(self.approved[0],user=dict(self.owner,type='Bot'))],
                        [dict(self.approved[0],environments=[dict(self.env,id=0)])],
                        [dict(self.approved[0],environments=[dict(self.env,name='production')])],
                        [dict(self.approved[0],environments=[self.env,self.env])],
                        [dict(self.approved[0],extra='ambiguous')]):
            with self.assertRaises(PermissionError):self.review(self.pack(approval=entries))
        # Environment updated_at and created_at are not approval timestamps.
        self.approved[0]['environments'][0]['updated_at']='old fixture'
        self.assertFalse(self.review()['native_owner_approval_proven'])
    def test_pending_deployments_or_unexpected_shape_denied(self):
        for p in ([{'environment':self.env}],{},False,{'pending':[]}):
            with self.assertRaises(PermissionError):self.review(self.pack(pending=p))
    def test_transport_exact_bounded_no_redirect_no_untrusted_source(self):
        raw=canonical(self.approved)
        for field,value in [('source','ACTUAL_GITHUB_HTTPS'),('method','POST'),('redirects',1),
                            ('status',302),('tls_verified',False),('bounded',False),('raw_length',0),
                            ('raw_sha256','0'*64),('final_url','https://other.invalid/'),
                            ('url','https://other.invalid/'),('job_id','0'*64)]:
            p=self.pack();p['approval']=self.obs('approval',raw,alter={field:value})
            with self.subTest(field=field),self.assertRaises(PermissionError):self.review(p)
        for stamp in (self.now-60,self.now+60):
            p=self.pack();p['approval']=self.obs('approval',raw,stamp=stamp)
            with self.assertRaises(PermissionError):self.review(p)
        p=self.pack();p['approval']=self.obs('approval',raw,key=Ed25519PrivateKey.generate())
        with self.assertRaises(PermissionError):self.review(p)
        p=self.pack();p['approval']=raw
        with self.assertRaises(PermissionError):self.review(p)
        with self.assertRaises(PermissionError):self.obs('approval',b'x'*(a.CAPS['approval']+1))
    def test_dup_json_missing_evidence_and_extra_evidence(self):
        p=self.pack();p['pending']=self.obs('pending',b'{"x":1,"x":2}')
        with self.assertRaises(PermissionError):self.review(p)
        p=self.pack();p.pop('workflow_source')
        with self.assertRaises(PermissionError):self.review(p)
        p=self.pack();p['other']=p['pending']
        with self.assertRaises(PermissionError):self.review(p)
    def test_exact_workflow_hash_and_scope_marker(self):
        p=self.pack(source=self.source+b'# drift\n')
        with self.assertRaises(PermissionError):self.review(p)
        for raw in (b'# no pin\n',self.source+self.source):
            job=replace(self.job,source_sha256=sha256(raw).hexdigest())
            anchor=a.FixtureReaderAnchor(self.anchor.public,job.id)
            with self.assertRaises(PermissionError):self.review(self.pack(job=job,source=raw),job=job,anchor=anchor)
        with self.assertRaises(PermissionError):_ = replace(self.job,scope_sha256='c'*64).id
if __name__=='__main__':unittest.main()
