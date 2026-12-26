"""GEN2 host coordinator, using a preauthenticated local transport and existing lease.

The public module never connects to Neon or launches an OS process by itself.
Do not expose this callable or the trusted channel factory as model tools.
Live use requires an independently reviewed protected operator integration.
"""
from contextlib import contextmanager
from uuid import uuid4
from core.colony_postgres_broker import Broker
from core.ring9_runtime import check_binding, execute_plan, require
from core.ring9_host_readback import HostReadback, LOCK_QUERY

class BorrowedSession:
    """Broker transaction boundary; retain the caller's session-level lease."""
    def __init__(self,conn):self.conn=conn
    def __getattr__(self,name):return getattr(self.conn,name)
    @property
    def autocommit(self):return self.conn.autocommit
    @autocommit.setter
    def autocommit(self,value):self.conn.autocommit=value
    def close(self):self.conn.autocommit=True


def coordinate(connection, broker, ring, channel):
    """One fixed GEN2 cycle under the caller's existing host-exclusive lease.

    channel(role, phase, session) must return a context manager opening a fresh,
    individually authenticated real executor channel with bounded deadlines. It
    is a trusted host responsibility to establish and validate that binding;
    this coordinator cannot attest to physical process identity by itself.
    """
    check_binding(broker,ring)
    require(connection.autocommit and connection.execute(LOCK_QUERY).fetchone()==(True,))
    locked=Broker(lambda:BorrowedSession(connection),broker.auth,broker.registry,broker.bindings)
    check_binding(locked,ring)
    snapshot=HostReadback(connection,locked,ring)
    def check_lock():
        require(connection.autocommit and connection.execute(LOCK_QUERY).fetchone()==(True,))
    @contextmanager
    def guarded(role,phase,sid):
        check_lock()
        with channel(role,phase,sid) as (receive,send):
            def guarded_receive(limit):
                payload=receive(limit);check_lock();return payload
            def guarded_send(payload):
                check_lock();send(payload)
            yield guarded_receive,guarded_send
        check_lock()
    return execute_plan(locked,ring,guarded,lambda:str(uuid4()),snapshot)
