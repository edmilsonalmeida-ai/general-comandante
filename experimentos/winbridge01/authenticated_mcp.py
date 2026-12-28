"""Private LAB-only MCP gateway and worker-receipt contract.

The transport itself is not an identity. Each call requires the existing signed
broker admission. Worker keys are pinned by the trusted host, never by MCP input.
No enrollment, dispatch, filesystem access, or remote deployment.
"""
import json
import re
from hashlib import sha256
from types import MappingProxyType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_postgres_broker import canonical
from broker_status import StatusGateway
from contract import request

DOMAIN = "general-winbridge-worker-receipt-v1"
NAME = "winbridge_status_authenticated"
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


def server(gateway, *, queue_instance, host_pins):
    """V2 only: persisted receipt, host-pinned public key; no caller receipt or fallback."""
    import asyncio
    from mcp import types
    from mcp.server.lowlevel import Server
    from receipt_context_v2 import verify

    if type(gateway) is not StatusGateway:
        raise PermissionError("HOST_REQUIRED")
    if (type(queue_instance) is not str or not re.fullmatch(r"[0-9a-f]{64}", queue_instance)
            or queue_instance == "0"*64):
        raise PermissionError("INSTANCE_PIN_REQUIRED")
    pins = MappingProxyType(dict(host_pins))
    if not pins or any(type(k) is not tuple or len(k) != 2
                       or any(type(s) is not str for s in k)
                       or type(v) is not bytes or len(v) != 32 for k,v in pins.items()):
        raise PermissionError("HOST_PINS_REQUIRED")
    app = Server("general-winbridge-authenticated-lab")
    schema = {"type": "object", "additionalProperties": False,
              "required": ["signed", "query_id", "job_id", "case"],
              "properties": {"signed": {"type": "object"},
                             "query_id": {"type": "string", "maxLength": 48},
                             "job_id": {"type": "string", "maxLength": 84},
                             "case": {"type": "string", "enum": ["d3_canary", "independent_canary"]}}}

    @app.list_tools()
    async def tools():
        return [types.Tool(name=NAME, description="Signed LAB status read; V2 persisted receipt only. Writes audit reservation. No dispatch.",
                           inputSchema=schema,
                           annotations={"readOnlyHint": False, "destructiveHint": False,
                                        "idempotentHint": False, "openWorldHint": False})]

    def invoke_private(name, args):
        base = {"operational_go": False, "windows_execution_proven": False, "dispatched": False}
        try:
            if (name != NAME or type(args) is not dict or set(args) != set(schema["required"])
                    or len(canonical(args)) > 8192):
                raise ValueError
            out = gateway.read_v2(args["signed"], args["query_id"], args["job_id"], args["case"])
            snap, record = out["snapshot"], out["context_record"]
            status = "NOT_VERIFIED"
            if snap["state"] == "complete":
                if record is None:
                    raise PermissionError("V2_REQUIRED")
                ctx = record["context"]
                if (ctx.get("queue_instance") != queue_instance
                        or ctx.get("worker") != snap["worker"]
                        or ctx.get("fence") != snap["fence"]):
                    raise PermissionError("LEASE_CONTEXT_DENIED")
                pin = pins.get((ctx.get("host"), ctx.get("worker")))
                if pin is None:
                    raise PermissionError("HOST_PIN_DENIED")
                status = verify(request(args["job_id"], args["case"]), ctx, pin,
                                record["envelope"],
                                {k: snap[k] for k in ("id", "request_digest", "state", "receipt_digest")}
                                | {"context": ctx})
            elif record is not None:
                raise PermissionError("UNEXPECTED_COMPLETION")
            return dict(base, ok=True, admission_authenticated=True, snapshot=snap,
                        worker_receipt_status=status)
        except Exception:
            return dict(base, ok=False, error="DENIED_OR_UNAVAILABLE")

    @app.call_tool(validate_input=False)
    async def invoke(name, arguments):
        out = await asyncio.to_thread(invoke_private, name, arguments)
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(out))],
                                    structuredContent=out, isError=not out["ok"])

    return app
