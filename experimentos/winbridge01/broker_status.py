"""Private host candidate: signed admission + scoped read-only queue projection.

No live grants, credentials, network endpoint or MCP exposure are installed.
A trusted host supplies its own broker, job ownership map and read connection.
The admission receipt is not a worker receipt or proof of Windows execution.
"""
import json
import re
from types import MappingProxyType
from hashlib import sha256

from core.colony_postgres_broker import Broker, canonical
from contract import request, OPERATION

CAPABILITY = "winbridge.status"
STATES = {"queued", "leased", "dispatched", "uncertain", "complete"}
HEX = re.compile(r"[0-9a-f]{64}")
WORKER = re.compile(r"lab-[a-z0-9][a-z0-9-]{0,59}")
QUERY = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")


def reservation(query_id, job_id, case):
    if type(query_id) is not str or not QUERY.fullmatch(query_id):
        raise ValueError("INVALID_QUERY")
    job = request(job_id, case)
    digest = sha256(canonical(["winbridge-status-v1", query_id, job])).hexdigest()
    return {"key": "winbridge-status." + query_id, "version": 1,
            "value": "status-v1-" + digest}


def project(job, row):
    if type(row) is not tuple or len(row) != 7:
        raise PermissionError("QUEUE_READBACK_DENIED")
    ident, digest, operation, state, fence, receipt, worker = row
    if (ident != job["id"] or digest != job["request_digest"] or operation != OPERATION
            or type(state) is not str or state not in STATES or type(fence) is not int
            or not 0 <= fence <= 2**63-1
            or (state == "queued") != (fence == 0)
            or (state == "queued") != (worker is None)
            or (worker is not None and (type(worker) is not str or not WORKER.fullmatch(worker)))
            or (state == "complete") != (receipt is not None)
            or (receipt is not None and (type(receipt) is not str or not HEX.fullmatch(receipt)))):
        raise PermissionError("QUEUE_READBACK_DENIED")
    return {"id": ident, "request_digest": digest, "state": state, "fence": fence,
            "receipt_digest": receipt, "worker": worker}


class StatusGateway:
    """Construct only in the sealed private host. Empty grants deny everything."""

    def __init__(self, broker, queue_connect, *, authorized_jobs=None):
        if type(broker) is not Broker or not callable(queue_connect):
            raise PermissionError("HOST_REQUIRED")
        self._broker, self._seal, self._connect = broker, broker.seal, queue_connect
        bindings = {} if authorized_jobs is None else dict(authorized_jobs)
        for (actor, job_id), case in bindings.items():
            broker.registry.context("read", actor, plugin=CAPABILITY)
            request(job_id, case)
        self._jobs = MappingProxyType(bindings)

    def read_v2(self, signed, query_id, job_id, case):
        if self._broker.seal != self._seal:
            raise PermissionError("GENERATION_CHANGED")
        frozen = json.loads(canonical(signed))
        expected = reservation(query_id, job_id, case)
        job = request(job_id, case)
        p = self._broker.prepare(frozen)
        if (p["action"] != "put_memory" or p["args"] != expected
                or self._jobs.get((p["actor"], job_id)) != case):
            raise PermissionError("SIGNED_SCOPE_DENIED")
        self._broker.registry.context("read", p["actor"], plugin=CAPABILITY)
        record = self._broker.execute(frozen)
        r = record["receipt"]
        if (self._broker.seal != self._seal or r["repeated"] is not False
                or r["request_sha256"] != p["request_sha256"] or r["agent_id"] != p["actor"]
                or r["session_id"] != p["session"] or r["generation"] != p["generation"]
                or r["action"] != "put_memory" or r["subject"] != expected["key"]
                or record["data"] != {"key": expected["key"], "version": 1}):
            raise PermissionError("ADMISSION_DENIED")
        # Separate read-only connection: this code never grants access.
        with self._connect() as conn:
            conn.autocommit = False
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                cur.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
                cur.execute("SET LOCAL statement_timeout TO '5s'")
                cur.execute("SELECT current_database(), current_user, session_user")
                if cur.fetchone() != ("general_lab", "general_winbridge_reader", "general_winbridge_reader"):
                    raise PermissionError("QUEUE_READER_DENIED")
                cur.execute("SELECT id, request_digest, operation, state, fence, receipt_digest, worker "
                            "FROM general_lab_queue.job WHERE id=%s", (job_id,))
                data = project(job, cur.fetchone())
                context_record = None
                cur.execute("""
                    SELECT l.context, r.envelope, l.proof, p.public_key
                    FROM general_lab_queue.receipt_v2 r
                    JOIN general_lab_queue.lease_v2 l ON r.id=l.id AND r.context=l.context
                    JOIN general_lab_queue.executor_pin_v2 p ON p.active
                        AND p.host=l.context->>'host' AND p.worker=l.context->>'worker'
                        AND p.epoch=l.context->>'epoch' AND p.seal=l.context->>'seal'
                        AND p.queue_instance=l.context->>'queue_instance'
                        AND p.generation::text=l.context->>'generation'
                    WHERE r.id=%s
                """, (job_id,))
                found = cur.fetchone()
                if (data["state"] == "complete") != (found is not None):
                    raise PermissionError("V2_REQUIRED")
                if found is not None:
                    context, envelope, proof, pinned = found
                    if (type(context) is not dict or context.get("seal") != self._seal
                            or context.get("epoch") != self._broker.auth.epoch
                            or type(context.get("generation")) is not int
                            or context["generation"] != p["generation"]):
                        raise PermissionError("RECEIPT_EPOCH_DENIED")
                    context_record = {"context": context, "envelope": envelope,
                                      "proof": proof, "pinned": pinned}
        if self._broker.seal != self._seal:
            raise PermissionError("GENERATION_CHANGED")
        return {"scope": "LAB_BROKER_ADMISSION_QUEUE_READBACK", "admission": r,
                "snapshot": data, "context_record": context_record, "worker_authenticated": False,
                "windows_execution_proven": False, "operational_go": False}
