"""Inactive candidate one fixed public read after native durable admission.
Only a separately approved protected launcher may establish real authority.
"""
from dataclasses import asdict
from datetime import datetime,timezone
from hashlib import sha256
import time
from core import d3_public_scope35 as scope,d3_public_actor35 as actor,d3_native_admission_review35 as admission,p2_d3_carry_anchor35 as anchor
from core.colony_postgres_broker import Broker,canonical,SETUP,DISPATCH
from core.p2_coordinator35 import stable_snapshot
from core.ring9_host_readback import HostReadback
from core.ring9_runtime import require,recv_frame,send_frame
from general_executor import connectors_ibge44 as ibge
from general_executor.public_get44 import Capability,GetSpec
from core import d3_pilot_public_get35 as public
from core.d3_pilot_journal35 import PilotJournal
ROLES=("engenharia","ciencias","operacoes","governanca","vigia","conselho")
def exact_request(broker,plan,req,phase,args,role):
    require(role in ROLES);t=plan.task(role);OP,CODE=scope.ASSIGNMENTS[role];q=broker.prepare(req);now=int(time.time())
    require(type(q) is dict and (t.operation,t.municipality)==(OP,CODE) and type(t.municipality) is int
            and q['generation']==2 and q['seal']==plan.seal and q['actor']==t.actor and q['session']==t.session
            and q['role']=='general35_'+role and plan.issued<=q['issued']<=now<q['expires']<=plan.expires
            and q['action']=={'open':'open','reserve':'put_memory','result':'put_memory','close':'close'}[phase]
            and canonical(q['args'])==canonical(args))
    return q

def execute_pilot(connection,broker,ring,plan,journal,*,role,expected_plan_id,expected_before,expected_meta,lease,verify_files,receive,send):
    require(role in ROLES);OP,CODE=scope.ASSIGNMENTS[role]
    require(type(broker) is Broker and type(plan) is scope.Plan and plan.id==expected_plan_id
            and type(expected_before) is str and len(expected_before)==64 and type(journal) is PilotJournal and journal.role==role and journal.seq==0)
    from core.d3_pilot_journal35 import KEYS,meta_bytes
    require(type(expected_meta) is dict and set(expected_meta)==KEYS and expected_meta['plan']==plan.id
            and expected_meta['before']==expected_before and expected_meta['code']==plan.code_pin
            and journal.lease is lease and journal.verify_files is verify_files
            and canonical(journal.input)==canonical(expected_meta)
            and journal.meta==meta_bytes(expected_meta,journal.ident))
    scope.binding(broker,ring);t=plan.task(role)
    rb=HostReadback(connection,broker,ring);before=stable_snapshot(rb());before_pin=scope.hash_obj(before)
    def guard():
        require(connection.autocommit is True and plan.issued<=int(time.time())<plan.expires)
        # Native journal.verify brackets its own check with guard() twice,
        # including the exact same lease and verify_files callbacks (identity above).
        journal.verify(False)
        require(connection.autocommit is True and plan.issued<=int(time.time())<plan.expires)
    def same():require(scope.hash_obj(stable_snapshot(rb()))==before_pin)
    guard();require(before_pin==expected_before)
    result_args=None
    def record(phase,state,obj):
        payload=canonical(obj);return journal.append(phase,state,sha256(payload).hexdigest(),evidence=payload)
    def effect(phase,args):
        nonlocal before,before_pin
        guard();same()
        # Issue readiness only *after* the full pre-sign guards; no TTL extension.
        send_frame(send,{'mode':'G4_READY_TO_SIGN','plan_id':plan.id,'session':t.session,'phase':phase})
        msg=recv_frame(receive);require(type(msg) is dict and set(msg)=={'request'})
        q=exact_request(broker,plan,msg['request'],phase,args,role)
        require(not any(r['request_sha256']==q['request_sha256'] for r in before['receipts']))
        record(phase,'PENDING',{'plan':plan.id,'phase':phase,'before':before_pin,'signed_request':msg['request'],'request_sha256':q['request_sha256']})
        guard();same();q2=exact_request(broker,plan,msg['request'],phase,args,role)
        require(q2==q and q['expires']-int(time.time())>=30)
        prepared=canonical(q2)
        with connection.transaction():
            for sql in SETUP:connection.execute(sql)
            row=connection.execute(DISPATCH,(prepared.decode('ascii'),)).fetchone()
            require(type(row) is tuple and len(row)==1)
            raw=row[0];checked=broker.validate_result(q,raw);require(checked['receipt']['repeated'] is False)
        guard();after=stable_snapshot(rb());now=int(time.time())
        require(admission.incremental_committed(before,after,msg['request'],prepared,raw,broker,plan,role,phase,now,
                expected_plan_id=expected_plan_id,expected_before_sha256=before_pin,expected_result_args=result_args) is True)
        before=after;before_pin=scope.hash_obj(after)
        record(phase,'SETTLED',{'request_sha256':q['request_sha256'],'raw_broker_result':raw,'after':before_pin})
        send_frame(send,{'receipt':checked['receipt'],'data':checked['data'],'result_text':raw['result_text']})
        return checked['receipt']
    send_frame(send,{'mode':'D3_BROKER_MEDIATED_PUBLIC','plan_id':plan.id,'role':role,'session':t.session})
    effect('open',{});reserved=effect('reserve',scope.reservation(plan,role))
    guard();require(journal.seq==4);same()
    cap=Capability.MUNICIPALITY if OP=='ibge_municipality_get' else Capability.POPULATION
    spec=GetSpec(cap,CODE);require(spec.url==public.target_url(role))
    record('get','PENDING',{'plan':plan.id,'role':role,'operation':OP,'municipality':CODE,'reservation_request_sha256':reserved['request_sha256'],'reservation_receipt_id':reserved['receipt_id'],'before':before_pin})
    guard();require(journal.seq==5);same()
    raw=public.fetch_once(role)
    require(type(raw.body) is bytes and 0<len(raw.body)<=actor.RAW_MAX)
    normalize=ibge._municipality_value if cap is Capability.MUNICIPALITY else ibge._population_value
    operation=cap.value;val=asdict(normalize(ibge._parse(spec.url,raw),CODE))
    ev=asdict(ibge.Evidence(ibge.VERSION,operation,spec.url,datetime.now(timezone.utc).isoformat(),raw.status,
        'live_http',ibge._digest({'operation':operation,'municipality':CODE,'url':spec.url,
        'version':ibge.VERSION,'validation_context':None}),sha256(raw.body).hexdigest(),ibge._digest(val),len(raw.body),'unmetered_public_get'))
    packet=dict(plan_id=plan.id,role=role,actor=t.actor,session=t.session,operation=OP,municipality=CODE,code_pin=plan.code_pin,
        reservation_request_sha256=reserved['request_sha256'],reservation_receipt_id=reserved['receipt_id'],
        raw_hex=raw.body.hex(),content_type=raw.content_type,value=val,evidence=ev)
    binding=actor.LaunchBinding(role,t.actor,t.runtime,t.session,t.actor_public,plan.seal,plan.manifest,plan.epoch,plan.id,plan.code_pin,'live_http')
    result_args=actor.checked_evidence(plan,t,binding,reserved,packet,datetime.fromisoformat(reserved['recorded_at']),int(time.time()))
    guard();same();payload=canonical(packet)
    journal.append('get','SETTLED',sha256(payload).hexdigest(),evidence=payload)
    send_frame(send,packet);effect('result',result_args);effect('close',{})
    expected={'state':'D3_ACTOR_EVIDENCE_CHECKED','input_source_mode_claim':'live_http','native_source_proven':False,
        'native_host_attestation_proven':False,'native_plugin_grant':False,'native_owner_approval_proven':False,
        'durable_fence_proven':False,'semantic_learning_proven':False}
    require(recv_frame(receive)==expected);guard();require(journal.seq==10);same()
    return {'status':'G4_RING6_ROLE_PROVISIONAL','role':role,'actual_public_get_calls':1,'actor_plugin_grant':False,
        'broker_receipts_new':4,'new_sessions':1,'new_memory_refs':2,'final_snapshot_sha256':before_pin,
        'raw_sha256':ev['raw_sha256'],'normalized_sha256':ev['normalized_sha256'],'provider_calls':0,'paid_usd':0,
        'semantic_learning_proven':False,'operational_go':False}
