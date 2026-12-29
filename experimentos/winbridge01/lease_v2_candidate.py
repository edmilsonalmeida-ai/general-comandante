"""Private owner in a disposable LAB only. No live authority or paid transport.

A dedicated connection, authenticated signer and independent pin provisioning
are host responsibilities. No retry on a failed or uncertain commit.
"""
import json
from secrets import token_hex
from types import MappingProxyType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_postgres_broker import canonical
from contract import request
from handoff_binding_v2 import (
    is_handoff_job_id,
    verify_handoff_evidence,
    verify_persisted_evidence,
)
from receipt_context_v2 import frame, verify, digest


def challenge(job, ctx):
    # Distinct from a completion. A key must be held before the queue is marked.
    frame(job, ctx)
    return canonical({"domain": "general-winbridge-pre-effect-v2",
                      "job": job, "context": ctx})


def verify_proof(job, ctx, pin, proof):
    if (type(pin) is not bytes or len(pin) != 32 or pin == bytes(32)
            or type(proof) is not bytes or len(proof) != 64):
        raise PermissionError("PROOF_REQUIRED")
    try:
        Ed25519PublicKey.from_public_bytes(pin).verify(proof, challenge(job, ctx))
    except (ValueError, InvalidSignature):
        raise PermissionError("PROOF_DENIED") from None


def _dedicated(conn):
    from psycopg.pq import TransactionStatus
    # A nested transaction only releases a SAVEPOINT. Never publish that as COMMIT.
    if (conn.autocommit is not True
            or conn.info.transaction_status != TransactionStatus.IDLE):
        raise PermissionError("DEDICATED_IDLE_REQUIRED")


def _owner_only(conn):
    conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
    conn.execute("SET LOCAL lock_timeout TO '3s'")
    conn.execute("SET LOCAL statement_timeout TO '5s'")
    conn.execute("SET LOCAL synchronous_commit TO on")
    # No grants to workers or groups on legacy procedures, even indirectly.
    # No runtime writes to candidate tables, including column-specific grants.
    row = conn.execute("""
        SELECT current_database(), current_user = session_user,
               n.nspowner = current_user::regrole,
               NOT EXISTS (
                 SELECT FROM pg_proc p
                   CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                 WHERE p.pronamespace=n.oid AND (p.proowner<>n.nspowner OR a.grantee<>n.nspowner)
               ),
               NOT EXISTS (
                 SELECT FROM pg_class t
                 WHERE t.relnamespace=n.oid AND t.relkind IN ('r','p') AND (
                   t.relowner<>n.nspowner OR EXISTS (
                     SELECT FROM aclexplode(coalesce(t.relacl,acldefault('r',t.relowner))) a
                      WHERE a.grantee<>n.nspowner AND a.privilege_type<>'SELECT'
                   ) OR EXISTS (
                     SELECT FROM pg_attribute attr CROSS JOIN LATERAL aclexplode(attr.attacl) a
                      WHERE attr.attrelid=t.oid AND a.grantee<>n.nspowner
                        AND a.privilege_type<>'SELECT'
                   )
                 )
               ),
               NOT EXISTS (SELECT FROM pg_auth_members m WHERE m.roleid=n.nspowner),
               NOT EXISTS (SELECT FROM aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
                            WHERE a.grantee<>n.nspowner AND a.privilege_type='CREATE')
          FROM pg_namespace n WHERE n.nspname='general_lab_queue'
    """).fetchone()
    if row != ("general_lab", True, True, True, True, True, True):
        raise PermissionError("OWNER_OR_GRANTS_DENIED")


class LeaseAuthority:
    def __init__(self, *, epoch, seal, instance, generation, host_pins):
        self.epoch, self.seal, self.instance, self.generation = epoch, seal, instance, generation
        self.pins = MappingProxyType(dict(host_pins))
        if (not self.pins or any(type(v) is not bytes or len(v) != 32 or v == bytes(32)
                                 for v in self.pins.values())
                or len(set(self.pins.values())) != len(self.pins)):
            raise PermissionError("PIN_REQUIRED")

    def _pin_for(self, conn, host, worker, ctx):
        pin = self.pins.get((host, worker))
        row = conn.execute("""
            SELECT epoch,seal,queue_instance,generation,public_key
            FROM general_lab_queue.executor_pin_v2
            WHERE host=%s AND worker=%s AND active FOR SHARE
        """, (host, worker)).fetchone()
        if (pin is None or row != (self.epoch, self.seal, self.instance, self.generation, pin)
                or row[:4] != (ctx["epoch"], ctx["seal"], ctx["queue_instance"], ctx["generation"])):
            raise PermissionError("PIN_OR_EPOCH_DENIED")
        return pin

    def _pin(self, conn, ctx):
        return self._pin_for(conn, ctx["host"], ctx["worker"], ctx)

    def _load_live_dispatched(self, conn, job):
        row = conn.execute("SELECT request_digest,operation,state,worker,fence,"
                           "lease_until>clock_timestamp() FROM general_lab_queue.job "
                           "WHERE id=%s FOR UPDATE", (job["id"],)).fetchone()
        if (row is None or row[:3] != (job["request_digest"], job["operation"], "dispatched")
                or row[5] is not True):
            raise PermissionError("COMPLETION_NOT_LIVE")
        worker, fence = row[3:5]
        saved = conn.execute("SELECT context,proof FROM general_lab_queue.lease_v2 "
                             "WHERE id=%s AND fence=%s FOR SHARE", (job["id"], fence)).fetchone()
        if saved is None:
            raise PermissionError("PRE_EFFECT_LEASE_REQUIRED")
        ctx, proof = saved
        if ctx.get("worker") != worker or ctx.get("fence") != fence:
            raise PermissionError("LEASE_CONTEXT_DENIED")
        pin = self._pin(conn, ctx)
        verify_proof(job, ctx, pin, proof)
        return worker, fence, ctx, pin

    def reserve_and_mark(self, conn, job, *, host, worker, fence, prove):
        _dedicated(conn)
        if (type(job) is not dict or job != request(job["id"], job["case"])
                or (host, worker) not in self.pins or not callable(prove)):
            raise PermissionError("LEASE_SCOPE_DENIED")
        job = dict(job)
        ctx = dict(epoch=self.epoch, seal=self.seal, queue_instance=self.instance,
                   host=host, worker=worker, lease_nonce=token_hex(32),
                   generation=self.generation, fence=fence)
        # No open database lock while obtaining the one-use possession proof.
        proof = prove(challenge(job, ctx))
        _dedicated(conn)
        with conn.transaction():
            _owner_only(conn)
            verify_proof(job, ctx, self._pin(conn, ctx), proof)
            row = conn.execute("SELECT request_digest,operation,state,worker,fence,"
                               "lease_until>clock_timestamp() FROM general_lab_queue.job "
                               "WHERE id=%s FOR UPDATE", (job["id"],)).fetchone()
            if row != (job["request_digest"], job["operation"], "leased", worker, fence, True):
                raise PermissionError("LEASE_NOT_LIVE")
            conn.execute("INSERT INTO general_lab_queue.lease_v2(id,fence,context,proof) "
                         "VALUES (%s,%s,%s::jsonb,%s)", (job["id"], fence, json.dumps(ctx), proof))
            if conn.execute("SELECT general_lab_queue.mark_dispatched(%s,%s,%s)",
                            (job["id"], worker, fence)).fetchone() != (True,):
                raise PermissionError("MARK_DENIED")
        _dedicated(conn)
        return ctx

    def complete(self, conn, job, envelope):
        _dedicated(conn)
        if type(job) is not dict or job != request(job["id"], job["case"]):
            raise PermissionError("JOB_DENIED")
        if is_handoff_job_id(job["id"]):
            raise PermissionError("HANDOFF_COMPLETION_REQUIRED")
        job, envelope = dict(job), json.loads(canonical(envelope))
        with conn.transaction():
            _owner_only(conn)
            worker, fence, ctx, pin = self._load_live_dispatched(conn, job)
            d = digest(envelope)
            verify(job, ctx, pin, envelope, dict(id=job["id"], request_digest=job["request_digest"],
                   state="complete", context=ctx, receipt_digest=d))
            conn.execute("INSERT INTO general_lab_queue.receipt_v2 VALUES (%s,%s::jsonb,%s::jsonb)",
                         (job["id"], json.dumps(ctx), json.dumps(envelope)))
            if conn.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                            (job["id"], worker, fence, d)).fetchone() != (True,):
                raise PermissionError("COMMIT_DENIED")
        _dedicated(conn)
        return "V2_FIXTURE_COMMITTED"

    def complete_handoff(self, conn, job, envelope, evidence, *, producer_host, producer_worker):
        """Typed completion exclusive to g26-handoff-* jobs.

        Atomically persists receipt_v2, handoff_evidence_v2 and queue.complete
        in a single transaction. No arbitrary callback; no retry on uncertain
        commit (caller must perform independent READ ONLY readback).
        """
        _dedicated(conn)
        if type(job) is not dict or job != request(job["id"], job["case"]):
            raise PermissionError("JOB_DENIED")
        if not is_handoff_job_id(job["id"]):
            raise PermissionError("HANDOFF_JOB_REQUIRED")
        if type(producer_host) is not str or type(producer_worker) is not str:
            raise PermissionError("PRODUCER_PIN_REQUIRED")
        job, envelope = dict(job), json.loads(canonical(envelope))
        with conn.transaction():
            _owner_only(conn)
            worker, fence, ctx, recovery_pin = self._load_live_dispatched(conn, job)
            if (producer_host, producer_worker) == (ctx["host"], ctx["worker"]):
                raise PermissionError("DISTINCT_PRODUCER_REQUIRED")
            producer_pin = self._pin_for(conn, producer_host, producer_worker, ctx)
            if producer_pin == recovery_pin:
                raise PermissionError("DISTINCT_PRODUCER_REQUIRED")
            d = digest(envelope)
            verify(job, ctx, recovery_pin, envelope, dict(
                id=job["id"], request_digest=job["request_digest"],
                state="complete", context=ctx, receipt_digest=d,
            ))
            ev = verify_handoff_evidence(
                job, ctx, envelope, evidence, producer_pin, recovery_pin
            )
            ctx_json = json.dumps(ctx)
            conn.execute(
                "INSERT INTO general_lab_queue.receipt_v2 VALUES (%s,%s::jsonb,%s::jsonb)",
                (job["id"], ctx_json, json.dumps(envelope)),
            )
            conn.execute(
                """
                INSERT INTO general_lab_queue.handoff_evidence_v2 (
                    id, context, checkpoint_sha256, ack_sha256, result_sha256,
                    envelope_sha256, producer_key_sha256, recovery_key_sha256,
                    evidence, signature
                ) VALUES (%s,%s::jsonb,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
                """,
                (
                    job["id"],
                    ctx_json,
                    ev["checkpoint_sha256"],
                    ev["ack_sha256"],
                    ev["result_sha256"],
                    ev["envelope_sha256"],
                    ev["producer_key_sha256"],
                    ev["recovery_key_sha256"],
                    json.dumps(ev["evidence"]),
                    ev["signature"],
                ),
            )
            if conn.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                            (job["id"], worker, fence, d)).fetchone() != (True,):
                raise PermissionError("COMMIT_DENIED")
        _dedicated(conn)
        return "V2_HANDOFF_COMMITTED"


def readback_handoff_v2(
    reader,
    job,
    *,
    producer_host,
    producer_worker,
    producer_public,
    recovery_public,
    expected_context=None,
):
    """Independent READ ONLY confirmation readback of both receipt_v2 and handoff_evidence_v2.

    Used after commit or after an uncertain commit/crash without retrying any write.
    """
    if type(job) is not dict or job != request(job["id"], job["case"]):
        raise PermissionError("JOB_DENIED")
    if not is_handoff_job_id(job["id"]):
        raise PermissionError("HANDOFF_JOB_REQUIRED")
    reader.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    reader.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
    job_row = reader.execute(
        "SELECT state, fence, receipt_digest, lease_until IS NULL "
        "FROM general_lab_queue.job WHERE id=%s",
        (job["id"],),
    ).fetchone()
    if job_row is None:
        raise PermissionError("JOB_NOT_FOUND")
    state, fence, receipt_digest_db, lease_cleared = job_row
    if state != "complete" or lease_cleared is not True:
        raise PermissionError("HANDOFF_NOT_COMMITTED")
    saved = reader.execute(
        """
        SELECT l.context, l.proof, r.envelope, p_rec.public_key, p_prod.public_key,
               e.checkpoint_sha256, e.ack_sha256, e.result_sha256, e.envelope_sha256,
               e.producer_key_sha256, e.recovery_key_sha256, e.evidence, e.signature
          FROM general_lab_queue.lease_v2 l
          JOIN general_lab_queue.receipt_v2 r
            ON r.id = l.id AND r.context = l.context
          JOIN general_lab_queue.handoff_evidence_v2 e
            ON e.id = l.id AND e.context = l.context
          JOIN general_lab_queue.executor_pin_v2 p_rec
            ON p_rec.host = l.context->>'host' AND p_rec.worker = l.context->>'worker'
          JOIN general_lab_queue.executor_pin_v2 p_prod
            ON p_prod.host = %s AND p_prod.worker = %s
         WHERE l.id = %s AND l.fence = %s
        """,
        (producer_host, producer_worker, job["id"], fence),
    ).fetchone()
    if saved is None:
        raise PermissionError("HANDOFF_EVIDENCE_MISSING")
    (
        ctx,
        proof,
        envelope,
        rec_pin_db,
        prod_pin_db,
        cp_sha,
        ack_sha,
        res_sha,
        env_sha,
        prod_key_sha,
        rec_key_sha,
        ev_frame,
        ev_sig,
    ) = saved
    if expected_context is not None and canonical(ctx) != canonical(expected_context):
        raise PermissionError("LEASE_CONTEXT_DENIED")
    if bytes(rec_pin_db) != recovery_public or bytes(prod_pin_db) != producer_public:
        raise PermissionError("PIN_MISMATCH")
    if receipt_digest_db != digest(envelope):
        raise PermissionError("RECEIPT_DIGEST_MISMATCH")
    verify_proof(job, ctx, recovery_public, bytes(proof))
    receipt_status = verify(
        job,
        ctx,
        recovery_public,
        envelope,
        {
            "id": job["id"],
            "request_digest": job["request_digest"],
            "state": "complete",
            "context": ctx,
            "receipt_digest": receipt_digest_db,
        },
    )
    evidence_status = verify_persisted_evidence(
        job,
        ctx,
        envelope,
        {
            "checkpoint_sha256": cp_sha,
            "ack_sha256": ack_sha,
            "result_sha256": res_sha,
            "envelope_sha256": env_sha,
            "producer_key_sha256": prod_key_sha,
            "recovery_key_sha256": rec_key_sha,
            "evidence": ev_frame,
            "signature": bytes(ev_sig),
        },
        producer_public,
        recovery_public,
    )
    return {
        "state": state,
        "fence": fence,
        "context": ctx,
        "receipt_digest": receipt_digest_db,
        "ack_sha256": ack_sha,
        "checkpoint_sha256": cp_sha,
        "receipt_status": receipt_status,
        "evidence_status": evidence_status,
    }
