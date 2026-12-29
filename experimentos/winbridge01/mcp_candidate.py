"""WINBRIDGE-01 B04: offline MCP candidate. No queue, credentials or host I/O."""
import json
from contract import CASES, check_receipt, request

PREPARE = "winbridge_prepare"
VERIFY = "winbridge_verify_snapshot"
MAX_BYTES = 4096


def _object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def catalog():
    job_id = {"type": "string", "pattern": "^g26-[a-z0-9][a-z0-9-]{0,79}$"}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    case = {"type": "string", "enum": sorted(CASES)}
    fence = {"type": "integer", "minimum": 1, "maximum": 2**63-1}
    specs = [
        (PREPARE, "Prepare synthetic request; never submit it.",
         _object({"job_id": job_id, "case": case})),
        (VERIFY, "Compare supplied snapshots only; no authenticated readback.",
         _object({"job": _object({"id": job_id, "operation": {"const": "synthetic_readback"},
                                  "case": case, "request_digest": digest}),
                  "receipt": _object({"id": job_id, "request_digest": digest, "fence": fence,
                                      "result": {"const": "synthetic_readback_ok"}}),
                  "queue_status": _object({"state": {"const": "complete"}, "fence": fence,
                                           "receipt_digest": digest})})),
    ]
    return [{"name": name, "description": desc, "inputSchema": schema,
             "annotations": {"readOnlyHint": True, "destructiveHint": False,
                             "idempotentHint": True, "openWorldHint": False}}
            for name, desc, schema in specs]


def call(name, arguments):
    base = {"mode": "OFFLINE_ONLY", "authenticated": False,
            "dispatched": False, "operational_go": False}
    try:
        if type(name) is not str or type(arguments) is not dict:
            raise ValueError
        encoded = json.dumps(arguments, ensure_ascii=True, allow_nan=False)
        if len(encoded) > MAX_BYTES:
            raise ValueError
        if name == PREPARE and set(arguments) == {"job_id", "case"}:
            data = request(arguments["job_id"], arguments["case"])
        elif name == VERIFY and set(arguments) == {"job", "receipt", "queue_status"}:
            data = check_receipt(arguments["job"], arguments["receipt"], arguments["queue_status"])
        else:
            raise ValueError
        return dict(base, ok=True, data=data)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return dict(base, ok=False, error="INVALID_REQUEST_OR_SNAPSHOT")


def server():
    # Same SDK pattern as GENERAL Fontes44; SDK is an optional host dependency.
    from mcp import types
    from mcp.server.lowlevel import Server

    app = Server("general-winbridge-offline")

    @app.list_tools()
    async def tools():
        return [types.Tool(**spec) for spec in catalog()]

    @app.call_tool(validate_input=False)
    async def invoke(name, arguments):
        out = call(name, arguments)
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(out))],
                                    structuredContent=out, isError=not out["ok"])

    return app


async def serve():
    from mcp.server.stdio import stdio_server
    app = server()
    async with stdio_server() as (read, write):
        await app.run(read, write, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(serve())
