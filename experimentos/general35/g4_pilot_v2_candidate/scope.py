"""GENERAL #35 D3 item 7: INACTIVE prospective contract, fixture-only.

The existing sealed GEN2 registry remains broker-only for these seven roles.
This is a distinct policy proposal, NOT a ColonyTools capability, not a grant,
not a durable fence, not a new production owner identity, and not authorization
to perform network I/O. No native trust anchor is installed by this code.
Only a separately approved protected native policy may implement this scheme.
"""
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType
from uuid import UUID
import re,time,threading
from core.colony_postgres_broker import Broker,canonical
from core.ring9_runtime import ROLES,Ring,check_binding

DOMAIN='general35-d3-public-read-review-v1'
OWNER='edmilsonalmeida-ai'
SCOPE='GENERAL_LAB_ONLY'
ASSIGNMENTS=MappingProxyType({
    'forrageiras':('ibge_municipality_get',5104203),
    'engenharia':('ibge_municipality_get',5103601),
    'ciencias':('sidra_population_2022_get',5104807),
    'operacoes':('sidra_population_2022_get',5105200),
    'governanca':('ibge_municipality_get',5103908),
    'vigia':('sidra_population_2022_get',5107404),
    'conselho':('ibge_municipality_get',5107602),
})
MAX_PLAN_TTL=1500  # isolated V2 orchestration window; signed frame MAX_TTL stays 120
HEX=re.compile('[0-9a-f]{64}\\Z')
NONCE=re.compile('[0-9a-f]{32}\\Z')

def require(ok):
    if not ok:raise PermissionError('D3_PUBLIC_REVIEW_REFUSED')

def pin(s):
    require(type(s) is str and HEX.fullmatch(s));return s

def uid(s):
    require(type(s) is str and str(UUID(s))==s);return s

def hash_obj(v):return sha256(canonical(v)).hexdigest()

def detached(public,body,signature):
    """Verify exact canonical proof with externally fixed, synthetic fixture key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        require(type(public) is bytes and len(public)==32 and type(signature) is str
                and re.fullmatch('[0-9a-f]{128}',signature))
        Ed25519PublicKey.from_public_bytes(public).verify(bytes.fromhex(signature),canonical(body))
    except Exception:raise PermissionError('D3_PUBLIC_REVIEW_REFUSED') from None

@dataclass(frozen=True)
class Task:
    role:str; actor:str; runtime:str; actor_public:str
    session:str; operation:str; municipality:int; nonce:str
    def obj(self):
        return {'role':self.role,'actor':self.actor,'runtime':self.runtime,
                'actor_public':self.actor_public,'session':self.session,'operation':self.operation,
                'operands':{'municipality':self.municipality},'nonce':self.nonce}

@dataclass(frozen=True)
class Plan:
    seal:str; manifest:str; epoch:str; issued:int; expires:int; code_pin:str
    tasks:tuple
    @property
    def body(self):
        require(type(self.tasks) is tuple and len(self.tasks)==7 and all(type(t) is Task for t in self.tasks))
        return {'domain':DOMAIN,'scope':SCOPE,'owner':OWNER,'generation':2,
                'seal':self.seal,'manifest':self.manifest,'epoch':self.epoch,'issued':self.issued,
                'expires':self.expires,'code_pin':self.code_pin,'max_calls_per_actor':1,
                'cost_micro_usd':0,'tasks':[t.obj() for t in self.tasks]}
    @property
    def id(self):return hash_obj(self.body)
    def task(self,role):
        require(role in ASSIGNMENTS)
        found=[t for t in self.tasks if t.role==role];require(len(found)==1);return found[0]

def binding(broker,ring):
    require(type(broker) is Broker and type(ring) is Ring)
    check_binding(broker,ring)
    require(broker.auth.generation==2 and broker.auth.manifest_digest==broker.registry.digest)
    for role in ASSIGNMENTS:
        actor=ring.member(role);entry=broker.registry.get(actor)
        claims=broker.registry.context('register',actor)
        require(entry.status=='BOUND' and entry.role==role and set(entry.capabilities)=={'broker35'}
                and claims['manifest_digest']==broker.auth.manifest_digest
                and claims['runtime_binding']==entry.runtime_binding)
        # The existing plugin capability gate must still deny. Never call
        # ColonyTools.run or use an approval to make context('read') succeed.
        for op in ('ibge_municipality_get','sidra_population_2022_get'):
            try:broker.registry.context('read',actor,plugin='fontes44.'+op)
            except PermissionError:pass
            else:require(False)

def build_plan(broker,ring,sessions,nonces,*,issued,expires,code_pin):
    binding(broker,ring)
    require(type(sessions) is dict and sessions.keys()==set(ASSIGNMENTS)
            and type(nonces) is dict and nonces.keys()==set(ASSIGNMENTS))
    require(type(issued) is int and type(expires) is int and 0<expires-issued<=MAX_PLAN_TTL)
    require(len({uid(s) for s in sessions.values()})==7)
    require(all(type(n) is str and NONCE.fullmatch(n) for n in nonces.values()) and len(set(nonces.values()))==7)
    pin(code_pin)
    tasks=[]
    for role,(operation,municipality) in ASSIGNMENTS.items():
        actor=ring.member(role);entry=broker.registry.get(actor)
        tasks.append(Task(role,actor,entry.runtime_binding,pin(broker.auth.public[actor]),sessions[role],operation,municipality,nonces[role]))
    return Plan(broker.seal,broker.registry.digest,broker.auth.epoch,issued,expires,code_pin,tuple(tasks))

def approval_body(plan,evidence_sha):
    return {'domain':DOMAIN,'purpose':'fixture-owner-approval-review-only','owner':OWNER,
            'scope':SCOPE,'plan_id':plan.id,'evidence_sha256':pin(evidence_sha),
            'issued':plan.issued,'expires':plan.expires}

def reservation(plan,role):
    t=plan.task(role)
    # Dedicated namespace, does not use the legacy fontes44 reservation. A
    # future reviewed host could persist this one exact signed broker request,
    # but this module only reviews it; it never calls Broker.execute.
    return {'key':'d3scope.'+plan.id+'.'+role,'version':1,
            'value':'sha256:'+hash_obj([DOMAIN,plan.id,t.obj()])}

def session_body(plan,role,request_sha,observed):
    t=plan.task(role)
    return {'domain':DOMAIN,'purpose':'fixture-independent-open-session-readback',
            'plan_id':plan.id,'generation':2,'manifest':plan.manifest,'seal':plan.seal,
            'role':role,'actor':t.actor,'runtime':t.runtime,'session':t.session,
            'request_sha256':pin(request_sha),'open':True,'observed':observed}

@dataclass(frozen=True)
class FixtureAnchor:
    """Explicitly synthetic fixture-only inputs; never a native owner authority.

    A future native gate must bind independently approved policy/code and
    approval evidence to trusted host provenance, and cannot accept these
    caller-supplied fixture anchors as approval.
    """
    owner_public:bytes; readback_public:bytes; code_pin:str; evidence_sha:str

class Review:
    """One in-process prospective review per actor; no execution or persistence."""
    def __init__(self,broker,ring,plan,anchor,owner_proof):
        binding(broker,ring)
        require(type(plan) is Plan and type(anchor) is FixtureAnchor)
        require(type(anchor.owner_public) is bytes and type(anchor.readback_public) is bytes
                and len(anchor.owner_public)==len(anchor.readback_public)==32
                and anchor.owner_public!=anchor.readback_public
                and all(x.hex() not in broker.auth.public.values() for x in (anchor.owner_public,anchor.readback_public)))
        require(anchor.code_pin==plan.code_pin);pin(anchor.evidence_sha)
        wanted=approval_body(plan,anchor.evidence_sha)
        require(type(owner_proof) is dict and owner_proof.keys()=={'body','signature'}
                and canonical(owner_proof['body'])==canonical(wanted))
        detached(anchor.owner_public,wanted,owner_proof['signature'])
        self._broker=broker;self._ring=ring;self._plan=plan;self._anchor=anchor
        self._states={r:'UNREVIEWED' for r in ASSIGNMENTS};self._nonces=set();self._lock=threading.Lock()
        self._verify_plan()
    def _verify_plan(self):
        p=self._plan
        expected=build_plan(self._broker,self._ring,{t.role:t.session for t in p.tasks},
                   {t.role:t.nonce for t in p.tasks},issued=p.issued,expires=p.expires,code_pin=p.code_pin)
        require(type(p.tasks) is tuple and canonical(expected.body)==canonical(p.body))
    def review_once(self,role,actor_request,session_proof):
        with self._lock:return self._review_once(role,actor_request,session_proof)
    def _review_once(self,role,actor_request,session_proof):
        """Verify detached owner/host fixture proofs and existing actor signature.

        Reports prospective match only; even a match cannot be dispatched.
        In-process one-shot state is deliberately not called a durable ledger.
        """
        try:
            self._verify_plan()
            p=self._plan;t=p.task(role);now=int(time.time())
            require(p.issued<=now<p.expires and self._states[role]=='UNREVIEWED')
            q=self._broker.prepare(actor_request)
            require(q['generation']==2 and q['seal']==p.seal and q['actor']==t.actor
                    and q['session']==t.session and q['role']=='general35_'+role
                    and q['action']=='put_memory' and canonical(q['args'])==canonical(reservation(p,role))
                    and p.issued<=q['issued']<=now<q['expires']<=p.expires
                    and q['nonce'] not in self._nonces)
            require(type(session_proof) is dict and session_proof.keys()=={'body','signature'}
                    and type(session_proof['body']) is dict)
            stamp=session_proof['body'].get('observed')
            require(type(stamp) is int and q['issued']<=stamp<=now and now-stamp<=30)
            wanted=session_body(p,role,q['request_sha256'],stamp)
            require(canonical(wanted)==canonical(session_proof['body']))
            detached(self._anchor.readback_public,wanted,session_proof['signature'])
            self._nonces.add(q['nonce']);self._states[role]='REVIEWED_NO_DISPATCH'
            return {'status':'SYNTHETIC_SCOPE_REVIEW_MATCH','role':role,'plan_id':p.id,
                    'request_sha256':q['request_sha256'],'operation':t.operation,
                    'operands':{'municipality':t.municipality},'generation':2,
                    'fixture_only':True,'legacy_capability_granted':False,
                    'dispatch_authorized':False,'native_owner_approval_proven':False,
                    'native_readback_proven':False,'durable_fence_proven':False,
                    'actual_get_calls':0,'cost_micro_usd':0}
        except Exception:raise PermissionError('D3_PUBLIC_REVIEW_REFUSED') from None
    def mark_unknown(self,role):
        """Model terminal unknown path: no retry or clearing the prior review."""
        with self._lock:
            require(role in ASSIGNMENTS and self._states[role]=='REVIEWED_NO_DISPATCH')
            self._states[role]='UNKNOWN_RECONCILE_ONLY'
    def state(self,role):
        with self._lock:
            require(role in ASSIGNMENTS);return self._states[role]
