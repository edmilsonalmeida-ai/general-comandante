"""Candidate host-only reference resolution for GENERAL #35, LAB only.

A broker read receipt attests references, not content delivery. The host must
supply independently trusted, current authorization and a bounded lookup
adapter; this module neither enrolls identities nor grants access. No URL,
filesystem path or plugin execution is inferred from a reference.
"""
from dataclasses import dataclass
from hashlib import sha256
import re

from core.colony_postgres_broker import Broker

REF = re.compile(r"sha256:([0-9a-f]{64})", re.ASCII)
MAX_BYTES = 1024 * 1024
MAX_ROWS = 64
MAX_TOTAL_BYTES = 4 * MAX_BYTES


@dataclass(frozen=True)
class ContentScope:
    actor: str
    session: str
    generation: int
    action: str
    subject: str
    reference: str


def resolve_content(scope, authorize, lookup):
    """Host-only; deny before lookup and recheck before releasing bytes."""
    match = REF.fullmatch(scope.reference) if type(scope.reference) is str else None
    if match is None or authorize(scope) is not True:
        raise PermissionError("Content resolution denied")
    value = lookup(scope)
    if (type(value) is not bytes or len(value) > MAX_BYTES
            or sha256(value).hexdigest() != match.group(1)
            or authorize(scope) is not True):
        raise PermissionError("Content resolution denied")
    return value


def read_content(broker, signed_request, authorize, lookup):
    """Read via authenticated broker; resolve only rows returned by that read.

    A lookup must enforce its own size and isolation bounds before loading data.
    The trusted host must serialize policy changes against final delivery if
    atomic revocation is required. No partial content is returned on failure.
    """
    if type(broker) is not Broker:
        raise PermissionError("Trusted broker required")
    parameter = broker.prepare(signed_request)
    action = parameter["action"]
    if action not in ("read_messages", "read_memory"):
        raise PermissionError("Read action required")
    result = broker._execute(parameter)
    if len(result["data"]) > MAX_ROWS:
        raise PermissionError("Content batch too large")
    resolved = []
    scopes = []
    total = 0
    for row in result["data"]:
        if action == "read_messages":
            subject, ref = row["message_id"], row["payload"]["ref"]
        else:
            subject, ref = row[0], row[2]["ref"]
        scope = ContentScope(parameter["actor"], parameter["session"],
                             parameter["generation"], action, subject, ref)
        value = resolve_content(scope, authorize, lookup)
        total += len(value)
        if total > MAX_TOTAL_BYTES:
            raise PermissionError("Content batch too large")
        scopes.append(scope)
        resolved.append((row, value))
    if any(authorize(scope) is not True for scope in scopes):
        raise PermissionError("Content resolution denied")
    return {"reference_receipt": result["receipt"], "resolved": resolved}


def read_private_content(broker, signed_request, store, authorize):
    """Host-only integration; store grants and live policy are both necessary.

    The host must fence changes to broker policy and final transport delivery.
    Local SQLite serialization is not a cross-host revocation guarantee.
    """
    from core.colony_private_content35 import PrivateContentStore
    if type(broker) is not Broker or type(store) is not PrivateContentStore:
        raise PermissionError("Trusted host components required")
    parameter = broker.prepare(signed_request)
    action = parameter["action"]
    if action not in ("read_messages", "read_memory"):
        raise PermissionError("Read action required")
    result = broker._execute(parameter)
    rows = result["data"]
    if len(rows) > MAX_ROWS:
        raise PermissionError("Content batch too large")
    scopes = []
    for row in rows:
        subject, ref = ((row["message_id"], row["payload"]["ref"])
                        if action == "read_messages" else (row[0], row[2]["ref"]))
        scopes.append(ContentScope(parameter["actor"], parameter["session"],
                                   parameter["generation"], action, subject, ref))
    if any(authorize(scope) is not True for scope in scopes):
        raise PermissionError("Content resolution denied")
    values = store.resolve_batch(scopes)
    if any(authorize(scope) is not True for scope in scopes):
        raise PermissionError("Content resolution denied")
    return {"reference_receipt": result["receipt"],
            "resolved": list(zip(rows, values))}
