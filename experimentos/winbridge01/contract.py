"""WINBRIDGE-01 candidate: offline queue contract, not authentication or execution."""
import hashlib
import json
import re

OPERATION = "synthetic_readback"
CASES = frozenset({"d3_canary", "independent_canary"})


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=True).encode("ascii")).hexdigest()


def request(job_id, case):
    """Build only the existing queue's synthetic operation; no command payload."""
    if type(job_id) is not str or not re.fullmatch(r"g26-[a-z0-9][a-z0-9-]{0,79}", job_id):
        raise ValueError("INVALID_JOB_ID")
    if type(case) is not str or case not in CASES:
        raise ValueError("INVALID_CASE")
    return {"id": job_id, "operation": OPERATION, "case": case,
            "request_digest": _digest({"id": job_id, "operation": OPERATION,
                                       "case": case, "version": 1})}


def check_receipt(job, receipt, queue_status):
    """Compare a receipt against a caller-supplied queue readback. No trust claim.

    The caller must independently authenticate the queue and worker. This helper
    checks content binding only and never authorizes dispatch or reports LIVE.
    """
    if type(job) is not dict or set(job) != {"id", "operation", "case", "request_digest"}:
        raise ValueError("INVALID_REQUEST")
    if job != request(job["id"], job["case"]):
        raise ValueError("INVALID_REQUEST")
    if type(receipt) is not dict or set(receipt) != {"id", "request_digest", "fence", "result"}:
        raise ValueError("INVALID_RECEIPT")
    if type(queue_status) is not dict or set(queue_status) != {"state", "fence", "receipt_digest"}:
        raise ValueError("INVALID_STATUS")
    if receipt["id"] != job["id"] or receipt["request_digest"] != job["request_digest"]:
        raise ValueError("REQUEST_MISMATCH")
    if (type(receipt["fence"]) is not int or type(queue_status["fence"]) is not int
            or not 1 <= receipt["fence"] <= 2**63-1 or receipt["fence"] != queue_status["fence"]):
        raise ValueError("FENCE_MISMATCH")
    if receipt["result"] != "synthetic_readback_ok" or queue_status["state"] != "complete":
        raise ValueError("NOT_COMPLETE")
    if queue_status["receipt_digest"] != _digest(receipt):
        raise ValueError("RECEIPT_MISMATCH")
    return "CONTENT_MATCH_ONLY"
