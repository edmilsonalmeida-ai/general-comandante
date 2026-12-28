"""V2 receipt candidate: context-bound cryptographic envelope, not live admission.

The expected context MUST come from an independently authenticated durable
lease record. Never build it from an envelope or MCP caller arguments.
No installation, dispatch, credentials, or database changes.
"""
import re
from hashlib import sha256
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_postgres_broker import canonical
from contract import request

DOMAIN = "general-winbridge-worker-receipt-v2"
TOKEN = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
HEX = re.compile(r"[0-9a-f]{64}")
FIELDS = {"epoch", "seal", "queue_instance", "host", "worker",
          "lease_nonce", "generation", "fence"}


def frame(job, context):
    if (type(job) is not dict or job != request(job["id"], job["case"])
            or type(context) is not dict or set(context) != FIELDS):
        raise ValueError("INVALID_CONTEXT")
    for field in ("epoch", "host", "worker"):
        value = context[field]
        if type(value) is not str or not TOKEN.fullmatch(value):
            raise ValueError("INVALID_CONTEXT")
    if not context["worker"].startswith("lab-"):
        raise ValueError("INVALID_WORKER")
    for field in ("seal", "queue_instance", "lease_nonce"):
        value = context[field]
        if type(value) is not str or not HEX.fullmatch(value) or value == "0"*64:
            raise ValueError("INVALID_CONTEXT")
    for field in ("generation", "fence"):
        value = context[field]
        if type(value) is not int or not 1 <= value < 2**63:
            raise ValueError("INVALID_CONTEXT")
    return {"domain": DOMAIN, "job": dict(job), "context": dict(context),
            "result": "synthetic_readback_ok"}


def sign_receipt(key, job, context):
    body = frame(job, context)
    return {"frame": body, "signature": key.sign(canonical(body)).hex()}


def digest(envelope):
    return sha256(canonical(envelope)).hexdigest()


def verify(job, expected_context, pinned_public, envelope, snapshot):
    """Only content/signature/context consistency; no host or lease proof."""
    try:
        expected = frame(job, expected_context)
        if (type(pinned_public) is not bytes or len(pinned_public) != 32
                or type(envelope) is not dict or set(envelope) != {"frame", "signature"}
                or canonical(envelope["frame"]) != canonical(expected)
                or type(envelope["signature"]) is not str
                or not re.fullmatch(r"[0-9a-f]{128}", envelope["signature"])
                or type(snapshot) is not dict
                or set(snapshot) != {"id", "request_digest", "state", "context", "receipt_digest"}
                or snapshot["id"] != job["id"]
                or snapshot["request_digest"] != job["request_digest"]
                or snapshot["state"] != "complete"
                or canonical(snapshot["context"]) != canonical(expected_context)
                or snapshot["receipt_digest"] != digest(envelope)):
            raise ValueError
        Ed25519PublicKey.from_public_bytes(pinned_public).verify(
            bytes.fromhex(envelope["signature"]), canonical(expected))
        return "V2_CONTEXT_SIGNATURE_MATCH_ONLY"
    except (InvalidSignature, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise PermissionError("RECEIPT_CONTEXT_DENIED") from None
