"""Real SDK stdio smoke test. No broker, Windows host, provider or credentials."""
import asyncio
import importlib.metadata
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from contract import _digest


async def check():
    if importlib.metadata.version("mcp") != "1.29.0":
        raise RuntimeError("SDK_PIN_MISMATCH")
    here = Path(__file__).resolve().parent
    params = StdioServerParameters(command=sys.executable,
                                   args=[str(here / "mcp_candidate.py")],
                                   cwd=str(here))
    async with asyncio.timeout(45):
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                init = await session.initialize()
                assert init.serverInfo.name == "general-winbridge-offline"
                tools = (await session.list_tools()).tools
                assert {t.name for t in tools} == {
                    "winbridge_prepare", "winbridge_verify_snapshot"}
                assert all(t.annotations.readOnlyHint for t in tools)
                for i, case in enumerate(("d3_canary", "independent_canary")):
                    result = await session.call_tool("winbridge_prepare",
                        {"job_id": f"g26-mcp-{i}", "case": case})
                    assert not result.isError
                    out = result.structuredContent
                    assert out["mode"] == "OFFLINE_ONLY" and not out["dispatched"]
                    job = out["data"]
                    receipt = {"id": job["id"], "request_digest": job["request_digest"],
                               "fence": 1, "result": "synthetic_readback_ok"}
                    snapshot = {"state": "complete", "fence": 1,
                                "receipt_digest": _digest(receipt)}
                    args = {"job": job, "receipt": receipt, "queue_status": snapshot}
                    verify = await session.call_tool("winbridge_verify_snapshot", args)
                    assert not verify.isError
                    assert verify.structuredContent["data"] == "CONTENT_MATCH_ONLY"
                    assert verify.structuredContent["authenticated"] is False
                    denied = await session.call_tool("winbridge_verify_snapshot",
                        dict(args, receipt=dict(receipt, fence=2)))
                    assert denied.isError
                blocked = await session.call_tool("winbridge_submit", {})
                assert blocked.isError
                extra = await session.call_tool("winbridge_prepare",
                    {"job_id": "g26-denied", "case": "d3_canary", "command": "denied"})
                assert extra.isError
    print("WINBRIDGE_MCP_STDIO_PASS sdk=1.29.0 cases=2 tools=2 negatives=4 authenticated=false dispatched=false")


if __name__ == "__main__":
    asyncio.run(check())
