"""Offline reference-only WINBRIDGE candidate. No host execution or credentials."""
from dataclasses import dataclass
from uuid import UUID
from hashlib import sha256
import json

CATALOG = ("windows_status",)

@dataclass(frozen=True)
class Job:
    job_id: str
    actor: str
    recipient: str
    operation: str
    expires: int

    def reference(self, now):
        if str(UUID(self.job_id)) != self.job_id or self.operation not in CATALOG:
            raise ValueError("Invalid job")
        if not self.actor or not self.recipient or self.actor == self.recipient:
            raise ValueError("Invalid principals")
        if type(self.expires) is not int or not now < self.expires <= now + 300:
            raise ValueError("Invalid expiry")
        raw = json.dumps(self.__dict__, sort_keys=True, separators=(",", ":")).encode()
        return "winbridge-" + sha256(raw).hexdigest()

def send_candidate(broker, signed_request, job, now):
    """Broker must verify signature and session; only a reference is transported."""
    ref = job.reference(now)
    p = broker.prepare(signed_request)
    if p["actor"] != job.actor or p["action"] != "send" or p["args"] != {
        "peer": job.recipient, "message_id": job.job_id, "value": ref
    }:
        raise PermissionError("Scope mismatch")
    return broker.execute(signed_request)

def validate_reply(row, job, receipt_ref):
    """Correlation only: does not establish native execution or receipt authenticity."""
    if not isinstance(receipt_ref, str) or len(receipt_ref) != 64 or any(c not in "0123456789abcdef" for c in receipt_ref):
        raise ValueError("Invalid receipt reference")
    if row.get("sender") != job.recipient or row.get("recipient") != job.actor or row.get("reply_to") != job.job_id or row.get("payload") != {"ref": receipt_ref}:
        raise PermissionError("Reply mismatch")
    return receipt_ref
