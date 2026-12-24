"""Drive a single step over an already authenticated private duplex channel."""

import json

from core.colony_pair35 import Link
from core.colony_postgres_broker import canonical

LIMIT = 16384


def drive(link, receive, send):
    """The transport owner authenticates the peer, bounds time and closes pipes.

    send takes a complete line of bytes. receive takes the maximum number of
    bytes to read. A worker's terminal status is informational, not evidence.
    """
    if type(link) is not Link:
        raise PermissionError("host_channel_required")
    task = link._task

    def emit(data):
        frame = canonical(data)
        if len(frame) >= LIMIT:
            raise ValueError("oversize")
        send(frame + b"\n")

    emit(
        {
            "general": task.coordinator,
            "micelio": task.reviewer,
            "seal": task.seal,
            "mission": task.mission,
            "challenge": link.challenge,
        }
    )
    closed = False
    for _ in range(12):
        raw = receive(LIMIT + 1)
        if len(raw) > LIMIT or not raw.endswith(b"\n"):
            raise ValueError("missing_or_oversize")
        message = json.loads(raw)
        if not isinstance(message, dict):
            raise TypeError("invalid_frame")
        if (
            closed
            and message.keys() == {"state"}
            and message["state"]
            in ("WAITING", "RECONCILE", "COMPLETE", "RESTORED", "PENDING")
        ):
            return message["state"]
        if closed or message.keys() != {"request"}:
            raise PermissionError("unexpected_frame")
        result = link.exchange(message["request"])
        closed = result["receipt"]["action"] == "close"
        emit(result)
    raise PermissionError("step_limit")
