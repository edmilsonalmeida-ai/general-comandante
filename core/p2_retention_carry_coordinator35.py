"""Protected carry coordinator: actual two carried receipts + 34 unique effects.
First actor proves current key possession before any recovery journal admission.
"""
from contextlib import contextmanager
from hashlib import sha256
from secrets import token_hex
import re
from core import p2_delivery35 as p,p2_retention_carry_journal35 as carry
from core.p2_coordinator35 import stable_snapshot
from core.colony_postgres_broker import Broker,canonical
from core.ring9_runtime import ROLES,check_binding,require,recv_frame,send_frame
from core.ring9_host_readback import HostReadback
from core.ring9_host_session import BorrowedSession

def coordinate(connection,broker,channels,admission,store):
    cycle=admission.cycle;lease=admission.lease
    require(lease() is True and admission.verify_original() is True)
    check_binding(broker,cycle.ring)
    locked=Broker(lambda:BorrowedSession(connection),broker.auth,broker.registry,broker.bindings)
    snapshot=HostReadback(connection,locked,cycle.ring)
    before=stable_snapshot(snapshot())
    require(canonical(before)==canonical(admission.pg_current) and snapshot._history==admission.history_digest)
    pg_read=admission.read_result;opaque={k:frozenset(v) for k,v in admission.opaque_by_role.items()}
    plan=carry.carry_plan(cycle,before,pg_read,opaque)
    role=ROLES[0];ledger=None
    for role in ROLES:
        require(lease() is True and admission.verify_original() is True)
        cm=channels.carry_channel(role,cycle,plan,pg_read['receipt'] if role==ROLES[0] else None,opaque[role])
        with cm as (receive,send):
            def rx():
                require(lease() is True);v=recv_frame(receive);require(lease() is True);return v
            def tx(v):
                require(lease() is True);send_frame(send,v);require(lease() is True)
            if role==ROLES[0]:
                challenge=carry.possession_challenge(cycle,before,pg_read,opaque,token_hex(32))
                frame={k:admission.read_parameter[k] for k in p.FRAME_KEYS}
                tx({'mode':'P2_D2_CARRY_SIGNER','challenge':challenge,'frame':frame,'result':pg_read})
                packet=rx();require(type(packet) is dict and set(packet)=={'possession'})
                proof=packet['possession']
                public=broker.auth.public[cycle.ring.member(role)]
                carry.verify_possession(cycle,before,pg_read,opaque,challenge,proof,public)
                require(lease() is True and admission.verify_original() is True)
                require(canonical(stable_snapshot(snapshot()))==canonical(before) and snapshot._history==admission.history_digest)
                ledger=carry.CarryLedger.create(store,cycle,admission.origin.d2_audit,before,pg_read,
                    admission.read_nonce,opaque,lease,admission.verify_original,admission.origin.d1_path,
                    challenge,proof,public)
            else:
                require(ledger is not None)
                tx({'mode':'P2_D2_RETENTION','cycle':cycle.id,'role':role,'actor':cycle.ring.member(role),'session':cycle.sessions[role]})
            def effect(action,challenge=None):
                packet=rx();require(type(packet) is dict and packet.keys()==({'request'} if challenge is None else {'request','answer_hex'}))
                request=packet['request'];attempt=None;args={}
                if challenge is not None:
                    h=packet['answer_hex'];require(type(h) is str and re.fullmatch('[a-f0-9]{2,8192}',h) and len(h)%2==0)
                    answer=bytes.fromhex(h);args=p.answer_args(cycle,role,challenge,sha256(answer).hexdigest());attempt=(challenge,answer)
                require(lease() is True)
                prepared=locked.prepare(request);p._scope(cycle,role,prepared,action,args)
                captured=ledger.perform(locked,request,role,attempt)
                require(lease() is True and type(captured) is dict and captured.keys()=={'parameter','result'}
                        and canonical(captured['parameter'])==canonical(prepared))
                tx(captured['result'])
            if role!=ROLES[0]:effect('open');effect('read_memory')
            source,challenge=ledger.recover_and_issue(role)
            require(type(source) is bytes and sha256(source).hexdigest()==p.LESSON_REF.removeprefix('sha256:'))
            tx({'source_hex':source.hex(),'challenge':challenge})
            effect('put_memory',challenge);effect('close')
            require(rx()=={'state':'P2_D2_ACTOR_OK'})
        require(lease() is True and admission.verify_original() is True)
    after=stable_snapshot(snapshot());require(snapshot._history==admission.history_digest and lease() is True)
    result=ledger.finish(after)
    require(lease() is True and admission.verify_original() is True)
    return result,ledger
