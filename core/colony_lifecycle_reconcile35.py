"""Offline lookup only: reconcile one ambiguous signed broker lifecycle operation."""
from hashlib import sha256

from core.colony_postgres_broker import Broker, _uuid, canonical
from core.micelio_ledger import token


def reconcile_session(receipts, *, actor, generation, session, action, request_sha256):
    """Return the confirmed receipt, or None (unknown, not proof of no commit).

    Call only on data from authenticated Broker.execute(read_receipts) within
    the same generation. Persist the signed request digest and session UUID
    before sending open/close. Never treat this helper as admission or recovery
    of memory. Caller must not blindly repeat an unknown lifecycle operation.
    """
    token(actor)
    _uuid(session)
    if (type(generation) is not int or not 0 < generation < 2**63
            or action not in ("open", "close")
            or not isinstance(request_sha256, str) or len(request_sha256) != 64
            or any(c not in "0123456789abcdef" for c in request_sha256)
            or type(receipts) is not list):
        raise ValueError("Invalid reconciliation input")
    result_sha256 = sha256(canonical(session)).hexdigest()
    found = None
    for receipt in receipts:
        try:
            Broker._check_receipt(receipt, actor, generation)
        except (TypeError, KeyError, AttributeError, OverflowError, ValueError):
            raise ValueError("Unverified receipt collection") from None
        if receipt["request_sha256"] != request_sha256:
            continue
        if (found is not None or receipt["session_id"] != session or receipt["action"] != action
                or receipt["subject"] != session or receipt["result_sha256"] != result_sha256):
            raise ValueError("Inconsistent lifecycle receipt")
        found = dict(receipt)
    return found
