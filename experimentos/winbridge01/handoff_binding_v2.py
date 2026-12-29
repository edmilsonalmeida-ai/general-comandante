"""Typed bridge between #98 handoff artifacts and #145 V2 receipt context.

No database writes, transport, host admission, key provisioning or dispatch here.
A trusted authority must independently bind the producer and recovery public
keys, expected checkpoint digest and V2 lease context. A fixture is not a
real host authentication proof (host_authenticated remains false until the real
Windows<->cloud run).
"""
import json
import re
from hashlib import sha256

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_postgres_broker import canonical
from scripts import general26_handoff_lab as handoff
from contract import request
from receipt_context_v2 import digest as receipt_digest, frame as receipt_frame

HANDOFF_JOB_PREFIX = "g26-handoff-"
EVIDENCE_DOMAIN = "general-winbridge-handoff-evidence-v2"
WIN_PRODUCER_BOOT = handoff.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
EXPECTED_RESULT_SHA256 = handoff.sha(handoff.canon(handoff.PAYLOAD))
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX128 = re.compile(r"[0-9a-f]{128}")
RUN_RE = re.compile(r"[1-9][0-9]{0,19}")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
MAX_ARTIFACT_BYTES = 4096
MAX_EVIDENCE_BYTES = 16384


def need(value):
    if not value:
        raise PermissionError("HANDOFF_BINDING_DENIED")


def is_handoff_job_id(job_id):
    return type(job_id) is str and job_id.startswith(HANDOFF_JOB_PREFIX)


def _check_pubkey(pub):
    need(type(pub) is bytes and len(pub) == 32 and pub != bytes(32))


def _check_handoff_context(ctx):
    need(type(ctx) is dict and set(ctx) == {"run", "attempt", "commit", "task"})
    need(type(ctx["run"]) is str and RUN_RE.fullmatch(ctx["run"]))
    need(ctx["attempt"] == "1")
    need(type(ctx["commit"]) is str and COMMIT_RE.fullmatch(ctx["commit"]))
    need(ctx["task"] == handoff.TASK)
    return {
        "run": ctx["run"],
        "attempt": ctx["attempt"],
        "commit": ctx["commit"],
        "task": ctx["task"],
    }


def _check_signed_artifact(artifact, pinned_public):
    need(type(artifact) is dict and set(artifact) == {"raw", "signature"})
    raw_text = artifact["raw"]
    sig_hex = artifact["signature"]
    need(type(raw_text) is str and type(sig_hex) is str and HEX128.fullmatch(sig_hex))
    try:
        raw = raw_text.encode("ascii")
    except UnicodeEncodeError:
        raise PermissionError("HANDOFF_BINDING_DENIED") from None
    need(0 < len(raw) <= MAX_ARTIFACT_BYTES)
    try:
        obj = json.loads(raw, object_pairs_hook=handoff.unique)
        need(handoff.canon(obj) == raw)
        need(obj.get("key") == sha256(pinned_public).hexdigest())
        Ed25519PublicKey.from_public_bytes(pinned_public).verify(bytes.fromhex(sig_hex), raw)
    except (InvalidSignature, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise PermissionError("HANDOFF_BINDING_DENIED") from None
    return obj, sha256(raw).hexdigest()


def checkpoint_job(folder, ctx, expected, producer_public):
    _check_pubkey(producer_public)
    need(type(expected) is str and HEX64.fullmatch(expected))
    _check_handoff_context(ctx)
    try:
        obj, stamp = handoff.verify(folder, "checkpoint")
        handoff.validate_checkpoint(obj, ctx, WIN_PRODUCER_BOOT)
    except (InvalidSignature, KeyError, TypeError, ValueError, OSError):
        raise PermissionError("HANDOFF_BINDING_DENIED") from None
    need(stamp == expected and obj["key"] == sha256(producer_public).hexdigest())
    return request(HANDOFF_JOB_PREFIX + stamp, "independent_canary")


def verify_ack(folder, out, ctx, expected, producer_public, recovery_public, job):
    need(job == checkpoint_job(folder, ctx, expected, producer_public))
    _check_pubkey(recovery_public)
    need(recovery_public != producer_public)
    try:
        ack, stamp = handoff.verify(out, "ack")
        need(ack["key"] == sha256(recovery_public).hexdigest())
        need(stamp == handoff.verify_pair(folder, out, ctx, expected))
    except (InvalidSignature, KeyError, TypeError, ValueError, OSError):
        raise PermissionError("HANDOFF_BINDING_DENIED") from None
    return stamp


def build_evidence_frame(
    job,
    context,
    handoff_context,
    *,
    checkpoint_sha256,
    ack_sha256,
    result_sha256,
    envelope_sha256,
    producer_public,
    recovery_public,
):
    """Canonical handoff evidence frame signed under a distinct domain."""
    try:
        receipt_frame(job, context)
    except (KeyError, TypeError, ValueError):
        raise PermissionError("HANDOFF_BINDING_DENIED") from None
    need(is_handoff_job_id(job["id"]))
    hctx = _check_handoff_context(handoff_context)
    _check_pubkey(producer_public)
    _check_pubkey(recovery_public)
    need(producer_public != recovery_public)
    for hval in (checkpoint_sha256, ack_sha256, result_sha256, envelope_sha256):
        need(type(hval) is str and HEX64.fullmatch(hval) and hval != "0" * 64)
    need(job["id"] == HANDOFF_JOB_PREFIX + checkpoint_sha256)
    need(result_sha256 == EXPECTED_RESULT_SHA256)
    return {
        "domain": EVIDENCE_DOMAIN,
        "job": dict(job),
        "context": dict(context),
        "handoff_context": hctx,
        "checkpoint_sha256": checkpoint_sha256,
        "ack_sha256": ack_sha256,
        "result_sha256": result_sha256,
        "envelope_sha256": envelope_sha256,
        "producer_key_sha256": sha256(producer_public).hexdigest(),
        "recovery_key_sha256": sha256(recovery_public).hexdigest(),
    }


def build_handoff_evidence(
    folder,
    out,
    handoff_context,
    *,
    job,
    context,
    envelope,
    producer_public,
    recovery_key,
):
    """Package filesystem checkpoint+ACK into a signed, bounded V2 evidence bundle."""
    recovery_public = recovery_key.public_key().public_bytes_raw()
    cp_raw = handoff.get(folder / "checkpoint.json", MAX_ARTIFACT_BYTES)
    cp_sig = handoff.get(folder / "checkpoint.sig", 64)
    ack_raw = handoff.get(out / "ack.json", MAX_ARTIFACT_BYTES)
    ack_sig = handoff.get(out / "ack.sig", 64)
    cp_sha = sha256(cp_raw).hexdigest()
    ack_sha = sha256(ack_raw).hexdigest()
    env_sha = receipt_digest(envelope)
    ev_frame = build_evidence_frame(
        job,
        context,
        handoff_context,
        checkpoint_sha256=cp_sha,
        ack_sha256=ack_sha,
        result_sha256=EXPECTED_RESULT_SHA256,
        envelope_sha256=env_sha,
        producer_public=producer_public,
        recovery_public=recovery_public,
    )
    signature = recovery_key.sign(canonical(ev_frame)).hex()
    bundle = {
        "handoff_context": dict(handoff_context),
        "checkpoint": {"raw": cp_raw.decode("ascii"), "signature": cp_sig.hex()},
        "ack": {"raw": ack_raw.decode("ascii"), "signature": ack_sig.hex()},
        "frame": ev_frame,
        "signature": signature,
    }
    verify_handoff_evidence(job, context, envelope, bundle, producer_public, recovery_public)
    return bundle


def verify_handoff_evidence(job, context, envelope, evidence, producer_public, recovery_public):
    """Validate bounded, signed checkpoint+ACK+evidence frame against exact V2 context."""
    try:
        need(type(evidence) is dict
             and set(evidence) == {"handoff_context", "checkpoint", "ack", "frame", "signature"})
        need(len(canonical(evidence)) <= MAX_EVIDENCE_BYTES)
        _check_pubkey(producer_public)
        _check_pubkey(recovery_public)
        need(producer_public != recovery_public)
        receipt_frame(job, context)
        need(is_handoff_job_id(job["id"]))
        expected_cp = job["id"][len(HANDOFF_JOB_PREFIX):]
        need(HEX64.fullmatch(expected_cp))
        hctx = _check_handoff_context(evidence["handoff_context"])

        cp_obj, cp_sha = _check_signed_artifact(evidence["checkpoint"], producer_public)
        handoff.validate_checkpoint(cp_obj, hctx, WIN_PRODUCER_BOOT)
        need(cp_sha == expected_cp)

        ack_obj, ack_sha = _check_signed_artifact(evidence["ack"], recovery_public)
        need(ack_obj["key"] != cp_obj["key"])
        need(type(ack_obj.get("boot")) is str
             and HEX64.fullmatch(ack_obj["boot"])
             and ack_obj["boot"] != WIN_PRODUCER_BOOT)
        expected_ack_body = dict(
            hctx,
            role="recovery",
            boot=ack_obj["boot"],
            producer_boot=WIN_PRODUCER_BOOT,
            checkpoint_sha256=cp_sha,
            result_sha256=EXPECTED_RESULT_SHA256,
            effects=1,
            provider_calls=0,
        )
        need({k: v for k, v in ack_obj.items() if k != "key"} == expected_ack_body)

        env_sha = receipt_digest(envelope)
        expected_frame = build_evidence_frame(
            job,
            context,
            hctx,
            checkpoint_sha256=cp_sha,
            ack_sha256=ack_sha,
            result_sha256=EXPECTED_RESULT_SHA256,
            envelope_sha256=env_sha,
            producer_public=producer_public,
            recovery_public=recovery_public,
        )
        need(type(evidence["frame"]) is dict
             and canonical(evidence["frame"]) == canonical(expected_frame))
        sig_hex = evidence["signature"]
        need(type(sig_hex) is str and HEX128.fullmatch(sig_hex))
        sig_bytes = bytes.fromhex(sig_hex)
        Ed25519PublicKey.from_public_bytes(recovery_public).verify(
            sig_bytes, canonical(expected_frame)
        )
        return {
            "checkpoint_sha256": cp_sha,
            "ack_sha256": ack_sha,
            "result_sha256": EXPECTED_RESULT_SHA256,
            "envelope_sha256": env_sha,
            "producer_key_sha256": expected_frame["producer_key_sha256"],
            "recovery_key_sha256": expected_frame["recovery_key_sha256"],
            "evidence": expected_frame,
            "signature": sig_bytes,
            "evidence_digest": sha256(canonical(expected_frame)).hexdigest(),
        }
    except PermissionError:
        raise
    except (InvalidSignature, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise PermissionError("HANDOFF_BINDING_DENIED") from None


def verify_persisted_evidence(job, context, envelope, row, producer_public, recovery_public):
    """Independent READ ONLY verification of persisted handoff_evidence_v2 row."""
    try:
        need(type(row) is dict and set(row) == {
            "checkpoint_sha256",
            "ack_sha256",
            "result_sha256",
            "envelope_sha256",
            "producer_key_sha256",
            "recovery_key_sha256",
            "evidence",
            "signature",
        })
        ev_frame = row["evidence"]
        need(type(ev_frame) is dict and "handoff_context" in ev_frame)
        expected_frame = build_evidence_frame(
            job,
            context,
            ev_frame["handoff_context"],
            checkpoint_sha256=row["checkpoint_sha256"],
            ack_sha256=row["ack_sha256"],
            result_sha256=row["result_sha256"],
            envelope_sha256=receipt_digest(envelope),
            producer_public=producer_public,
            recovery_public=recovery_public,
        )
        need(row["envelope_sha256"] == expected_frame["envelope_sha256"])
        need(row["producer_key_sha256"] == expected_frame["producer_key_sha256"])
        need(row["recovery_key_sha256"] == expected_frame["recovery_key_sha256"])
        need(canonical(ev_frame) == canonical(expected_frame))
        sig = bytes(row["signature"]) if isinstance(row["signature"], (bytes, bytearray, memoryview)) else None
        need(sig is not None and len(sig) == 64)
        Ed25519PublicKey.from_public_bytes(recovery_public).verify(sig, canonical(expected_frame))
        return "V2_HANDOFF_EVIDENCE_SIGNATURE_MATCH_ONLY"
    except PermissionError:
        raise
    except (InvalidSignature, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise PermissionError("HANDOFF_EVIDENCE_DENIED") from None
