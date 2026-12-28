"""Trusted-owner LAB candidate. No live grants or executor authentication.

Reserve a context while the queue holds a live lease; only the owner can call
these functions. Never infer authorization from a worker-supplied identity.
The caller must use an independently authenticated host pin and a trusted
connection. No actual dispatch or external side effects.
"""
import json
from secrets import token_hex
from types import MappingProxyType

from contract import request
from receipt_context_v2 import frame, verify, digest


class LeaseAuthority:
    def __init__(self, *, epoch, seal, instance, generation, host_pins):
        self.epoch, self.seal, self.instance, self.generation = epoch, seal, instance, generation
        self.pins = MappingProxyType(dict(host_pins))
        if not self.pins or any(type(v) is not bytes or len(v) != 32 for v in self.pins.values()):
            raise PermissionError("PIN_REQUIRED")

    def _guard(self, conn):
        if conn.execute("SELECT current_database()").fetchone() != ("general_lab",):
            raise PermissionError("LAB_REQUIRED")

    def reserve(self, conn, job, *, host, worker, fence):
        if job != request(job["id"],job["case"]) or (host,worker) not in self.pins:
            raise PermissionError("LEASE_SCOPE_DENIED")
        ctx = dict(epoch=self.epoch,seal=self.seal,queue_instance=self.instance,
                   host=host,worker=worker,lease_nonce=token_hex(32),
                   generation=self.generation,fence=fence)
        frame(job,ctx)
        with conn.transaction():
            self._guard(conn)
            row = conn.execute("SELECT request_digest,operation,state,worker,fence,"
                               "lease_until>clock_timestamp() FROM general_lab_queue.job "
                               "WHERE id=%s FOR UPDATE",(job["id"],)).fetchone()
            if row != (job["request_digest"],job["operation"],"leased",worker,fence,True):
                raise PermissionError("LEASE_NOT_LIVE")
            conn.execute("INSERT INTO general_lab_queue.lease_v2 VALUES (%s,%s,%s::jsonb)",
                         (job["id"],fence,json.dumps(ctx)))
        return ctx

    def complete(self, conn, job, envelope):
        if job != request(job["id"],job["case"]):
            raise PermissionError("JOB_DENIED")
        with conn.transaction():
            self._guard(conn)
            row = conn.execute("SELECT request_digest,operation,state,worker,fence,"
                               "lease_until>clock_timestamp() FROM general_lab_queue.job "
                               "WHERE id=%s FOR UPDATE",(job["id"],)).fetchone()
            if row is None or row[:3] != (job["request_digest"],job["operation"],"dispatched") or row[5] is not True:
                raise PermissionError("COMPLETION_NOT_LIVE")
            worker,fence = row[3:5]
            saved = conn.execute("SELECT context FROM general_lab_queue.lease_v2 "
                                 "WHERE id=%s AND fence=%s",(job["id"],fence)).fetchone()
            if saved is None:
                raise PermissionError("PRE_EFFECT_LEASE_REQUIRED")
            ctx = saved[0]
            if (ctx.get("worker") != worker or ctx.get("fence") != fence
                    or ctx.get("epoch") != self.epoch or ctx.get("seal") != self.seal
                    or ctx.get("queue_instance") != self.instance
                    or ctx.get("generation") != self.generation):
                raise PermissionError("LEASE_CONTEXT_DENIED")
            pin = self.pins.get((ctx.get("host"),worker))
            d = digest(envelope)
            verify(job,ctx,pin,envelope,dict(id=job["id"],request_digest=job["request_digest"],
                    state="complete",context=ctx,receipt_digest=d))
            conn.execute("INSERT INTO general_lab_queue.receipt_v2 VALUES (%s,%s::jsonb,%s::jsonb)",
                         (job["id"],json.dumps(ctx),json.dumps(envelope)))
            if conn.execute("SELECT general_lab_queue.complete(%s,%s,%s,%s)",
                            (job["id"],worker,fence,d)).fetchone() != (True,):
                raise PermissionError("COMMIT_DENIED")
        return "V2_FIXTURE_COMMITTED"
