"""Inactive P2 GEN2 actor endpoint. Only externally admitted local sessions.
No host truth/rubric, key access, network, retries or provider calls.
"""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from uuid import UUID, uuid5
import json,re
from core.ring9_runtime import Ring, ROLES, require, digest, recv_frame, send_frame
from core.colony_postgres_broker import Broker, canonical, sign
from core.p2_delivery_actor35 import LocalScope, make_answer
from core.p2_solver35 import LESSON_PIN, canonical as source_canonical

BASE_RECEIPTS='de646302d4e09a7b2fe450ad550cc8fe7c1d9de7e0934e7efa82bb17e148e0b5'
NAMESPACE=UUID('54a25159-a9b9-4769-a455-1c9cc5c9580c')
LEARNERS=tuple(r for r in ROLES if r!='micelio')
STAGES=('comprehension','practice')
REF='sha256:'+LESSON_PIN

def uuid(s):
    require(type(s) is str and str(UUID(s))==s)
    return s

def scope(config,role,actor,sid):
    require(type(config) is dict and config.keys()=={'seal','actors','nonce','sessions'}
            and role in ROLES and type(config['sessions']) is dict
            and config['sessions'].keys()==set(ROLES)
            and len({uuid(v) for v in config['sessions'].values()})==9
            and type(config['nonce']) is str and re.fullmatch('[0-9a-f]{32}',config['nonce']))
    ring=Ring(config['seal'],config['actors'])
    require(ring.member(role)==actor and config['sessions'][role]==uuid(sid))
    cycle=digest(['p2-cycle1',ring.seal,BASE_RECEIPTS,LESSON_PIN,config['nonce'],
                 [(r,ring.member(r),config['sessions'][r]) for r in ROLES]])
    return ring, LocalScope(cycle,role,actor,sid)

def message_id(cycle,role):
    require(role in LEARNERS)
    return str(uuid5(NAMESPACE,cycle+':'+role))

def check_result(signed,scope,result):
    require(type(result) is dict and result.keys()=={'receipt','data','result_text'})
    r=result['receipt']; f=signed['frame']; args=f['args']; op=f['action']
    Broker._check_receipt(r,scope.actor,2)
    raw=result['result_text']
    require(type(raw) is str and len(raw.encode())<=16384
            and sha256(raw.encode()).hexdigest()==r['result_sha256']
            and canonical(json.loads(raw))==canonical(result['data'])
            and r['session_id']==scope.session and r['action']==op
            and r['subject']==args.get('message_id',args.get('key',scope.session))
            and r['request_sha256']==digest(f) and r['repeated'] is False)
    moment=datetime.fromisoformat(r['recorded_at'])
    require(f['issued']<=int(moment.timestamp())<f['expires'])
    data=result['data']
    if op in ('open','close'):require(data==scope.session)
    elif op in ('send','ack'):require(data==args['message_id'])
    elif op=='put_memory':require(canonical(data)==canonical({'key':args['key'],'version':1}))
    elif op=='read_messages':require(type(data) is list and len(data)<=64)
    else:require(False)
    return data,moment

def check_delivery(ring,scope,rows):
    target=message_id(scope.cycle_id,scope.role)
    expected={'message_id':target,'sender':ring.member('micelio'),'recipient':scope.actor,
              'reply_to':None,'payload':{'ref':REF},'acknowledged':False}
    ids=set()
    for row in rows:
        require(type(row) is dict and row.keys()==set(expected) and type(row['acknowledged']) is bool
                and row['sender']!=row['recipient'] and scope.actor in (row['sender'],row['recipient'])
                and row['sender'] in ring.actors.values() and row['recipient'] in ring.actors.values()
                and type(row['payload']) is dict and row['payload'].keys()=={'ref'}
                and type(row['payload']['ref']) is str and re.fullmatch('sha256:[a-f0-9]{64}',row['payload']['ref']))
        mid=uuid(row['message_id']);require(mid not in ids);ids.add(mid)
        if row['reply_to'] is not None:uuid(row['reply_to'])
    require([r for r in rows if r['message_id']==target]==[expected])

def check_challenge(challenge,scope,stage,last,now):
    require(type(challenge) is dict and challenge.get('stage')==stage and challenge.get('role')==scope.role)
    stamp=datetime.fromisoformat(challenge['issued_at'])
    require(stamp.tzinfo is not None and last<=stamp<=now and now-stamp<=timedelta(minutes=15))
    index=ROLES.index(scope.role); slot=STAGES.index(stage)
    expected={'benchmark_hypothetical_people':100000+1000*(9*slot+index),
              'calculation':'benchmark_minus_census_population',
              'required':['municipality','year','unit','table','variable','difference_people','scope']}
    require(canonical(challenge['question'])==canonical(expected))

def serve(config,approved_role,approved_actor,approved_session,signer,receive,send,*,now=lambda:datetime.now(timezone.utc)):
    ring,s=scope(config,approved_role,approved_actor,approved_session)
    command=recv_frame(receive)
    require(command=={'mode':'P2_CYCLE1','cycle':s.cycle_id,'role':s.role,'actor':s.actor,'session':s.session})
    last=None
    def execute(op,args,answer=None):
        nonlocal last
        req=sign(signer,ring.seal,s.actor,s.session,op,args)
        packet={'request':req}
        if answer is not None:packet['answer_hex']=answer.hex()
        send_frame(send,packet)
        data,stamp=check_result(req,s,recv_frame(receive))
        require(last is None or stamp>=last);last=stamp
        return data
    lesson={'key':'p2.lesson.'+s.cycle_id,'version':1,'value':REF}
    execute('open',{})
    if s.role!='micelio':
        check_delivery(ring,s,execute('read_messages',{}))
    message=recv_frame(receive)
    require(type(message) is dict and message.keys()=={'source_hex'}
            and type(message['source_hex']) is str and re.fullmatch('[0-9a-f]{2,8192}',message['source_hex']))
    source=bytes.fromhex(message['source_hex'])
    require(sha256(source).hexdigest()==LESSON_PIN and source_canonical(json.loads(source))==source)
    if s.role!='micelio':execute('ack',{'message_id':message_id(s.cycle_id,s.role)})
    execute('put_memory',lesson)
    if s.role=='micelio':
        for role in LEARNERS:
            execute('send',{'peer':ring.member(role),'message_id':message_id(s.cycle_id,role),'value':REF})
    used=set()
    for stage in STAGES:
        message=recv_frame(receive)
        require(type(message) is dict and message.keys()=={'challenge'})
        challenge=message['challenge']
        check_challenge(challenge,s,stage,last,now())
        raw,args=make_answer(s,challenge,source)
        require(challenge['assessment_id'] not in used)
        used.add(challenge['assessment_id'])
        execute('put_memory',args,raw)
    execute('close',{})
    send_frame(send,{'state':'P2_CYCLE1_ACTOR_OK'})
