"""Inactive, host-only GEN2 P2 coordinator. No login, workflow, grants or provider calls.

The protected operator must independently bind all nine local process channels,
hold the existing GEN2 private database lease, and supply the durable admission
journal. This callable never creates a connection or a journal. There is no
retry path: any exception leaves the admission state for read-only reconciliation.
"""
from datetime import datetime, timezone
from hashlib import sha256
import re
from core import p2_delivery35 as p
from core.colony_postgres_broker import Broker, canonical
from core.ring9_runtime import check_binding, require, recv_frame, send_frame
from core.ring9_host_readback import HostReadback, LOCK_QUERY
from core.ring9_host_session import BorrowedSession

def _now():return datetime.now(timezone.utc)

def _run(cycle,broker,channel,journal,readback,check_lock):
    """Private testable dispatcher. Readback and journal are trusted host inputs."""
    require(type(cycle) is p.Cycle)
    check_binding(broker,cycle.ring)
    check_lock();before=readback();p.validate_start(cycle,before)
    check_lock();require(journal.assert_cycle(cycle,before) is True)
    operations={};attempts={};used=frozenset();receipt_ids=set();nonces=set()
    last=None
    for role in ('micelio',)+p.LEARNERS:
        operations[role]=[];prior=();source=None
        check_lock()
        with channel(role,cycle) as (receive,send):
            def rx():
                check_lock();v=recv_frame(receive);check_lock();return v
            def tx(v):
                check_lock();send_frame(send,v);check_lock()
            tx({'mode':'P2_CYCLE1','cycle':cycle.id,'role':role,'actor':cycle.ring.member(role),
                'session':cycle.sessions[role]})
            def effect(action,args=None,*,challenge=None):
                nonlocal last,prior,used
                packet=rx()
                expected={'request'} if challenge is None else {'request','answer_hex'}
                require(type(packet) is dict and packet.keys()==expected)
                request=packet['request'];answer=None
                if challenge is not None:
                    h=packet['answer_hex']
                    require(type(h) is str and re.fullmatch('[a-f0-9]{2,8192}',h) and len(h)%2==0)
                    answer=bytes.fromhex(h)
                    require(source is not None)
                    args=p.answer_args(cycle,role,challenge,sha256(answer).hexdigest())
                # Verify exact signed scope and grade before durable journal
                # owns the only admission/capture boundary. No unsigned requests.
                check_lock();prepared=broker.prepare(request)
                p._scope(cycle,role,prepared,action,args)
                require(prepared['nonce'] not in nonces)
                attempt=None
                if challenge is not None:
                    grade,want=p.verify_signed_answer(cycle,role,challenge,answer,source,prepared,
                                       now=_now(),prior=prior,used_ids=used)
                    require(want==args)
                    attempt=(challenge,answer,source)
                captured=journal.perform(broker,request,role,attempt=attempt)
                check_lock()
                require(type(captured) is dict and captured.keys()=={'parameter','result'})
                parameter,result=captured['parameter'],captured['result']
                require(canonical(parameter)==canonical(prepared))
                p._scope(cycle,role,parameter,action,args)
                data=p._result(cycle,role,parameter,result)
                stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
                require(last is None or stamp>=last)
                require(parameter['issued']<=int(stamp.timestamp())<parameter['expires']
                        and parameter['nonce'] not in nonces
                        and result['receipt']['receipt_id'] not in receipt_ids)
                if action=='read_messages':p._target_delivery(cycle,role,parameter,result)
                if challenge is not None:
                    grade,want=p.verify_signed_answer(cycle,role,challenge,answer,source,parameter,
                                    now=stamp,prior=prior,used_ids=used)
                    require(want==args)
                    prior+=(grade,);used|={grade.assessment_id}
                    attempts[(role,challenge['stage'])]=(challenge,answer,source)
                nonces.add(parameter['nonce']);receipt_ids.add(result['receipt']['receipt_id'])
                operations[role].append((parameter,result));last=stamp
                tx(result)
                return parameter,result
            for action,args in p.steps(cycle,role,{s:{} for s in p.STAGES})[:-3]:
                parameter,result=effect(action,args)
                if role=='micelio' and action=='open':
                    # Pinned public lesson; only Micélio holds the distribution role.
                    check_lock();require(journal.authorize_origin() is True)
                    source=p.lesson_bytes()
                    tx({'source_hex':source.hex()})
                elif action=='read_messages':
                    def permitted(scope):
                        check_lock();return journal.authorize_content(scope) is True
                    source=p.resolve_one_delivery(cycle,role,parameter,result,permitted)
                    tx({'source_hex':source.hex()})
            for stage in p.STAGES:
                require(source is not None and last is not None and _now()>=last)
                check_lock();challenge=journal.issue(role,stage)
                expected=cycle.challenge(role,stage,datetime.fromisoformat(challenge['issued_at']))
                require(canonical(challenge)==canonical(expected) and
                        last<=p.assessment.utc(datetime.fromisoformat(challenge['issued_at']))<=_now())
                tx({'challenge':challenge})
                effect('put_memory',challenge=challenge)
            effect('close',{})
            require(rx()=={'state':'P2_CYCLE1_ACTOR_OK'})
        check_lock()
    require(len(nonces)==len(receipt_ids)==69 and len(used)==18)
    check_lock();after=readback()
    summary=p.verify_delta(cycle,before,after,operations,attempts)
    check_lock();require(canonical(journal.finish(after))==canonical(summary))
    check_lock()
    return summary

def stable_snapshot(value):
    """Private rows have no SQL ORDER BY. Stabilize exact journal comparison
    without discarding any record or changing the validated multiset."""
    require(type(value) is dict and value.keys()=={'seal','old_receipt_count','old_receipt_digest',*p.BASE})
    require(all(type(value[k]) is list for k in p.BASE))
    return {**value,**{k:sorted(value[k],key=canonical) for k in p.BASE}}

def coordinate(connection,broker,cycle,channel,journal):
    """Only an independently reviewed protected host can call this in live LAB.
    The caller must provide the pre-admitted journal and real WindowsP2Ring
    channels. The result is a technical cycle only, never semantic learning,
    external plugin execution, delayed retention or global homologation.
    """
    try:
        require(type(cycle) is p.Cycle)
        check_binding(broker,cycle.ring)
        def lock():
            require(connection.autocommit and connection.execute(LOCK_QUERY).fetchone()==(True,))
        lock()
        locked=Broker(lambda:BorrowedSession(connection),broker.auth,broker.registry,broker.bindings)
        snapshot=HostReadback(connection,locked,cycle.ring)
        return _run(cycle,locked,channel,journal,lambda:stable_snapshot(snapshot()),lock)
    except Exception:
        # A receipt may already have committed before lost reply or close.
        # Never log private data or try to compensate, release or replay.
        raise PermissionError('P2_COORDINATOR_STOP_RECONCILE_ONLY') from None
