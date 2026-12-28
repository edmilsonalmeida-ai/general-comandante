"""Private LAB-only MCP gateway and worker-receipt contract.

The transport itself is not an identity. Each call requires the existing signed
broker admission. Worker keys are pinned by the trusted host, never by MCP input.
No enrollment, dispatch, filesystem access, or remote deployment.
"""
import json
import re
from types import MappingProxyType

from core.colony_postgres_broker import canonical
from broker_status import StatusGateway
from contract import request
from lease_v2_candidate import verify_proof

NAME = "winbridge_status_authenticated"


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
                if pin is None or record["pinned"] != pin:
                    raise PermissionError("HOST_PIN_DENIED")
                job = request(args["job_id"], args["case"])
                verify_proof(job, ctx, pin, record["proof"])
                status = verify(job, ctx, pin,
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
