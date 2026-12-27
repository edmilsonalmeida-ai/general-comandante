"""Pure D2 recovery admission verifier, inactive. No I/O, replay or mutation.
The protected operator must supply authoritative read-only PG and original
journal evidence under a real exclusive lease. Not a recovery executor.
"""
from hashlib import sha256
from datetime import datetime
from dataclasses import dataclass
from core import p2_delivery35 as p, p2_journal35 as j, p2_retention35 as r, p2_retention_journal35 as d
from core.colony_content_resolver35 import ContentScope
from core.colony_postgres_broker import Broker, canonical
from core.micelio_ledger import token
from core.ring9_runtime import require, digest, ROLES
import json,re

HEX=re.compile('[a-f0-9]{64}')
D2_CHAIN='aadb8cb32cff5194ff7b1ee35d637dc89dcd69543a1a7e545470709c52c6c1a1'
D2_FILE='433fd6707e990467a4c8a91338afbff29708c9c516e3ece7df5c317c86683b23'
D2_ID='07d8a654ae8e31fac1d0e3daa9fa2826aa5cc9f67406076272eeac600397ee56'

def legacy_pin(row):
    return digest(['general35-opaque-legacy-reference',row])

def validate_rows(rows,key,reference,opaque_allowlist):
    """Validate the full authenticated response; only resolve exact D1 target.
    Opaque non-target refs must match separately attested GEN1 row digests.
    No raw legacy value escapes this function; no filtering of authenticated data.
    """
    require(type(rows) is list and len(rows)<=64 and type(opaque_allowlist) is frozenset
            and all(type(v) is str and HEX.fullmatch(v) for v in opaque_allowlist)
            and type(key) is str and re.fullmatch('p2[.]lesson[.][a-f0-9]{64}',key)
            and reference==p.LESSON_REF)
    seen=set();found=0;opaque=set()
    for row in rows:
        require(type(row) is list and len(row)==3 and type(row[0]) is str and row[0] not in seen
                and type(row[1]) is int and 0<row[1]<=2**63-1 and type(row[2]) is dict
                and set(row[2])=={'ref'} and type(row[2]['ref']) is str)
        try: token(row[0]);token(row[2]['ref'])
        except (TypeError,ValueError):raise PermissionError('D2_INVALID_MEMORY_TOKEN') from None
        seen.add(row[0])
        if row[0]==key:
            require(row==[key,1,{'ref':reference}]);found+=1
        elif not re.fullmatch('sha256:[a-f0-9]{64}',row[2]['ref']):
            pin=legacy_pin(row);require(pin in opaque_allowlist and pin not in opaque);opaque.add(pin)
    require(found==1 and opaque==opaque_allowlist)
    return len(opaque)

def verify_read(cycle,role,q,result,opaque_allowlist):
    """Validate exact pending read receipt; never dispatch or resolve content."""
    p._scope(cycle,role,q,'read_memory',{})
    require(type(result) is dict and set(result)=={'receipt','data','result_text'})
    rec=result['receipt'];Broker._check_receipt(rec,cycle.ring.member(role),2)
    raw=result['result_text']
    require(type(raw) is str and 0<len(raw.encode())<=16384 and
            sha256(raw.encode()).hexdigest()==rec['result_sha256'] and
            canonical(json.loads(raw))==canonical(result['data']) and
            rec['request_sha256']==q['request_sha256'] and rec['session_id']==cycle.sessions[role]
            and rec['action']=='read_memory' and rec['subject']==cycle.sessions[role] and rec['repeated'] is False)
    ts=p.assessment.utc(datetime.fromisoformat(rec['recorded_at']))
    require(q['issued']<=int(ts.timestamp())<q['expires'] and ts>=r.NOT_BEFORE)
    key=cycle.prior.cycle.memory()['key']
    opaque=validate_rows(result['data'],key,p.LESSON_REF,opaque_allowlist)
    return ContentScope(cycle.ring.member(role),cycle.sessions[role],2,'read_memory',key,p.LESSON_REF),opaque

def reconcile(cycle,original,identity_digest,file_digest,pg_after,pg_read,pg_nonce,opaque_allowlist):
    """Admit only the actual stopped state to a future append-only continuation.
    Full private PG snapshot and exact PG read result/nonce must be independently
    obtained by trusted native caller. No operational authority returned.
    """
    require(type(cycle) is r.Retention and identity_digest==D2_ID and file_digest==D2_FILE
            and cycle.prior.chain==r.D1_CHAIN and cycle.prior.receipt_set==r.D1_RECEIPTS
            and type(opaque_allowlist) is frozenset and len(opaque_allowlist)==2)
    m,_,state,chain,issues,rows,pending,summary=original
    require(state=='ACTIVE' and chain==D2_CHAIN and type(issues) is dict and not issues
            and type(rows) is list and len(rows)==2 and pending is True and summary is None)
    require(type(m) is dict and set(m)=={'plan','before','identity'} and
            sha256(j.pack(m['identity'])).hexdigest()==identity_digest and
            j.pack(m['plan'])==j.pack(d.plan(cycle)) and j.pack(m['before'])==j.pack(cycle.prior.baseline))
    role=ROLES[0];sid=cycle.sessions[role];actor=cycle.ring.member(role)
    opened,open_result=rows[0];read,unsettled=rows[1]
    for ordinal,action,claim in ((0,'open',opened),(1,'read_memory',read)):
        require(type(claim) is dict and set(claim)=={'ordinal','role','parameter','challenge','answer','source'}
                and claim['ordinal']==ordinal and claim['role']==role
                and claim['challenge'] is None and claim['answer'] is None and claim['source'] is None)
        p._scope(cycle,role,claim['parameter'],action,{})
    require(unsettled is None and open_result is not None and type(pg_nonce) is str
            and pg_nonce==read['parameter']['nonce'])
    p._result(cycle,role,opened['parameter'],open_result)
    stamp=p.assessment.utc(datetime.fromisoformat(open_result['receipt']['recorded_at']))
    require(opened['parameter']['issued']<=int(stamp.timestamp())<opened['parameter']['expires'] and stamp>=r.NOT_BEFORE)
    _,opaque=verify_read(cycle,role,read['parameter'],pg_read,opaque_allowlist)
    readstamp=p.assessment.utc(datetime.fromisoformat(pg_read['receipt']['recorded_at']))
    require(stamp<=readstamp and opened['parameter']['nonce']!=read['parameter']['nonce'])
    before=cycle.prior.baseline
    require(type(before) is dict and set(before)=={'seal','old_receipt_count','old_receipt_digest',*p.BASE}
            and before['seal']==cycle.ring.seal and before['old_receipt_count']==77
            and before['old_receipt_digest']==p.OLD_RECEIPT_PIN
            and {k:len(before[k]) for k in p.BASE}=={'sessions':36,'receipts':231,'messages':26,'acks':26,'memories':36}
            and all(row['closed'] is True for row in before['sessions']))
    require(type(pg_after) is dict and pg_after.keys()==before.keys()
            and all(pg_after[k]==before[k] for k in ('seal','old_receipt_count','old_receipt_digest')))
    added={}
    for k in p.BASE:
        old,new=p._index(k,before[k]),p._index(k,pg_after[k])
        require(all(i in new and canonical(new[i])==canonical(v) for i,v in old.items()))
        added[k]=[v for i,v in new.items() if i not in old]
    require({k:len(v) for k,v in added.items()}=={'sessions':1,'receipts':2,'messages':0,'acks':0,'memories':0})
    require(added['sessions']==[{'session_id':sid,'agent_id':actor,'closed':False}])
    p._same_index(p._index('receipts',added['receipts']),p._index('receipts',[open_result['receipt'],pg_read['receipt']]))
    require(open_result['receipt']['receipt_id']!=pg_read['receipt']['receipt_id'])
    return {'status':'D2_PENDING_READ_EXACT_MATCH','original_chain':chain,'file_sha256':file_digest,
            'file_identity_sha256':identity_digest,'prior_receipts':231,'matched_committed_receipts':2,
            'remaining_effects':34,'opaque_legacy_unresolved':opaque,'original_retained':True,
            'pending_receipt_set_sha256':digest(sorted(added['receipts'],key=lambda q:q['receipt_id'])),
            'recovery_authorized':False,'writes':0,'provider_calls':0}
