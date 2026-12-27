"""D2 protected coordinator, no login, credentials, provider, grants or retry.
Trusted caller constructs the journal only from actual D1 RO audit.
"""
from datetime import datetime,timezone
from hashlib import sha256
import re
from core import p2_delivery35 as p,p2_retention35 as r,p2_retention_journal35 as d
from core.p2_coordinator35 import stable_snapshot
from core.colony_postgres_broker import Broker,canonical
from core.ring9_runtime import ROLES,check_binding,require,recv_frame,send_frame
from core.ring9_host_readback import HostReadback,LOCK_QUERY
from core.ring9_host_session import BorrowedSession

def _run(cycle,broker,channel,ledger,readback,lease):
    require(type(cycle) is r.Retention and ledger.cycle is cycle and lease() is True)
    check_binding(broker,cycle.ring)
    before=stable_snapshot(readback())
    require(canonical(before)==canonical(stable_snapshot(cycle.prior.baseline)) and lease() is True)
    for role in ROLES:
        require(lease() is True)
        with channel(role,cycle) as (receive,send):
            def rx():
                require(lease() is True);v=recv_frame(receive);require(lease() is True);return v
            def tx(v):
                require(lease() is True);send_frame(send,v);require(lease() is True)
            tx({'mode':'P2_D2_RETENTION','cycle':cycle.id,'role':role,'actor':cycle.ring.member(role),'session':cycle.sessions[role]})
            def effect(action,challenge=None):
                packet=rx()
                require(type(packet) is dict and packet.keys()==({'request'} if challenge is None else {'request','answer_hex'}))
                request=packet['request'];attempt=None;args={}
                if challenge is not None:
                    h=packet['answer_hex'];require(type(h) is str and re.fullmatch('[a-f0-9]{2,8192}',h) and len(h)%2==0)
                    answer=bytes.fromhex(h)
                    args=p.answer_args(cycle,role,challenge,sha256(answer).hexdigest())
                    attempt=(challenge,answer)
                require(lease() is True)
                prepared=broker.prepare(request);p._scope(cycle,role,prepared,action,args)
                captured=ledger.perform(broker,request,role,attempt)
                require(lease() is True and type(captured) is dict and captured.keys()=={'parameter','result'}
                        and canonical(captured['parameter'])==canonical(prepared))
                # Ledger has authenticated, settled, and verified exact result.
                tx(captured['result'])
            effect('open');effect('read_memory')
            source,challenge=ledger.recover_and_issue(role)
            require(lease() is True and type(source) is bytes and sha256(source).hexdigest()==p.LESSON_REF.removeprefix('sha256:'))
            tx({'source_hex':source.hex(),'challenge':challenge})
            effect('put_memory',challenge);effect('close')
            require(rx()=={'state':'P2_D2_ACTOR_OK'})
        require(lease() is True)
    after=stable_snapshot(readback());require(lease() is True)
    result=ledger.finish(after);require(lease() is True)
    return result

def coordinate(connection,broker,channel,ledger):
    """Existing restricted PG session and lease. No independent connector."""
    try:
        require(type(ledger) is d.Ledger and ledger.lease() is True)
        cycle=ledger.cycle;check_binding(broker,cycle.ring)
        def lease():
            return ledger.lease() is True and connection.autocommit is True and connection.execute(LOCK_QUERY).fetchone()==(True,)
        require(lease() is True)
        locked=Broker(lambda:BorrowedSession(connection),broker.auth,broker.registry,broker.bindings)
        snapshot=HostReadback(connection,locked,cycle.ring)
        return _run(cycle,locked,channel,ledger,snapshot,lease)
    except Exception:
        ledger.halted=True
        raise PermissionError('D2_COORDINATOR_STOP_RECONCILE_ONLY') from None
