"""Synthetic transport tests only. No network, actual approval or POST."""
import base64,copy,email.utils,hashlib,os,ssl,time,unittest
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from unittest.mock import patch
from core import d3_github_https_reader35 as h
from core import d3_github_approval_review35 as a
from core.colony_postgres_broker import canonical
import test_d3_github_approval_review35 as prior

class FakeResponse:
    def __init__(self,raw=b'[]',status=200,headers=None):
        self.raw=raw;self.status=status;self.closed=False;self.read_sizes=[]
        self.headers=headers if headers is not None else [('Content-Type','application/json'),
              ('Content-Length',str(len(raw))),('Date',email.utils.format_datetime(datetime.now(timezone.utc),usegmt=True))]
    def getheaders(self):return self.headers
    def read(self,n):
        self.read_sizes.append(n);part,self.raw=self.raw[:n],self.raw[n:];return part
    def close(self):self.closed=True
class FakeConnection:
    def __init__(self,response):
        self.response=response;self.calls=[];self.closed=False
        self.sock=SimpleNamespace(getpeercert=lambda:{'fixture':True},settimeout=lambda timeout:None)
    def connect(self):self.calls.append('CONNECT')
    def request(self,method,path,headers):self.calls.append((method,path,headers))
    def getresponse(self):return self.response
    def close(self):self.closed=True

class HttpsReaderTests(unittest.TestCase):
    def setUp(self):
        self.f=prior.AuthorityReviewTests();self.f.setUp();self.job=self.f.job
        self.worker={'__name__':'fixture_only'}
        exec(compile(h.WORKER,'<worker-fixture>','exec'),self.worker)
        self.now=int(time.time())
        self.environment={'id':a.ENV_ID,'name':'lab','can_admins_bypass':False,
            'protection_rules':[{'id':77352001,'type':'required_reviewers','prevent_self_review':False,
                                 'reviewers':[{'type':'User','reviewer':self.f.owner}]},
                                {'id':77352010,'type':'branch_policy'}],
            'deployment_branch_policy':{'protected_branches':False,'custom_branch_policies':True}}
    def package(self):
        payload={'approval':canonical(self.f.approved),'attempt':canonical(self.f.run),
                 'pending':b'[]','workflow_source':self.f.source,'environment':canonical(self.environment)}
        out={}
        for kind,raw in payload.items():
            url=h.urls(self.job)[kind]
            out[kind]={'url':url,'final_url':url,'method':'GET','status':200,'redirects':0,
                'tls_verified':True,'raw_length':len(raw),'raw_sha256':hashlib.sha256(raw).hexdigest(),
                'observed':self.now,'freshness':({'mode':'IMMUTABLE_PIN_REQUIRED','server_date':None,'age':None}
                          if kind=='workflow_source' else
                          {'mode':'FRESH_DATE_NO_KNOWN_CACHE','server_date':self.now,'age':None}),
                'raw_base64':base64.b64encode(raw).decode('ascii')}
        return out
    def mock_read(self,response,kind='approval',url=None,context=None):
        connection=FakeConnection(response)
        context=context or SimpleNamespace(check_hostname=True,verify_mode=ssl.CERT_REQUIRED,minimum_version=None)
        with patch.object(self.worker['ssl'],'create_default_context',return_value=context),patch.object(
                self.worker['http'].client,'HTTPSConnection',return_value=connection) as constructor:
            value=self.worker['read_one'](kind,url or h.urls(self.job)[kind],h.CAPS[kind],time.monotonic()+5)
        return value,connection,constructor,context
    def test_worker_exact_get_tls_headers_and_bounded_read(self):
        response=FakeResponse()
        value,c,ctor,context=self.mock_read(response)
        self.assertEqual(value['method'],'GET');self.assertEqual(value['raw_length'],2)
        self.assertEqual(ctor.call_args.args[:2],('api.github.com',443))
        self.assertEqual(context.minimum_version,ssl.TLSVersion.TLSv1_2)
        self.assertEqual(c.calls[1][0],'GET')
        self.assertEqual(c.calls[1][1],'/repos/'+a.REPO+'/actions/runs/'+str(self.job.run_id)+'/approvals')
        headers=c.calls[1][2]
        self.assertEqual(headers['Cache-Control'],'no-cache, no-store, max-age=0')
        self.assertEqual(headers['Accept-Encoding'],'identity')
        self.assertFalse(any(x.lower() in ('authorization','cookie','proxy-authorization') for x in headers))
        self.assertTrue(response.closed and c.closed)
        self.assertTrue(all(0<n<=16384 for n in response.read_sizes))
    def test_worker_rejects_redirect_wrong_status_encoding_pagination_and_bound(self):
        normal=FakeResponse().headers
        for response in (FakeResponse(status=302),FakeResponse(status=429),
            FakeResponse(headers=normal+[('Location','https://other.invalid')]),
            FakeResponse(headers=normal+[('Link','<https://api.github.com/page2>; rel="next"')]),
            FakeResponse(headers=normal+[('Content-Encoding','gzip')]),
            FakeResponse(headers=normal+[('Content-Length','2')]),
            FakeResponse(headers=normal+[('Transfer-Encoding','chunked')]),
            FakeResponse(headers=[('Content-Type','application/json'),('Content-Length',str(h.CAPS['approval']+1)),
                                  ('Date',normal[-1][1])]),
            FakeResponse(raw=b'x'*(h.CAPS['approval']+1),headers=[('Content-Type','application/json'),('Date',normal[-1][1])]),
            FakeResponse(raw=b'[]',headers=[('Content-Type','application/json'),('Content-Length','3'),('Date',normal[-1][1])]),
            FakeResponse(headers=[('Content-Type','text/html'),('Content-Length','2'),('Date',normal[-1][1])])):
            with self.assertRaises(PermissionError):self.mock_read(response)
    def test_worker_freshness_stale_or_cache_rejected(self):
        normal=FakeResponse().headers
        old=email.utils.format_datetime(datetime.now(timezone.utc)-timedelta(minutes=2),usegmt=True)
        for headers in (normal[:-1],normal[:-1]+[('Date',old)],normal+[('Age','1')],
                        normal+[('X-Cache','HIT')],normal+[('CF-Cache-Status','STALE')],
                        normal+[('Warning','110 stale')],normal+[('X-Cache-Hits','1')]):
            with self.assertRaises(PermissionError):self.mock_read(FakeResponse(headers=headers))
        value,*_=self.mock_read(FakeResponse(headers=normal+[('Age','0'),('X-Cache','MISS')]))
        self.assertEqual(value['freshness']['age'],0)
        # Immutable exact source may be cached, hash must be checked by parent.
        value,*_=self.mock_read(FakeResponse(raw=self.f.source,headers=[('Content-Type','text/plain'),
                    ('Content-Length',str(len(self.f.source))),('Age','999')]),kind='workflow_source')
        self.assertEqual(value['freshness']['mode'],'IMMUTABLE_PIN_REQUIRED')
    def test_worker_no_arbitrary_url_or_bad_tls_or_expired_deadline(self):
        for url in ('https://other.invalid/x','http://api.github.com/x','https://api.github.com/x',
                    self.job.urls()['approval']+'?x=y','https://api.github.com/repos/'+a.REPO+'/actions/runs/'+str(a.HISTORICAL_D2_RUN)+'/approvals'):
            with self.assertRaises(PermissionError):self.mock_read(FakeResponse(),url=url)
        for c in (SimpleNamespace(check_hostname=False,verify_mode=ssl.CERT_REQUIRED),
                  SimpleNamespace(check_hostname=True,verify_mode=ssl.CERT_NONE)):
            with self.assertRaises(PermissionError):self.mock_read(FakeResponse(),context=c)
        with self.assertRaises(PermissionError):self.worker['remaining'](time.monotonic()-1)
        with self.assertRaises(PermissionError):self.worker['run']({'run_id':self.job.run_id,'head_sha':self.job.head_sha,'url':'https://other.invalid'})
    def test_worker_five_only_exact_generated_locations(self):
        seen=[]
        def read(kind,url,cap,deadline):
            seen.append((kind,url,cap));return {}
        with patch.dict(self.worker,{'read_one':read}):
            self.worker['run']({'run_id':self.job.run_id,'head_sha':self.job.head_sha})
        self.assertEqual(seen,[(k,h.urls(self.job)[k],h.CAPS[k]) for k in ('attempt','approval','pending','environment','workflow_source')])
    def test_package_validates_exact_bytes_freshness_and_existing_contract(self):
        good=self.package()
        self.assertRegex(h.validate_package(self.job,good,self.now),'^[a-f0-9]{64}$')
        for field,value in [('url','https://other.invalid'),('method','POST'),('status',201),
                            ('redirects',1),('tls_verified',False),('raw_length',0),('raw_sha256','0'*64),
                            ('observed',self.now-31),('raw_base64','bad!'),
                            ('freshness',{'mode':'FRESH_DATE_NO_KNOWN_CACHE','server_date':self.now-16,'age':0}),
                            ('freshness',{'mode':'FRESH_DATE_NO_KNOWN_CACHE','server_date':self.now,'age':1})]:
            bad=copy.deepcopy(good);bad['approval'][field]=value
            with self.subTest(field=field),self.assertRaises((PermissionError,ValueError)):
                h.validate_package(self.job,bad,self.now)
        for kind,raw in [('pending',b'[{}]'),('attempt',canonical(dict(self.f.run,status='completed'))),
                         ('approval',canonical(self.f.approved*2)),('workflow_source',b'# wrong\n')]:
            bad=copy.deepcopy(good);bad[kind].update(raw_length=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),
                                                raw_base64=base64.b64encode(raw).decode())
            with self.assertRaises(PermissionError):h.validate_package(self.job,bad,self.now)
    def test_environment_exact_reviewer_configuration_not_enforcement(self):
        good=self.package()
        h.validate_package(self.job,good,self.now)
        for mutate in (
            lambda x:x.update(can_admins_bypass=True),lambda x:x.update(id=0),lambda x:x.update(name='production'),
            lambda x:x['protection_rules'].pop(),lambda x:x['protection_rules'][0].update(id=0),
            lambda x:x['protection_rules'][0].update(prevent_self_review=True),
            lambda x:x['protection_rules'][0].update(reviewers=[]),
            lambda x:x['protection_rules'][0]['reviewers'][0]['reviewer'].update(id=0),
            lambda x:x['protection_rules'][1].update(id=0),
            lambda x:x['deployment_branch_policy'].update(custom_branch_policies=False)):
            env=copy.deepcopy(self.environment);mutate(env)
            raw=canonical(env);bad=copy.deepcopy(good)
            bad['environment'].update(raw_length=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),
                                      raw_base64=base64.b64encode(raw).decode())
            with self.assertRaises(PermissionError):h.validate_package(self.job,bad,self.now)
        approval=copy.deepcopy(self.f.approved);approval[0]['environments'][0]['can_admins_bypass']=True
        raw=canonical(approval);bad=copy.deepcopy(good)
        bad['approval'].update(raw_length=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),
                               raw_base64=base64.b64encode(raw).decode())
        with self.assertRaises(PermissionError):h.validate_package(self.job,bad,self.now)
    def test_outer_subprocess_deadline_stripped_env_and_no_authority(self):
        fixture=SimpleNamespace(returncode=0,stderr=b'',stdout=canonical(self.package())+b'\n')
        with patch.dict(os.environ,{'HTTPS_PROXY':'http://fixture','SSL_CERT_FILE':'fixture','SSLKEYLOGFILE':'fixture',
                       'GITHUB_TOKEN':'fixture','PGPASSWORD':'fixture','OPENAI_API_KEY':'fixture'}),patch.object(
                       h.subprocess,'run',return_value=fixture) as call:
            out=h.collect(self.job,expected_job_sha256=self.job.id)
            kw=call.call_args.kwargs
            self.assertEqual(call.call_args.args[0][1:5],['-I','-B','-S','-c'])
            self.assertEqual(kw['timeout'],28)
            self.assertFalse(any(k in kw['env'] for k in ('HTTPS_PROXY','SSL_CERT_FILE','SSLKEYLOGFILE','GITHUB_TOKEN','PGPASSWORD','OPENAI_API_KEY')))
        for flag in ('dispatch_authorized','native_owner_approval_proven','native_actor_sessions_proven','native_host_lease_proven',
                     'durable_fence_proven','protected_host_attestation_proven','environment_reviewer_enforcement_proven','branch_pattern_verified','independent_reviewer_proven'):
            self.assertFalse(out[flag])
        self.assertNotIn('comment',str(out));self.assertNotIn('raw',str(out))
    def test_outer_wrong_pin_timeout_stderr_malformed_no_retry(self):
        with patch.object(h.subprocess,'run',side_effect=AssertionError('must not execute')):
            with self.assertRaises(PermissionError):h.collect(self.job,expected_job_sha256='0'*64)
        with patch.object(h.subprocess,'run',side_effect=h.subprocess.TimeoutExpired('fixture',28)) as call:
            with self.assertRaises(PermissionError):h.collect(self.job,expected_job_sha256=self.job.id)
            self.assertEqual(call.call_count,1)
        for result in (SimpleNamespace(returncode=1,stderr=b'private path',stdout=b''),
                       SimpleNamespace(returncode=0,stderr=b'private text',stdout=b'{}\n'),
                       SimpleNamespace(returncode=0,stderr=b'',stdout=b'{"x":1,"x":2}\n'),
                       SimpleNamespace(returncode=0,stderr=b'',stdout=b'x'*(h.MAX_PIPE+1))):
            with patch.object(h.subprocess,'run',return_value=result) as call:
                with self.assertRaises(PermissionError) as e:h.collect(self.job,expected_job_sha256=self.job.id)
                self.assertEqual(str(e.exception),'D3_HTTPS_COLLECTOR_RECONCILE_ONLY')
                self.assertEqual(call.call_count,1)
if __name__=='__main__':unittest.main()
