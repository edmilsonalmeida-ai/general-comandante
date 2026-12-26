"""GENERAL #35 offline, deterministic assessment candidate, not a receipt issuer.

Only a trusted caller may supply the authenticated (role, actor, session), UTC
clock, accepted prior stages and used IDs; reserve/consume the challenge in its
own durable transaction. This module does not authenticate, sign, launch, write
a ledger or call a provider; a successful grade is not a Micélio receipt or a
claim of semantic learning, external plugin execution or global L4.
"""
from dataclasses import dataclass
from types import MappingProxyType
from datetime import datetime, timezone, timedelta
import hashlib, json, re
from core.micelio_ledger import STAGES, token

ROLES = ('general','micelio','forrageiras','engenharia','ciencias','operacoes','governanca','vigia','conselho')
LESSON = 'general35.ibge-sidra.censo2022.public'
VERSION = 1
STAGE_ORDER = STAGES[1:4]
DELAY = timedelta(hours=1)
NONCE = re.compile(r'[0-9a-f]{32}\Z')
_PIN = MappingProxyType({
    'municipality':5107040,'name':'Primavera do Leste','uf':'MT',
    'year':2022,'population':85146,'unit':'Pessoas','table':4714,'variable':93,
    'ibge':'https://servicodados.ibge.gov.br/api/v1/localidades/municipios/5107040',
    'sidra':'https://apisidra.ibge.gov.br/values/t/4714/n6/5107040/v/93/p/2022',
    'proof':'https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8096383065',
    'source_commit':'c8c57660c6007e7c648a525c64283dff8c8ebae8',
    'source_run':51966793192,'source_job':160672306450,
    'prior_receipt_set':'208888dafe9845e19fb4a2b3a1028169fd8a36b2789a64e47bc7ba2ab1e2d6ee',
    'recovery':'https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8096580363',
    'recovery_receipt_set':'004be45e16664c1fe9588a067aa81f94cfb2351b737daeb3150c1af3c322cbac',
    'comparison_ref_ibge':'sha256:536f2429797b02bf57cd4e70432285761b99f9630eba99c6d4a2d5d1dccda6af',
    'comparison_ref_sidra':'sha256:ce195aed62e15f2e2f67776cc95679701740d5f1ae84246141772e8627f2493b',
    'raw_sha256_ibge':'20ac60bdf74600dc6a07f1f3f4e714f4fdae3bf0882423b4b2591d41d99eaf45',
    'raw_sha256_sidra':'0939d44ae5e2338322aaa72b7f686939494302eae85a8924b809fc97cb76657e',
    'scope':'CENSO_2022_HISTORICAL_NOT_CURRENT_ESTIMATE',
})

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')

def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def require(ok):
    if not ok: raise ValueError('P2_ASSESSMENT_REFUSED')

def utc(value):
    require(isinstance(value,datetime) and value.utcoffset() is not None)
    return value.astimezone(timezone.utc)

def lesson():
    # Use a fresh copy; pins are published evidence, not a new source retrieval.
    return dict(_PIN)

def check_lesson(value):
    require(type(value) is dict and canonical(value)==canonical(lesson()))

def assignment(role, stage):
    require(role in ROLES and stage in STAGE_ORDER)
    i = ROLES.index(role)
    s = STAGE_ORDER.index(stage)
    # Same reproducible curriculum, different hypothetical scenario per role/stage.
    # These are NOT new demographic facts or official projections.
    b = 100000 if (i,s)==(0,0) else 100000+1000*(9*s+i)
    return {'benchmark_hypothetical_people':b, 'calculation':'benchmark_minus_census_population',
            'required':['municipality','year','unit','table','variable','difference_people','scope']}

def make_challenge(role, stage, nonce, issued_at):
    issued_at = utc(issued_at)
    require(type(nonce) is str and NONCE.fullmatch(nonce))
    body = {'schema':'general35.assessment.v1','lesson':LESSON,'version':VERSION,
            'role':role,'stage':stage,'nonce':nonce,'issued_at':issued_at.isoformat(),
            'source_digest':digest(lesson()),'question':assignment(role,stage)}
    return {**body,'assessment_id':'p2.'+digest(body)}

@dataclass(frozen=True)
class Grade:
    # A pure grade/checkpoint, never a signed event or an authorization.
    role: str
    actor: str
    session: str
    stage: str
    assessment_id: str
    accepted_at: datetime
    answer_sha256: str

def verify_answer(challenge, answer, source, *, role, actor, session, now,
           prior, used_ids):
    """All prior/used IDs and actor/session metadata MUST come from trusted state.
    A host must atomically bind its prospective assignment and consume ID
    against its authenticated registry; do not trust state submitted by actor.
    """
    check_lesson(source)
    token(actor); token(session)
    now = utc(now)
    require(type(challenge) is dict and challenge.get('role')==role and role in ROLES)
    try:
        created = utc(datetime.fromisoformat(challenge['issued_at']))
        expected_challenge = make_challenge(role,challenge['stage'],challenge['nonce'],created)
    except (KeyError,TypeError,ValueError,OverflowError):
        raise ValueError('P2_ASSESSMENT_REFUSED') from None
    require(canonical(challenge)==canonical(expected_challenge) and created<=now
            and now-created<=timedelta(minutes=15))
    cid=challenge['assessment_id']; stage=challenge['stage']
    require(type(used_ids) is frozenset and cid not in used_ids)
    require(type(prior) is tuple and len(prior)==STAGE_ORDER.index(stage))
    require(all(type(g) is Grade and g.role==role and g.actor==actor
                and g.stage==STAGE_ORDER[i] and g.assessment_id in used_ids
                and utc(g.accepted_at)<=created for i,g in enumerate(prior)))
    require(len({g.assessment_id for g in prior})==len(prior))
    if prior:
        require(now>=utc(prior[-1].accepted_at))
    if stage=='retention':
        require(created-utc(prior[0].accepted_at)>=DELAY
                and session not in {g.session for g in prior}
                and cid not in {g.assessment_id for g in prior})
    facts=lesson()
    expected={'municipality':facts['municipality'],'year':facts['year'],
              'unit':facts['unit'],'table':facts['table'],'variable':facts['variable'],
              'difference_people':challenge['question']['benchmark_hypothetical_people']-facts['population'],
              'scope':facts['scope']}
    require(type(answer) is dict and canonical(answer)==canonical(expected))
    return Grade(role,actor,session,stage,cid,now,digest(answer))
