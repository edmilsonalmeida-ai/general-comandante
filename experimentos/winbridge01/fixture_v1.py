"""Historical V1 vectors only. Never imported by a runtime module."""
import json
import re
from hashlib import sha256
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_postgres_broker import canonical
from contract import request

DOMAIN = "general-winbridge-worker-receipt-v1"
WORKER = re.compile(r"lab-[a-z0-9][a-z0-9-]{0,59}")
HEX = re.compile(r"[0-9a-f]{128}")


def receipt_frame(job, worker, generation, fence):
    if (type(job) is not dict or job != request(job["id"], job["case"])
            or type(worker) is not str or not WORKER.fullmatch(worker)
            or type(generation) is not int or not 1 <= generation < 2**63
            or type(fence) is not int or not 1 <= fence < 2**63):
        raise ValueError("INVALID_WORKER_FRAME")
    return {"domain": DOMAIN, "job": job, "worker": worker, "generation": generation,
            "fence": fence, "result": "synthetic_readback_ok"}


def sign_receipt(private_key, job, worker, generation, fence):
    """Executor-side candidate; key custody and actual effect are external gates."""
    frame = receipt_frame(job, worker, generation, fence)
    return {"frame": frame, "signature": private_key.sign(canonical(frame)).hex()}


def receipt_digest(envelope):
    return sha256(canonical(envelope)).hexdigest()


class ReceiptVerifier:
    def __init__(self, *, worker, public_key, generation):
        if (type(worker) is not str or not WORKER.fullmatch(worker)
                or type(public_key) is not bytes or len(public_key) != 32
                or type(generation) is not int or not 1 <= generation < 2**63):
            raise PermissionError("PIN_REQUIRED")
        self.worker, self.generation = worker, generation
        self.key = Ed25519PublicKey.from_public_bytes(public_key)

    def verify(self, job, envelope, snapshot):
        try:
            if type(envelope) is not dict or set(envelope) != {"frame", "signature"}:
                raise ValueError
            frozen = json.loads(canonical(envelope))
            expected = receipt_frame(job, self.worker, self.generation, snapshot["fence"])
            if (canonical(frozen["frame"]) != canonical(expected)
                    or type(frozen["signature"]) is not str
                    or not HEX.fullmatch(frozen["signature"])
                    or snapshot["state"] != "complete"
                    or snapshot["worker"] != self.worker
                    or snapshot["id"] != job["id"]
                    or snapshot["request_digest"] != job["request_digest"]
                    or snapshot["receipt_digest"] != receipt_digest(frozen)):
                raise ValueError
            self.key.verify(bytes.fromhex(frozen["signature"]), canonical(expected))
            return "PINNED_SIGNATURE_AND_QUEUE_DIGEST_MATCH"
        except (InvalidSignature, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            raise PermissionError("WORKER_RECEIPT_DENIED") from None
