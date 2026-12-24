"""One private MCP endpoint for GENERAL LAB. No provider or broker access."""
import asyncio

from .lote import canon
from .servidor import catalog, safe_call


def bundle_server():
    from mcp import types
    from mcp.server.lowlevel import Server

    app = Server("general-fontes44-lab")

    @app.list_tools()
    async def tools():
        return [types.Tool(**schema) for schema in catalog()]

    @app.call_tool(validate_input=False)
    async def invoke(name, arguments):
        # The remote bundle never receives a capability allowing provider network.
        result = await asyncio.to_thread(safe_call, name, arguments, approved=frozenset())
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=canon(result).decode())],
            structuredContent=result,
            isError=not result["ok"],
        )

    return app


async def main():
    from mcp.server.stdio import stdio_server

    app = bundle_server()
    async with stdio_server() as (reader, writer):
        await app.run(reader, writer, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
