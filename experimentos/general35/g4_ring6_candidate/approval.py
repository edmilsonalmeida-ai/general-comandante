"""Inactive D3 GitHub owner-approval READ-ONLY validation contract.

Only synthetic fixture evidence is accepted here; no HTTPS reader is installed.
No dispatch/grant/POST, no token, no native trust anchor or protected job is
created. A real future host must implement an independently protected source
reader, validate owner approval for its OWN reviewed run, and use a durable
host lease/private actor readback/admission fence. Historical D2 is not D3.
"""
from dataclasses import dataclass
from hashlib import sha256
import json,re,threading,time
from core.colony_postgres_broker import canonical
from core.d3_public_scope35 import ASSIGNMENTS,hash_obj

DOMAIN='general35-g4-ring6-owner-review-v1'
REPO='edmilsonalmeida-ai/general-comandante'
REPO_ID=1389293938
OWNER='edmilsonalmeida-ai'
OWNER_ID=334182461
ENV='lab'
ENV_ID=31408485141
# Proposed future exact path, not a workflow currently installed by this code.
PATH='.github/workflows/general35-g4-ring6-lab.yml'
HISTORICAL_D2_RUN=52085302400
HISTORICAL_D2_WORKFLOW=470103884
TTL=30
CAPS={'approval':32768,'attempt':131072,'pending':16384,'workflow_source':65536}

def require(ok):
    if not ok:raise PermissionError('D3_GITHUB_APPROVAL_REVIEW_REFUSED')

def hexpin(value,n=64):
    require(type(value) is str and re.fullmatch('[a-f0-9]{'+str(n)+'}',value));return value

def scope_pin():
    # Public task policy only; no private actor IDs/session/nonces in a workflow.
    return hash_obj(["general35-g4-ring6-scope-v1","GENERAL_LAB_ONLY",0,6,[["engenharia","ibge_municipality_get",{"municipality":5103601}],["ciencias","sidra_population_2022_get",{"municipality":5104807}],["operacoes","sidra_population_2022_get",{"municipality":5105200}],["governanca","ibge_municipality_get",{"municipality":5103908}],["vigia","sidra_population_2022_get",{"municipality":5107404}],["conselho","ibge_municipality_get",{"municipality":5107602}]],["plan_max_s",1500,"frame_max_s",120]])

@dataclass(frozen=True)
class ExpectedJob:
    """Trusted future reviewed host configuration, never derived from API JSON."""
    run_id:int
    workflow_id:int
    head_sha:str
    source_sha256:str
    scope_sha256:str
    def body(self):
        require(type(self.run_id) is int and self.run_id>0 and self.run_id not in (HISTORICAL_D2_RUN,52382001781,52368342996,52386375952,52420803371,52428250118,52431580349)
                and type(self.workflow_id) is int and self.workflow_id>0 and self.workflow_id not in (HISTORICAL_D2_WORKFLOW,471786489,472110565,472169937,472357027,472378046)
                and self.scope_sha256==scope_pin())
        return {'domain':DOMAIN,'repo':REPO,'repo_id':REPO_ID,'owner':OWNER,
                'owner_id':OWNER_ID,'environment':ENV,'environment_id':ENV_ID,
                'run_id':self.run_id,'workflow_id':self.workflow_id,'path':PATH,
                'head_sha':hexpin(self.head_sha,40),'head_branch':'main',
                'source_sha256':hexpin(self.source_sha256),'scope_sha256':self.scope_sha256,
                'event':'workflow_dispatch','attempt':1,'required_status':'in_progress'}
    @property
    def id(self):return hash_obj(self.body())
    def urls(self):
        _=self.body()
        base='https://api.github.com/repos/'+REPO+'/actions/runs/'+str(self.run_id)
        return {'approval':base+'/approvals','attempt':base+'/attempts/1',
                'pending':base+'/pending_deployments',
                'workflow_source':'https://raw.githubusercontent.com/'+REPO+'/'+self.head_sha+'/'+PATH}

@dataclass(frozen=True)
class FixtureReaderAnchor:
    """A synthetic, independent source-receipt signer; NO native trust."""
    public:bytes
    expected_job_sha256:str

@dataclass(frozen=True)
class FixtureObservation:
    """Exact bytes + signed synthetic transport metadata. Never a real GET."""
    body:dict
    raw:bytes
    signature:str

def observation_body(job,kind,raw,observed):
    """A fixture helper, NOT a trusted HTTPS implementation."""
    require(kind in CAPS and type(raw) is bytes and 0<len(raw)<=CAPS[kind]
            and type(observed) is int)
    url=job.urls()[kind]
    return {'domain':DOMAIN,'source':'SYNTHETIC_FIXTURE_ONLY','job_id':job.id,'kind':kind,
            'method':'GET','url':url,'final_url':url,'status':200,
            'redirects':0,'tls_verified':True,'bounded':True,
            'raw_length':len(raw),'raw_sha256':sha256(raw).hexdigest(),'observed':observed}

def detached(anchor,obs,job,kind,now):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    require(type(anchor) is FixtureReaderAnchor and type(obs) is FixtureObservation)
    require(type(obs.body) is dict and type(obs.raw) is bytes and type(obs.signature) is str
            and re.fullmatch('[0-9a-f]{128}',obs.signature))
    stamp=obs.body.get('observed')
    require(type(stamp) is int and 0<=now-stamp<=TTL)
    wanted=observation_body(job,kind,obs.raw,stamp)
    require(canonical(obs.body)==canonical(wanted))
    try:Ed25519PublicKey.from_public_bytes(anchor.public).verify(bytes.fromhex(obs.signature),canonical(wanted))
    except Exception:raise PermissionError('D3_GITHUB_APPROVAL_REVIEW_REFUSED') from None
    return obs.raw

def parse(raw):
    def unique(pairs):
        d=dict(pairs);require(len(d)==len(pairs));return d
    def forbidden(_):raise ValueError
    return json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=forbidden)

def is_owner(value):
    return (type(value) is dict and type(value.get('id')) is int and value['id']==OWNER_ID
            and value.get('login')==OWNER and value.get('type')=='User')

def is_repo(value):
    return (type(value) is dict and type(value.get('id')) is int and value['id']==REPO_ID
            and value.get('full_name')==REPO and is_owner(value.get('owner')))

def check_attempt(job,raw):
    run=parse(raw)
    require(type(run) is dict)
    ints={'id':job.run_id,'workflow_id':job.workflow_id,'run_attempt':1}
    strs={'path':PATH,'head_sha':job.head_sha,'head_branch':'main','event':'workflow_dispatch','status':'in_progress'}
    require(all(type(run.get(k)) is int and run[k]==v for k,v in ints.items())
            and all(type(run.get(k)) is str and run[k]==v for k,v in strs.items())
            and 'conclusion' in run and run['conclusion'] is None
            and is_owner(run.get('actor')) and is_owner(run.get('triggering_actor'))
            and is_repo(run.get('repository')) and is_repo(run.get('head_repository'))
            and 'referenced_workflows' in run and run['referenced_workflows']==[])
    # This checks an API observation, not proof of the actual runner/job or actors.
    return True

def check_approval(raw):
    records=parse(raw)
    require(type(records) is list and len(records)==1)
    row=records[0]
    require(type(row) is dict and row.keys()=={'comment','environments','state','user'}
            and row['state']=='approved' and is_owner(row['user'])
            and (row['comment'] is None or type(row['comment']) is str and len(row['comment'])<=4096))
    envs=row['environments'];require(type(envs) is list and len(envs)==1)
    e=envs[0]
    require(type(e) is dict and e.keys()=={'can_admins_bypass','created_at','html_url','id','name','node_id','updated_at','url'}
            and type(e['id']) is int and e['id']==ENV_ID and e['name']==ENV
            and type(e['can_admins_bypass']) is bool)
    # created_at/updated_at describe environment, not approval freshness.
    # Comments and environment metadata are not output or policy inputs.
    return True

def check_pending(raw):require(parse(raw)==[])

def check_workflow(job,raw):
    require(sha256(raw).hexdigest()==job.source_sha256)
    # The protected reviewed workflow must contain a single reviewed literal
    # public scope pin. This is not a code semantic review by itself.
    marker=('# G4_PILOT_SCOPE_SHA256='+job.scope_sha256).encode('ascii')
    lines=raw.splitlines()
    require(sum(line.strip()==marker for line in lines)==1)

class FixtureReview:
    """In-process one-time *review* only; never approval, native reader or fence."""
    def __init__(self,job,anchor):
        require(type(job) is ExpectedJob and type(anchor) is FixtureReaderAnchor
                and type(anchor.public) is bytes and len(anchor.public)==32
                and anchor.expected_job_sha256==job.id)
        self._job=job;self._anchor=anchor;self._used=False;self._lock=threading.Lock()
    def review(self,observations):
        with self._lock:
            try:
                require(not self._used and type(observations) is dict and observations.keys()==CAPS.keys())
                now=int(time.time());job=self._job
                raw={k:detached(self._anchor,observations[k],job,k,now) for k in CAPS}
                # Verify exact historical-exclusion and reviewed source before owner evidence.
                check_workflow(job,raw['workflow_source']);check_attempt(job,raw['attempt'])
                check_approval(raw['approval']);check_pending(raw['pending'])
                self._used=True
                proof=hash_obj([job.id,*[(k,sha256(raw[k]).hexdigest()) for k in CAPS]])
                return {'status':'SYNTHETIC_GITHUB_APPROVAL_CONTRACT_MATCH','fixture_only':True,
                        'review_digest':proof,'dispatch_authorized':False,
                        'actual_https_get':0,'native_owner_approval_proven':False,
                        'native_actor_sessions_proven':False,'native_host_lease_proven':False,
                        'durable_fence_proven':False,'historical_d2_accepted':False}
            except Exception:raise PermissionError('D3_GITHUB_APPROVAL_REVIEW_REFUSED') from None
