"""D2 actor endpoint; no host rubric, prior answers, source lookup or provider.
Only own signed read_memory followed by recovered bytes and new challenge.
"""
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from uuid import UUID
import json,re
from core.ring9_runtime import Ring,ROLES,require,digest,recv_frame,send_frame
from core.colony_postgres_broker import Broker,canonical,sign
from core.p2_solver35 import LESSON_PIN,solve,canonical as source_canonical

D1_CHAIN='09e5ab66219a1ce1fefc35bddb834793d354a599ab873066f130d177465e80ea'
D1_RECEIPTS='f093b4d606d69bfc39b9b6be1dcf81e1bb5fa70c7c06337e5a07276a2fa8940b'
NOT_BEFORE=datetime(2026,12,27,1,26,42,tzinfo=timezone.utc)
REF='sha256:'+LESSON_PIN
def uid(value):
    require(type(value) is str and str(UUID(value))==value);return value
def scope(config,role,actor,session):
    require(type(config) is dict and config.keys()=={'seal','actors','d1_cycle','d1_chain','d1_receipts','nonce','sessions'}
            and role in ROLES and type(config['d1_cycle']) is str and re.fullmatch('[a-f0-9]{64}',config['d1_cycle'])
            and config['d1_chain']==D1_CHAIN and config['d1_receipts']==D1_RECEIPTS
            and type(config['nonce']) is str and re.fullmatch('[a-f0-9]{32}',config['nonce'])
            and type(config['sessions']) is dict and config['sessions'].keys()==set(ROLES)
            and len({uid(v) for v in config['sessions'].values()})==9)
    ring=Ring(config['seal'],config['actors'])
    require(ring.member(role)==actor and config['sessions'][role]==uid(session))
    cycle=digest(['p2-retention-d2',config['d1_cycle'],D1_CHAIN,D1_RECEIPTS,config['nonce'],
                  [(r,ring.member(r),config['sessions'][r]) for r in ROLES]])
    return ring,cycle
def check_result(signed,actor,session,result):
    require(type(result) is dict and result.keys()=={'receipt','data','result_text'})
    r=result['receipt'];f=signed['frame'];args=f['args'];op=f['action']
    Broker._check_receipt(r,actor,2)
    raw=result['result_text']
    require(type(raw) is str and len(raw.encode())<=16384
            and sha256(raw.encode()).hexdigest()==r['result_sha256']
            and canonical(json.loads(raw))==canonical(result['data'])
            and r['session_id']==session and r['action']==op
            and r['subject']==args.get('key',session)
            and r['request_sha256']==digest(f) and r['repeated'] is False)
    stamp=datetime.fromisoformat(r['recorded_at'])
    require(stamp.utcoffset() is not None and stamp>=NOT_BEFORE
            and f['issued']<=int(stamp.timestamp())<f['expires'])
    data=result['data']
    if op in ('open','close'):require(data==session)
    elif op=='put_memory':require(canonical(data)==canonical({'key':args['key'],'version':1}))
    elif op=='read_memory':require(type(data) is list and len(data)<=64)
    else:require(False)
    return data,stamp
def check_own_memory(d1cycle,rows):
    key='p2.lesson.'+d1cycle;seen=set()
    for row in rows:
        require(type(row) is list and len(row)==3 and type(row[0]) is str and 0<len(row[0])<=256
                and row[0] not in seen and type(row[1]) is int and row[1]>0
                and type(row[2]) is dict and row[2].keys()=={'ref'} and type(row[2]['ref']) is str
                and re.fullmatch('sha256:[a-f0-9]{64}',row[2]['ref']))
        seen.add(row[0])
    require([x for x in rows if x[0]==key]==[[key,1,{'ref':REF}]])
def make_retention_answer(cycle,role,actor,session,challenge,source_raw,last,now):
    require(type(challenge) is dict and challenge.get('stage')=='retention' and challenge.get('role')==role)
    require(challenge['nonce']==digest(['p2-retention-d2',cycle,role,session])[:32])
    stamp=datetime.fromisoformat(challenge['issued_at'])
    require(stamp.utcoffset() is not None and NOT_BEFORE<=last<=stamp<=now and now-stamp<=timedelta(minutes=15))
    require(challenge['question']=={'benchmark_hypothetical_people':100000+1000*(18+ROLES.index(role)),
             'calculation':'benchmark_minus_census_population',
             'required':['municipality','year','unit','table','variable','difference_people','scope']})
    require(type(source_raw) is bytes and 0<len(source_raw)<=4096 and sha256(source_raw).hexdigest()==LESSON_PIN)
    source=json.loads(source_raw);require(source_canonical(source)==source_raw)
    answer=source_canonical(solve(challenge,source))
    envelope={'cycle':cycle,'role':role,'actor':actor,'session':session,
              'assessment_id':challenge['assessment_id'],'answer_sha256':sha256(answer).hexdigest()}
    return answer,{'key':'p2.answer.'+challenge['assessment_id'],'version':1,'value':'sha256:'+digest(envelope)}
def serve(config,role,actor,session,signer,receive,send,*,now=lambda:datetime.now(timezone.utc)):
    ring,cycle=scope(config,role,actor,session)
    require(recv_frame(receive)=={'mode':'P2_D2_RETENTION','cycle':cycle,'role':role,'actor':actor,'session':session})
    last=None
    def execute(op,args,answer=None):
        nonlocal last
        req=sign(signer,ring.seal,actor,session,op,args);packet={'request':req}
        if answer is not None:packet['answer_hex']=answer.hex()
        send_frame(send,packet)
        data,stamp=check_result(req,actor,session,recv_frame(receive))
        require(last is None or stamp>=last);last=stamp
        return data
    execute('open',{})
    check_own_memory(config['d1_cycle'],execute('read_memory',{}))
    packet=recv_frame(receive)
    require(type(packet) is dict and packet.keys()=={'source_hex','challenge'}
            and type(packet['source_hex']) is str and re.fullmatch('[a-f0-9]{2,8192}',packet['source_hex'])
            and len(packet['source_hex'])%2==0)
    answer,args=make_retention_answer(cycle,role,actor,session,packet['challenge'],bytes.fromhex(packet['source_hex']),last,now())
    execute('put_memory',args,answer);execute('close',{})
    send_frame(send,{'state':'P2_D2_ACTOR_OK'})
