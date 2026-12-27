"""D2 retention core candidate; no dispatch or durable admission.
Caller must own fresh lease and a separately reviewed one-shot D2 journal.
D1 journal raw source is the sole lookup; public lesson is never delivered.
"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from types import MappingProxyType
from uuid import UUID
import json, re
from core import p2_delivery35 as p, p2_journal35 as j
from core.ring9_runtime import Ring,ROLES,digest,require
from core.colony_postgres_broker import Broker,canonical
from core.colony_content_resolver35 import ContentScope,resolve_content

D1_CHAIN='09e5ab66219a1ce1fefc35bddb834793d354a599ab873066f130d177465e80ea'
D1_RECEIPTS='f093b4d606d69bfc39b9b6be1dcf81e1bb5fa70c7c06337e5a07276a2fa8940b'
NOT_BEFORE=datetime(2026,12,27,1,26,42,tzinfo=timezone.utc)
D2_DELTA={'sessions':9,'receipts':36,'messages':0,'acks':0,'memories':9}
HEX=re.compile('[a-f0-9]{64}')
@dataclass(frozen=True)
class RecoveredRole:
    source: bytes
    grades: tuple

@dataclass(frozen=True)
class RecoveredD1:
    cycle: object
    baseline_raw: bytes
    roles: object
    used: frozenset
    chain: str
    receipt_set: str
    @property
    def baseline(self):return j.unpack(self.baseline_raw)

def _recover(audit, current, *, chain, receipt_set, observed_at):
    """Fixture seam only; protected actual caller uses fixed production anchors."""
    m,_,state,actual_chain,issues,rows,pending,summary=audit
    require(state=='COMPLETE' and actual_chain==chain and pending is False
            and len(rows)==69 and len(issues)==18 and type(summary) is bytes)
    require(type(m) is dict and m.keys()=={'plan','before','identity'})
    plan=m['plan']
    old=p.Cycle(Ring(plan['seal'],plan['actors']),plan['nonce'],plan['sessions'])
    require(j.pack(plan)==j.pack(j.plan(old)))
    before=m['before']; p.validate_start(old,before)
    require(type(current) is dict and {k:len(current[k]) for k in p.BASE}
            =={k:p.BASE[k]+p.DELTA[k] for k in p.BASE})
    operations={role:[] for role in ROLES};attempts={}
    for ordinal,(claim,result) in enumerate(rows):
        require(type(claim) is dict and claim.keys()=={'ordinal','role','parameter','challenge','answer','source'}
                and claim['ordinal']==ordinal and claim['role'] in ROLES and result is not None)
        role=claim['role'];parameter=claim['parameter']
        operations[role].append((parameter,result))
        if claim['challenge'] is not None:
            ch=claim['challenge'];key=(role,ch['stage'])
            require(key not in attempts and ch['stage'] in p.STAGES
                    and type(claim['answer']) is str and type(claim['source']) is str)
            attempts[key]=(ch,claim['answer'].encode(),claim['source'].encode())
        else:require(claim['answer'] is None and claim['source'] is None)
    # Verifies complete D1 authenticated parameter/result bindings, receipts,
    # exact before+delta against independently acquired current PG readback.
    # p.verify_delta uses public rubric only for comparison, never as lookup.
    actual=p.verify_delta(old,before,current,operations,attempts)
    require(j.pack(actual)==summary and actual['receipt_set_digest']==receipt_set)
    used=frozenset();out={};obs=p.assessment.utc(observed_at)
    require(obs>=NOT_BEFORE)
    for role in ROLES:
        prior=();raw_source=None
        for claim,result in rows:
            if claim['role']!=role or claim['challenge'] is None:continue
            ch=claim['challenge'];answer=claim['answer'].encode();source=claim['source'].encode()
            require(raw_source is None or raw_source==source)
            require(sha256(source).hexdigest()==p.LESSON_REF.removeprefix('sha256:'))
            stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
            grade,args=p.verify_signed_answer(old,role,ch,answer,source,claim['parameter'],
                                              now=stamp,prior=prior,used_ids=used)
            require(canonical(args)==canonical(claim['parameter']['args']))
            raw_source=source;prior+=(grade,);used|={grade.assessment_id}
        require(tuple(g.stage for g in prior)==('comprehension','practice')
                and all(g.actor==old.ring.member(role) and g.session==old.sessions[role] for g in prior)
                and raw_source is not None and obs>=prior[-1].accepted_at+timedelta(hours=1))
        out[role]=RecoveredRole(raw_source,prior)
    require(len(used)==18)
    return RecoveredD1(old,j.pack(current),MappingProxyType(out),used,chain,receipt_set)

def read_d1(path,current,*,lease,observed_at):
    """Only within verified B+C native scope; never opens D1 writable."""
    require(lease() is True)
    ident=j.private(path);db=j.connect(path,ident,True)
    try:
        db.execute('PRAGMA query_only=ON')
        require(db.execute('PRAGMA query_only').fetchone()==(1,))
        db.execute('BEGIN')
        data=j.audit(db)
        require(j.pack(data[0]['identity'])==j.pack(ident))
        recovered=_recover(data,current,chain=D1_CHAIN,receipt_set=D1_RECEIPTS,observed_at=observed_at)
        require(j.private(path,ident)==ident and lease() is True)
        return recovered
    finally:db.close()

@dataclass(frozen=True)
class Retention:
    prior: RecoveredD1
    nonce: str
    sessions: dict
    def __post_init__(self):
        require(type(self.prior) is RecoveredD1 and type(self.nonce) is str
                and re.fullmatch('[a-f0-9]{32}',self.nonce)
                and type(self.sessions) is dict and self.sessions.keys()==set(ROLES)
                and len({p.uid(x) for x in self.sessions.values()})==9
                and not set(self.sessions.values()).intersection(x['session_id'] for x in self.prior.baseline['sessions']))
        object.__setattr__(self,'sessions',MappingProxyType(dict(self.sessions)))
    @property
    def ring(self):return self.prior.cycle.ring
    @property
    def id(self):
        return digest(['p2-retention-d2',self.prior.cycle.id,self.prior.chain,self.prior.receipt_set,
                       self.nonce,[(r,self.ring.member(r),self.sessions[r]) for r in ROLES]])
    def challenge(self,role,issued_at):
        require(role in ROLES)
        t=p.assessment.utc(issued_at);prior=self.prior.roles[role].grades
        require(t>=NOT_BEFORE and t>=prior[-1].accepted_at+timedelta(hours=1))
        nonce=digest(['p2-retention-d2',self.id,role,self.sessions[role]])[:32]
        ch=p.assessment.make_challenge(role,'retention',nonce,t)
        require(ch['assessment_id'] not in self.prior.used)
        return ch

def _source_from_audit(data,cycle,role):
    """After an authoritative read, validate fresh complete D1 audit and scope."""
    m,_,state,chain,issues,rows,pending,summary=data
    require(type(cycle) is Retention and role in ROLES and state=='COMPLETE'
            and chain==cycle.prior.chain==D1_CHAIN and pending is False
            and len(rows)==69 and len(issues)==18 and type(summary) is bytes)
    require(j.pack(m['plan'])==j.pack(j.plan(cycle.prior.cycle)))
    stated=j.unpack(summary)
    require(stated['receipt_set_digest']==cycle.prior.receipt_set==D1_RECEIPTS)
    expected=cycle.prior.roles[role];found=[]
    for claim,result in rows:
        if claim['role']!=role or claim['challenge'] is None:continue
        require(result is not None and len(found)<2 and type(claim['source']) is str
                and type(claim['answer']) is str)
        ch=claim['challenge'];grade=expected.grades[len(found)]
        receipt=result['receipt']
        require(ch['assessment_id']==grade.assessment_id and ch['stage']==grade.stage
                and receipt['agent_id']==grade.actor and receipt['session_id']==grade.session
                and p.assessment.utc(datetime.fromisoformat(receipt['recorded_at']))==grade.accepted_at
                and sha256(claim['answer'].encode()).hexdigest()==grade.answer_sha256)
        raw=claim['source'].encode()
        require(raw==expected.source and sha256(raw).hexdigest()==p.LESSON_REF.removeprefix('sha256:'))
        found.append(raw)
    require(len(found)==2 and found[0]==found[1])
    return found[0]

def _read_scoped_source(path,cycle,role,scope,lease):
    """On-demand physical D1 read-only lookup; no cached source fallback."""
    key=cycle.prior.cycle.memory()['key']
    expected=ContentScope(cycle.ring.member(role),cycle.sessions[role],2,'read_memory',key,p.LESSON_REF)
    require(scope==expected and lease() is True)
    ident=j.private(path);db=j.connect(path,ident,True)
    try:
        db.execute('PRAGMA query_only=ON')
        require(db.execute('PRAGMA query_only').fetchone()==(1,))
        db.execute('BEGIN')
        data=j.audit(db)
        require(j.pack(data[0]['identity'])==j.pack(ident))
        raw=_source_from_audit(data,cycle,role)
        require(j.private(path,ident)==ident and lease() is True)
        return raw
    finally:db.close()

def validate_own_memory_receipt(cycle,role,parameter,result):
    """Prepared/authenticated, durably settled read only. Never bulk resolve."""
    require(type(cycle) is Retention and role in ROLES)
    p._scope(cycle,role,parameter,'read_memory',{})
    require(type(result) is dict and result.keys()=={'receipt','data','result_text'})
    receipt=result['receipt']; Broker._check_receipt(receipt,cycle.ring.member(role),2)
    raw=result['result_text']; rows=result['data']
    require(type(raw) is str and len(raw.encode())<=16384 and sha256(raw.encode()).hexdigest()==receipt['result_sha256']
            and canonical(json.loads(raw))==canonical(rows) and receipt['request_sha256']==parameter['request_sha256']
            and receipt['session_id']==cycle.sessions[role] and receipt['action']=='read_memory'
            and receipt['subject']==cycle.sessions[role] and receipt['repeated'] is False)
    stamp=p.assessment.utc(datetime.fromisoformat(receipt['recorded_at']))
    require(parameter['issued']<=int(stamp.timestamp())<parameter['expires'] and stamp>=NOT_BEFORE)
    require(type(rows) is list and len(rows)<=64)
    seen=set()
    for row in rows:
        require(type(row) is list and len(row)==3 and type(row[0]) is str and 0<len(row[0])<=256
                and row[0] not in seen and type(row[1]) is int and row[1]>0
                and type(row[2]) is dict and row[2].keys()=={'ref'} and type(row[2]['ref']) is str
                and re.fullmatch('sha256:[a-f0-9]{64}',row[2]['ref']))
        seen.add(row[0])
    key=cycle.prior.cycle.memory()['key']; ref=p.LESSON_REF
    require([r for r in rows if r[0]==key]==[[key,1,{'ref':ref}]])
    expected=ContentScope(cycle.ring.member(role),cycle.sessions[role],2,'read_memory',key,ref)
    return expected

def resolve_own_memory(cycle,role,parameter,result,*,d1_path,lease,authorize):
    expected=validate_own_memory_receipt(cycle,role,parameter,result)
    return resolve_content(expected,lambda s:s==expected and lease() is True and authorize(s) is True,
                           lambda s:_read_scoped_source(d1_path,cycle,role,s,lease))

def verify_retention(cycle,role,challenge,answer_raw,source_raw,parameter,*,now,used_ids):
    require(type(cycle) is Retention and role in ROLES and type(used_ids) is frozenset
            and cycle.prior.used.issubset(used_ids))
    require(challenge==cycle.challenge(role,datetime.fromisoformat(challenge['issued_at'])))
    expected=cycle.prior.roles[role]
    require(type(answer_raw) is bytes and 0<len(answer_raw)<=4096 and type(source_raw) is bytes
            and source_raw==expected.source and sha256(source_raw).hexdigest()==p.LESSON_REF.removeprefix('sha256:'))
    answer=json.loads(answer_raw);source=json.loads(source_raw)
    require(p.assessment.canonical(answer)==answer_raw and p.assessment.canonical(source)==source_raw)
    args=p.answer_args(cycle,role,challenge,sha256(answer_raw).hexdigest())
    p._scope(cycle,role,parameter,'put_memory',args)
    grade=p.assessment.verify_answer(challenge,answer,source,role=role,actor=cycle.ring.member(role),
                                     session=cycle.sessions[role],now=now,prior=expected.grades,used_ids=used_ids)
    require(grade.answer_sha256==sha256(answer_raw).hexdigest())
    return grade,args
