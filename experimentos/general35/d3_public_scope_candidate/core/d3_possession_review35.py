"""Inactive G4 possession gate; no DB session, dispatch, or plugin grant.
Future protected host must pin this module, the exact actor CLI, a reviewed
scope.Plan and an independently authenticated own-run/lease. No launcher here.
"""
import hashlib,json,os,re,time
from uuid import UUID
from types import MappingProxyType
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DOMAIN='general35-g4-proposed-session-possession-v1'
ASSIGNMENTS=MappingProxyType({'forrageiras':('ibge_municipality_get',5104203),'engenharia':('ibge_municipality_get',5103601),'ciencias':('sidra_population_2022_get',5104807),'operacoes':('sidra_population_2022_get',5105200),'governanca':('ibge_municipality_get',5103908),'vigia':('sidra_population_2022_get',5107404),'conselho':('ibge_municipality_get',5107602)})
SCOPE_FIELDS=frozenset({'domain','role','actor','public','session','nonce','operation','municipality','run_id','attempt','code_sha256','plan_id','seal','manifest_sha256'})
FIELDS=SCOPE_FIELDS|{'uid','gid','pid','challenge_nonce','issued','expires'}

def need(ok):
    if not ok:raise PermissionError('G4_POSSESSION_REFUSED')
def pack(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def sha(v):return hashlib.sha256(pack(v)).hexdigest()
def hexpin(v,n):return type(v) is str and re.fullmatch('[0-9a-f]{%d}'%n,v) is not None and v!='0'*n
def uuid(v):
    try:return type(v) is str and str(UUID(v))==v and UUID(v).int!=0
    except (ValueError,TypeError):return False
def posint(v):return type(v) is int and 0<v<=2**31-1

def check_scope(frame,role):
    need(type(frame) is dict and set(frame)==SCOPE_FIELDS and type(role) is str and role in ASSIGNMENTS and frame['role']==role)
    operation,municipality=ASSIGNMENTS[role]
    need(frame['domain']==DOMAIN and type(frame['operation']) is str and frame['operation']==operation and type(frame['municipality']) is int and frame['municipality']==municipality)
    need(type(frame['actor']) is str and re.fullmatch('new35-[0-9a-f]{32}',frame['actor']) is not None and frame['actor']!='new35-'+'0'*32)
    need(uuid(frame['session']) and hexpin(frame['nonce'],32) and hexpin(frame['public'],64))
    need(type(frame['run_id']) is str and re.fullmatch('[1-9][0-9]{0,19}',frame['run_id']) is not None and type(frame['attempt']) is int and frame['attempt']==1)
    need(all(hexpin(frame[k],64) for k in ('code_sha256','plan_id','seal','manifest_sha256')))
    return pack(frame)

def check(frame,role,pin,now,expected_scope):
    need(type(frame) is dict and set(frame)==FIELDS and type(now) is int)
    wanted=check_scope(expected_scope,role)
    need(check_scope({k:frame[k] for k in SCOPE_FIELDS},role)==wanted)
    need(all(posint(frame[k]) for k in ('uid','gid','pid')) and hexpin(frame['challenge_nonce'],32))
    a,b=frame['issued'],frame['expires'];need(type(a) is int and type(b) is int and a<=now<b and 0<b-a<=60)
    need(hexpin(pin,64) and sha(frame)==pin)
    return pack(frame)

def prove(role,expected_scope,*,actor_cli):
    """One fixed-domain frame by the existing UID. No authorization from pipe.
    actor_cli and expected_scope must come from a separately pinned launcher;
    this callable alone is not native entrypoint authority.
    """
    check_scope(expected_scope,role)
    uid,gid=actor_cli.validate_user(role)
    actor,signer=actor_cli.local_signer(role)
    public=signer.public_key().public_bytes_raw().hex();pid=os.getpid()
    need((actor,public)==(expected_scope['actor'],expected_scope['public']) and all(posint(x) for x in (uid,gid,pid)))
    ready={'role':role,'actor':actor,'public':public,'uid':uid,'gid':gid,'pid':pid}
    actor_cli.emit(ready) # private protected pipe only
    payload=actor_cli.read_frame()
    need(type(payload) is dict and set(payload)=={'frame','frame_sha256'})
    frame,pin=payload['frame'],payload['frame_sha256']
    body=check(frame,role,pin,int(time.time()),expected_scope)
    need(all(type(frame[k]) is type(v) and frame[k]==v for k,v in ready.items()))
    signature=signer.sign(body).hex();need(hexpin(signature,128))
    actor_cli.emit({'frame_sha256':pin,'signature':signature})

def verify(frame,proof,*,role,pin,public,now,expected_scope,ready):
    body=check(frame,role,pin,now,expected_scope)
    need(type(ready) is dict and set(ready)=={'role','actor','public','uid','gid','pid'} and all(type(frame[k]) is type(v) and frame[k]==v for k,v in ready.items()))
    need(type(public) is bytes and len(public)==32 and public.hex()==frame['public'])
    need(type(proof) is dict and set(proof)=={'frame_sha256','signature'} and proof['frame_sha256']==pin and hexpin(proof['signature'],128))
    try:Ed25519PublicKey.from_public_bytes(public).verify(bytes.fromhex(proof['signature']),body)
    except Exception:raise PermissionError('G4_POSSESSION_REFUSED') from None
    return {'status':'G4_PROPOSED_SESSION_KEY_POSSESSION_ONLY','frame_sha256':pin,'proof_sha256':sha(proof),'session_opened':False,'dispatch_authorized':False,'writes':0,'provider_calls':0}

def verify_batch(items,*,now,observed=None):
    """Coordinator-side pure check; items must be built by a trusted host.
    Does not derive native authority from any caller-supplied fixture object.
    """
    need(type(items) is tuple and len(items)==7)
    need(all(type(x) is dict and set(x)=={'frame','proof','role','pin','public','expected_scope','ready'} for x in items))
    need(tuple(x['role'] for x in items)==tuple(ASSIGNMENTS))
    # Pure verifier: only the protected coordinator may supply its observed times.
    # Each proof is rechecked at its own observed timestamp, not with an enlarged TTL.
    if observed is None:observed=(now,)*7
    need(type(now) is int and type(observed) is tuple and len(observed)==7
         and all(type(t) is int and 0<=now-t<=900 for t in observed)
         and tuple(sorted(observed))==observed)
    receipts=[verify(**x,now=t) for x,t in zip(items,observed,strict=True)]
    for k in ('actor','public','session','nonce','uid','gid','pid','challenge_nonce'):
        need(len({x['frame'][k] for x in items})==7)
    for k in ('run_id','attempt','code_sha256','plan_id','seal','manifest_sha256'):
        need(len({x['frame'][k] for x in items})==1)
    need(len({r['frame_sha256'] for r in receipts})==7 and len({r['proof_sha256'] for r in receipts})==7)
    return {'status':'G4_PROPOSED_BINDINGS_ONLY','verified':7,'receipt_sha256':sha([[r['frame_sha256'],r['proof_sha256'],stamp] for r,stamp in zip(receipts,observed,strict=True)]),'session_opened':False,'dispatch_authorized':False,'writes':0,'provider_calls':0}
