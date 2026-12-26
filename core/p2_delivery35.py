"""GENERAL #35 first technical learning cycle candidate; inactive/offline.

No keys, network, SQL, policy mutations, live dispatch or ledger receipts.
Trusted host must hold existing GEN2 lease, authenticate exact private channels,
prospectively persist unique cycle/role/stage assignment, verify signed Broker
requests/receipts and atomically fence admission before a future integration.
Do not retry after a possibly committed request. This is deterministic exercise
delivery and application only, no delayed retention or semantic learning.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from types import MappingProxyType
from uuid import UUID, uuid5
import json,re
from core import p2_assessment35 as assessment
from core.p2_solver35 import LESSON_PIN
from core.colony_content_resolver35 import ContentScope, resolve_content
from core.ring9_runtime import ROLES,Ring,digest,require
from core.colony_postgres_broker import canonical
from core.ring9_host_readback import OLD_RECEIPT_PIN

NAMESPACE=UUID('54a25159-a9b9-4769-a455-1c9cc5c9580c')
BASE_RECEIPTS='de646302d4e09a7b2fe450ad550cc8fe7c1d9de7e0934e7efa82bb17e148e0b5'
BASE={'sessions':27,'receipts':162,'messages':18,'acks':18,'memories':9}
DELTA={'sessions':9,'receipts':69,'messages':8,'acks':8,'memories':27}
STAGES=('comprehension','practice')
LEARNERS=tuple(r for r in ROLES if r!='micelio')
LESSON_REF='sha256:'+LESSON_PIN
def uid(s):
    require(type(s) is str and str(UUID(s))==s)
    return s

@dataclass(frozen=True)
class Cycle:
    ring: Ring
    nonce: str
    sessions: dict
    def __post_init__(self):
        require(type(self.ring) is Ring and type(self.nonce) is str and re.fullmatch('[0-9a-f]{32}',self.nonce)
                and type(self.sessions) is dict and self.sessions.keys()==set(ROLES))
        require(len({uid(v) for v in self.sessions.values()})==9)
        object.__setattr__(self,'sessions',MappingProxyType(dict(self.sessions)))
    @property
    def id(self):
        return digest(['p2-cycle1',self.ring.seal,BASE_RECEIPTS,LESSON_PIN,self.nonce,
                       [(r,self.ring.member(r),self.sessions[r]) for r in ROLES]])
    def message_id(self,role):
        require(role in LEARNERS)
        return str(uuid5(NAMESPACE,self.id+':'+role))
    def memory(self):
        return {'key':'p2.lesson.'+self.id,'version':1,'value':LESSON_REF}
    def message(self,role):
        return {'message_id':self.message_id(role),'sender':self.ring.member('micelio'),
                'recipient':self.ring.member(role),'reply_to':None,'payload':{'ref':LESSON_REF}}
    def challenge(self,role,stage,issued_at):
        require(role in ROLES and stage in STAGES)
        # Distinct, actor/session-bound, stable stage nonce; only the trusted
        # admission journal can reserve a single actual issued-at per stage.
        nonce=digest(['p2-assessment',self.id,role,self.ring.member(role),self.sessions[role],stage])[:32]
        return assessment.make_challenge(role,stage,nonce,issued_at)

def _scope(cycle,role,parameter,action,args):
    require(role in ROLES and parameter['actor']==cycle.ring.member(role)
            and parameter['session']==cycle.sessions[role] and type(parameter['generation']) is int
            and parameter['generation']==2 and parameter['seal']==cycle.ring.seal
            and parameter['action']==action and canonical(parameter['args'])==canonical(args))

def _result(cycle,role,parameter,result):
    receipt=result['receipt']
    require(receipt['request_sha256']==parameter['request_sha256'] and receipt['agent_id']==cycle.ring.member(role)
            and receipt['session_id']==cycle.sessions[role] and receipt['generation']==2
            and receipt['action']==parameter['action'] and receipt['repeated'] is False)
    return result['data']

def lesson_bytes():
    raw=assessment.canonical(assessment.lesson())
    require(sha256(raw).hexdigest()==LESSON_PIN)
    return raw

def resolve_one_delivery(cycle,role,parameter,result,authorize):
    """Only after a genuine Broker result, under host policy lock until release.
    Neither this exact scope check nor callback authorizes access on its own.
    Never resolve or send unrelated digest-only checkpoint rows.
    """
    require(role in LEARNERS)
    _scope(cycle,role,parameter,'read_messages',{})
    rows=_result(cycle,role,parameter,result)
    require(type(rows) is list and len(rows)<=64 and all(type(r) is dict for r in rows))
    target=[r for r in rows if r.get('message_id')==cycle.message_id(role)]
    expected={**cycle.message(role),'acknowledged':False}
    require(len(target)==1 and canonical(target[0])==canonical(expected))
    scope=ContentScope(cycle.ring.member(role),cycle.sessions[role],2,'read_messages',
                       cycle.message_id(role),LESSON_REF)
    def permitted(s):
        return s==scope and authorize(s) is True
    return resolve_content(scope,permitted,lambda s:lesson_bytes() if s==scope else None)

def answer_args(cycle,role,challenge,answer_hash):
    require(type(answer_hash) is str and re.fullmatch('[0-9a-f]{64}',answer_hash))
    # Digest binds exact answer bytes plus cycle/role/actor/session/challenge.
    envelope={'cycle':cycle.id,'role':role,'actor':cycle.ring.member(role),
              'session':cycle.sessions[role],'assessment_id':challenge['assessment_id'],
              'answer_sha256':answer_hash}
    return {'key':'p2.answer.'+challenge['assessment_id'],'version':1,
            'value':'sha256:'+digest(envelope)}

def verify_signed_answer(cycle,role,challenge,answer_raw,source_raw,parameter,*,now,prior,used_ids):
    """Pure verification after Broker.prepare of signed put_memory, BEFORE DB write.
    Actual byte hash and strict parsed answer must both match signed arguments.
    Prior, used IDs, time, and the admitted challenge belong to trusted host, not actor.
    """
    require(role in ROLES and challenge['stage'] in STAGES)
    expected=cycle.challenge(role,challenge['stage'],datetime.fromisoformat(challenge['issued_at']))
    require(assessment.canonical(expected)==assessment.canonical(challenge))
    require(type(answer_raw) is bytes and 0<len(answer_raw)<=4096 and type(source_raw) is bytes
            and sha256(source_raw).hexdigest()==LESSON_PIN and len(source_raw)<=4096)
    answer=json.loads(answer_raw)
    source=json.loads(source_raw)
    require(assessment.canonical(answer)==answer_raw and assessment.canonical(source)==source_raw)
    args=answer_args(cycle,role,challenge,sha256(answer_raw).hexdigest())
    _scope(cycle,role,parameter,'put_memory',args)
    grade=assessment.verify_answer(challenge,answer,source,role=role,actor=cycle.ring.member(role),
                                    session=cycle.sessions[role],now=now,prior=prior,used_ids=used_ids)
    require(grade.answer_sha256==sha256(answer_raw).hexdigest())
    return grade,args

def steps(cycle,role,answers):
    """Fixed broker actions/stages; challenges are generated after previous grade.
    answers is trusted post-grade mapping, not precomputed answers disclosed to actor.
    """
    require(role in ROLES and set(answers)==set(STAGES))
    out=[('open',{})]
    if role=='micelio':
        out.append(('put_memory',cycle.memory()))
        out.extend(('send',{'peer':cycle.ring.member(r),'message_id':cycle.message_id(r),'value':LESSON_REF})
                   for r in LEARNERS)
    else:
        out.extend([('read_messages',{}),('ack',{'message_id':cycle.message_id(role)}),
                    ('put_memory',cycle.memory())])
    out.extend(('put_memory',answers[s]) for s in STAGES)
    return out+[('close',{})]

def _index(name,rows):
    def key(r):
        if name=='sessions':return r['session_id']
        if name=='receipts':return r['receipt_id']
        if name=='memories':return (r['agent_id'],r['key'],r['version'])
        return r['message_id']
    require(type(rows) is list)
    out={key(r):r for r in rows};require(len(out)==len(rows));return out

def _validate_counts(snapshot,expected):
    require(type(snapshot) is dict and snapshot.keys()=={'seal','old_receipt_count','old_receipt_digest',*BASE})
    require(snapshot['old_receipt_count']==77 and snapshot['old_receipt_digest']==OLD_RECEIPT_PIN)
    require(all(len(_index(k,snapshot[k]))==n for k,n in expected.items()))

def validate_start(cycle,snapshot):
    _validate_counts(snapshot,BASE)
    require(snapshot['seal']==cycle.ring.seal and all(r['closed'] is True for r in snapshot['sessions']))
    require(digest(sorted(snapshot['receipts'],key=lambda r:r['receipt_id']))==BASE_RECEIPTS)
    require(not set(cycle.sessions.values()).intersection(_index('sessions',snapshot['sessions'])))
    ring=cycle.ring
    from collections import Counter
    require(Counter(r['agent_id'] for r in snapshot['sessions'])=={ring.member(r):3 for r in ROLES})
    old_msgs={}
    for r in ROLES:
        for v in (ring.question(r),ring.reply(r)):
            old_msgs[v['message_id']]={'message_id':v['message_id'],'sender':ring.member(r),
                 'recipient':v['peer'],'reply_to':v.get('reply_to'),'payload':{'ref':v['value']}}
    require(_index('messages',snapshot['messages'])==old_msgs)
    require(_index('acks',snapshot['acks'])=={mid:{'message_id':mid,'recipient':v['recipient']} for mid,v in old_msgs.items()})
    require(_index('memories',snapshot['memories'])=={(ring.member(r),ring.task,1):
            {'agent_id':ring.member(r),'key':ring.task,'version':1,'ref':ring.memory(r)['value']} for r in ROLES})
    require(not {cycle.message_id(r) for r in LEARNERS}.intersection(_index('messages',snapshot['messages'])))

def append_only(before,after):
    """Preserve every individual row; neither equivalent counts nor a replacement suffices."""
    require(all(before[k]==after[k] for k in ('seal','old_receipt_count','old_receipt_digest')))
    extra={}
    for name in BASE:
        a,b=_index(name,before[name]),_index(name,after[name])
        require(all(k in b and canonical(b[k])==canonical(row) for k,row in a.items()))
        extra[name]=[v for k,v in b.items() if k not in a]
        require(len(extra[name])==DELTA[name])
    return extra

def verify_delta(cycle,before,after,receipts,attempts):
    """Independent host readback must NOT be assembled from operation results.
    attempts[(role,stage)] = (issued challenge, already independently graded Grade).
    No successful return claims semantic learning/retention or plugin permission.
    """
    validate_start(cycle,before)
    _validate_counts(after,{k:BASE[k]+DELTA[k] for k in BASE})
    extra=append_only(before,after)
    require(set(attempts)=={(r,s) for r in ROLES for s in STAGES})
    answer_map={r:{} for r in ROLES}; ids=set()
    for (r,s),(challenge,grade) in attempts.items():
        require(challenge['stage']==s and type(grade) is assessment.Grade
                and grade.role==r and grade.actor==cycle.ring.member(r) and grade.session==cycle.sessions[r]
                and grade.stage==s and grade.assessment_id==challenge['assessment_id']
                and grade.assessment_id not in ids)
        require(assessment.canonical(cycle.challenge(r,s,datetime.fromisoformat(challenge['issued_at'])))==assessment.canonical(challenge))
        ids.add(grade.assessment_id);answer_map[r][s]=answer_args(cycle,r,challenge,grade.answer_sha256)
    require(_index('sessions',extra['sessions'])=={cycle.sessions[r]:{'session_id':cycle.sessions[r],
            'agent_id':cycle.ring.member(r),'closed':True} for r in ROLES})
    require(_index('messages',extra['messages'])=={cycle.message_id(r):cycle.message(r) for r in LEARNERS})
    require(_index('acks',extra['acks'])=={cycle.message_id(r):{'message_id':cycle.message_id(r),
            'recipient':cycle.ring.member(r)} for r in LEARNERS})
    memory={}
    for r in ROLES:
        for a in [cycle.memory(),*(answer_map[r][s] for s in STAGES)]:
            row={'agent_id':cycle.ring.member(r),'key':a['key'],'version':1,'ref':a['value']}
            memory[(row['agent_id'],row['key'],1)]=row
    require(_index('memories',extra['memories'])==memory)
    found=_index('receipts',extra['receipts'])
    require(found==_index('receipts',receipts))
    from collections import Counter
    for r in ROLES:
        sid=cycle.sessions[r]; own=[q for q in receipts if q['session_id']==sid]
        expected=Counter((op,a.get('message_id',a.get('key',sid))) for op,a in steps(cycle,r,answer_map[r]))
        require(all(q['agent_id']==cycle.ring.member(r) and type(q['generation']) is int and q['generation']==2
                    and q['repeated'] is False for q in own))
        require(Counter((q['action'],q['subject']) for q in own)==expected)
    return {'status':'P2_TECHNICAL_CYCLE1_READBACK_MATCH','generation':2,**DELTA,'assessments':18,
            'receipt_set_digest':digest(sorted(receipts,key=lambda r:r['receipt_id'])),
            'retention_proven':False,'semantic_learning_proven':False,'plugins_proven':False,'global_homologation':False}
