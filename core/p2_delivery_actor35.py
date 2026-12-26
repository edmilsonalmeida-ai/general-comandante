"""P2 exercise actor-side inert packet builder (NO signing or host truth imports).
The trusted existing re-opened actor endpoint must supply authenticated session,
role,actor,cycle_id; sign only returned fixed put_memory args via its signer.
Keep host-only lesson/rubric and readback outside the actor implementation.
"""
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID
import re,json
from core.p2_solver35 import solve,canonical,LESSON_PIN

def require(ok):
    if not ok: raise PermissionError('P2_ACTOR_REFUSED')

def digest(v):
    return sha256(json.dumps(v,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')).hexdigest()

@dataclass(frozen=True)
class LocalScope:
    cycle_id:str
    role:str
    actor:str
    session:str

def make_answer(scope,challenge,source_raw):
    """Only local, previously authenticated scope; unsigned packet is NOT a receipt."""
    require(type(scope) is LocalScope and re.fullmatch('[0-9a-f]{64}',scope.cycle_id)
            and type(scope.session) is str and str(UUID(scope.session))==scope.session
            and type(scope.actor) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}',scope.actor))
    require(type(challenge) is dict and challenge['role']==scope.role
            and challenge['stage'] in ('comprehension','practice')
            and challenge['nonce']==digest(['p2-assessment',scope.cycle_id,scope.role,
                                  scope.actor,scope.session,challenge['stage']])[:32])
    require(type(source_raw) is bytes and 0<len(source_raw)<=4096 and sha256(source_raw).hexdigest()==LESSON_PIN)
    source=json.loads(source_raw);require(canonical(source)==source_raw)
    raw=canonical(solve(challenge,source))
    envelope={'cycle':scope.cycle_id,'role':scope.role,'actor':scope.actor,'session':scope.session,
              'assessment_id':challenge['assessment_id'],'answer_sha256':sha256(raw).hexdigest()}
    args={'key':'p2.answer.'+challenge['assessment_id'],'version':1,'value':'sha256:'+digest(envelope)}
    return raw,args
