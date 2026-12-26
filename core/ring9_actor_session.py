"""GEN2 actor-side endpoint for an already bound, operator-approved local signer.

The trusted local application provides role, registry, binding and signing interface.
No key file paths, provisioning, process launcher, credentials, shell, or network.
The peer cannot select an identity or send arbitrary actions for signature.
"""
from uuid import UUID
from core.ring9_runtime import Ring, ROLES, require, recv_frame, send_frame, worker
from core.colony_postgres_broker import canonical


def serve(approved_ring, approved_role, approved_phase, approved_session, signer, receive, send):
    """Run a single authenticated actor session over its protected local channel.

    approved_* must be provided by the already-authorized local runtime, not
    decoded from the peer's message. The signer is a local signing interface.
    """
    require(type(approved_ring) is Ring and approved_role in ROLES and
            type(approved_phase) is int and approved_phase in (1,2,3) and
            type(approved_session) is str and str(UUID(approved_session)) == approved_session)
    command=recv_frame(receive)
    expected={'seal':approved_ring.seal,'actors':dict(approved_ring.actors),'role':approved_role,
              'phase':approved_phase,'session':approved_session}
    require(type(command) is dict and canonical(command)==canonical(expected))
    def exchange(signed):
        send_frame(send,{'request':signed})
        return recv_frame(receive)
    state=worker(approved_ring,approved_role,approved_phase,approved_session,signer,exchange)
    require(state=='RING_STEP_OK')
    send_frame(send,{'state':state})
    return state
