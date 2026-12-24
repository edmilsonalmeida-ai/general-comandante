"""Worker-side execution of one bounded step. Caller supplies an isolated signer
and a channel to a trusted host. No key generation, SQL, enrollment or network.
"""

from hashlib import sha256

from core.colony_pair35 import EXPECTED, check_memory, check_messages
from core.colony_postgres_broker import canonical, sign


def advance(task, *, actor, signer, challenge, exchange):
    """Inspect PostgreSQL state and advance this participant only. No retry loop."""
    plan = task.plan(actor)
    leader = actor == task.coordinator

    def act(op, args=None):
        packet = sign(
            signer, task.seal, actor, challenge, op, plan[op] if args is None else args
        )
        response = exchange(packet)
        r = response["receipt"]
        if (
            r["agent_id"] != actor
            or r["session_id"] != challenge
            or r["action"] != op
            or r["request_sha256"] != sha256(canonical(packet["frame"])).hexdigest()
        ):
            raise PermissionError("foreign_receipt")
        return response["data"]

    if act("open") != challenge:
        raise PermissionError("open_mismatch")
    try:
        state = check_memory(task, act("read_memory"))
        messages = check_messages(task, act("read_messages"))
        if state == "reconcile":
            return "RECONCILE"
        if not leader and task.question not in messages:
            return "WAITING"
        outgoing = task.question if leader else task.answer
        if state == "empty":
            if outgoing in messages:
                return "RECONCILE"
            if act("put_memory", task.call) != EXPECTED:
                raise PermissionError("unexpected_tool_output")
            act("put_memory", task.checkpoint)
        if outgoing not in messages:
            act("send" if leader else "reply")
        incoming = plan["ack"]["message_id"]
        if incoming in messages and not messages[incoming]:
            act("ack")
        now = check_messages(task, act("read_messages"))
        if len(now) == 2 and all(now.values()):
            return "RESTORED" if state == "restored" else "COMPLETE"
        return "PENDING"
    finally:
        if act("close") != challenge:
            raise PermissionError("close_mismatch")
