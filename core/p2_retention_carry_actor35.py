"""One-shot D2 carry actor. No broker replay or generic signing endpoint.
First role proves its existing key against a fixed non-broker domain, then
only signs put_memory and close. Other roles execute four normal operations.
No host rubric, source lookup, provider or receipt-generation authority.
"""
from datetime import datetime,timezone
from hashlib import sha256
import re
from core import p2_retention_actor35 as old,p2_retention_rows35 as rows
from core.ring9_runtime import ROLES,require,digest,recv_frame,send_frame
from core.colony_postgres_broker import DOMAIN,MAX_TTL,NONCE,canonical,sign

CARRY_DOMAIN='general35-d2-carry-signer-v1'
HEX=re.compile('[a-f0-9]{64}')
PINS={'plan_sha256','request_sha256','result_sha256','receipt_id'}
FRAME={'domain','seal','actor','session','action','args','issued','expires','nonce'}

def hex64(x):return type(x) is str and HEX.fullmatch(x) is not None

def scope(config,role,actor,session):
    require(type(config) is dict and config.keys()=={'retention','carry','legacy'})
    base=config['retention'];ring,cycle=old.scope(base,role,actor,session)
    carry=config['carry'];legacy=config['legacy']
    fields=PINS if role==ROLES[0] else {'plan_sha256'}
    require(type(carry) is dict and carry.keys()==fields and all(hex64(carry[k]) for k in fields-{'receipt_id'}))
    if role==ROLES[0]:require(old.uid(carry['receipt_id'])==carry['receipt_id'])
    require(type(legacy) is list and len(legacy)<=63 and all(hex64(x) for x in legacy)
            and legacy==sorted(set(legacy)) and (role!=ROLES[0] or len(legacy)==2))
    return ring,cycle,frozenset(legacy)

def validate_carry(config,role,actor,session,packet,*,now):
    ring,cycle,legacy=scope(config,role,actor,session)
    require(role==ROLES[0] and type(packet) is dict and packet.keys()=={'mode','challenge','frame','result'}
            and packet['mode']=='P2_D2_CARRY_SIGNER')
    ch=packet['challenge'];f=packet['frame'];result=packet['result'];pins=config['carry']
    require(type(ch) is dict and hex64(ch.get('nonce')))
    expected={'domain':CARRY_DOMAIN,'cycle':cycle,'role':role,'actor':actor,'session':session,
              'nonce':ch['nonce'],**pins}
    require(canonical(ch)==canonical(expected))
    require(type(f) is dict and f.keys()==FRAME and f['domain']==DOMAIN and f['seal']==ring.seal
            and f['actor']==actor and f['session']==session and f['action']=='read_memory' and f['args']=={}
            and type(f['issued']) is int and type(f['expires']) is int and 0<f['expires']-f['issued']<=MAX_TTL
            and type(f['nonce']) is str and NONCE.fullmatch(f['nonce'])
            and digest(f)==pins['request_sha256'])
    data,stamp=old.check_result({'frame':f},actor,session,result)
    require(result['receipt']['receipt_id']==pins['receipt_id']
            and result['receipt']['result_sha256']==pins['result_sha256']
            and stamp<=now and now.utcoffset() is not None)
    require(rows.validate_rows(data,'p2.lesson.'+config['retention']['d1_cycle'],old.REF,legacy)==2)
    return expected,stamp

def serve(config,role,actor,session,signer,receive,send,*,now=lambda:datetime.now(timezone.utc)):
    ring,cycle,legacy=scope(config,role,actor,session)
    mode=recv_frame(receive);last=None
    def execute(op,args,answer=None):
        nonlocal last
        req=sign(signer,ring.seal,actor,session,op,args);packet={'request':req}
        if answer is not None:packet['answer_hex']=answer.hex()
        send_frame(send,packet)
        data,stamp=old.check_result(req,actor,session,recv_frame(receive))
        require(last is None or stamp>=last);last=stamp
        return data
    if role==ROLES[0]:
        challenge,last=validate_carry(config,role,actor,session,mode,now=now())
        # This exact, non-broker challenge alone is eligible for possession.
        # The historical broker frame is only hashed/validated, never signed.
        proof=signer.sign(canonical(challenge)).hex()
        require(re.fullmatch('[a-f0-9]{128}',proof))
        send_frame(send,{'possession':{'challenge':challenge,'signature':proof}})
    else:
        require(mode=={'mode':'P2_D2_RETENTION','cycle':cycle,'role':role,'actor':actor,'session':session})
        execute('open',{})
        rows.validate_rows(execute('read_memory',{}),'p2.lesson.'+config['retention']['d1_cycle'],old.REF,legacy)
    packet=recv_frame(receive)
    require(type(packet) is dict and packet.keys()=={'source_hex','challenge'}
            and type(packet['source_hex']) is str and re.fullmatch('[a-f0-9]{2,8192}',packet['source_hex'])
            and len(packet['source_hex'])%2==0)
    answer,args=old.make_retention_answer(cycle,role,actor,session,packet['challenge'],bytes.fromhex(packet['source_hex']),last,now())
    execute('put_memory',args,answer);execute('close',{})
    send_frame(send,{'state':'P2_D2_ACTOR_OK'})
