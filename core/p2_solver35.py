"""Actor-side technical exercise. No source values or expected answers embedded.
Only the historical lesson content digest is pinned. The protected host must
supply the actual delivered or recovered document and an authenticated challenge.
Never use this pure solver as evidence of authenticated execution or learning.
"""
from hashlib import sha256
import json
from datetime import datetime, timezone

LESSON_PIN = 'b7f76cd883f7a2100cf9e50099b20e02308a6eaa3fe5ce7108867879726e3ac0'
KEYS = {'schema','lesson','version','role','stage','nonce','issued_at',
        'source_digest','question','assessment_id'}
FIELDS = ('municipality','year','unit','table','variable','scope')

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

def require(ok):
    if not ok: raise ValueError('P2_SOLVER_REFUSED')

def solve(challenge, source):
    require(type(source) is dict and sha256(canonical(source)).hexdigest()==LESSON_PIN)
    require(type(challenge) is dict and challenge.keys()==KEYS
            and challenge['source_digest']==LESSON_PIN
            and challenge['schema']=='general35.assessment.v1'
            and challenge['lesson']=='general35.ibge-sidra.censo2022.public'
            and type(challenge['version']) is int and challenge['version']==1)
    require(challenge['assessment_id']=='p2.'+sha256(canonical({
        k:v for k,v in challenge.items() if k!='assessment_id'})).hexdigest())
    stamp = datetime.fromisoformat(challenge['issued_at'])
    require(stamp.utcoffset() is not None and stamp.astimezone(timezone.utc).isoformat()==challenge['issued_at'])
    q=challenge['question']
    require(type(q) is dict and q.keys()=={'benchmark_hypothetical_people','calculation','required'}
            and q['calculation']=='benchmark_minus_census_population'
            and type(q['benchmark_hypothetical_people']) is int and 0<q['benchmark_hypothetical_people']<=1_000_000)
    require(type(source.get('population')) is int and source['population']>0)
    result={k:source[k] for k in FIELDS}
    result['difference_people']=q['benchmark_hypothetical_people']-source['population']
    return result
