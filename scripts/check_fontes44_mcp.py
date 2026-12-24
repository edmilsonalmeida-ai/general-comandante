"""Smoke tests for all seven installed stdio servers, with no network."""

import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {
    "territorio": ("ibge_municipality_get", {"municipality": 5107040}),
    "educacao": ("inep_tdi_2025", {}),
    "ciencia": ("capes_catalogo", {}),
    "bibliometria": ("comparar_doi", {"doi": "10.1000/abc"}),
    "ambiente": ("inpe_prodes", {}),
    "juridico": ("iomat_edicoes", {"dia": "2026-12-14", "diario": 1}),
    "deepseek": ("deepseek_preparar", {}),
}


async def check(entry):
    name = entry["name"]
    group = name.removeprefix("general-")
    directory = ROOT / "plugins" / name
    assert entry["source"] == {"source": "local", "path": "./plugins/" + name}
    assert (
        json.loads((directory / "plugin.json").read_text(encoding="utf-8"))["name"]
        == name
    )
    spec = json.loads((directory / "mcp.json").read_text(encoding="utf-8"))[
        "mcpServers"
    ]
    conf = {
        "type": "stdio",
        "command": "general-fontes44",
        "args": ["mcp", "--grupo", group],
    }
    assert spec == {name: conf}
    params = StdioServerParameters(
        command=conf["command"], args=conf["args"], cwd=str(directory)
    )
    async with (
        stdio_client(params) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        tools = (await session.list_tools()).tools
        ids = {tool.name for tool in tools}
        trial, args = SAMPLES[group]
        assert trial in ids and all(t.annotations.readOnlyHint for t in tools)
        result = await session.call_tool(trial, args)
        if group == "territorio":
            assert (
                result.isError and result.structuredContent["error"] == "live_disabled"
            )
        else:
            assert (
                not result.isError
                and result.structuredContent["result"]["rede"] is False
            )
        blocked = await session.call_tool("datajud_tjmt", {})
        assert blocked.isError
        print("OK", name, sorted(ids))
        return ids


async def main():
    market = json.loads(
        (ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8")
    )
    assert len(market["plugins"]) == len(SAMPLES) == 7
    ids = await asyncio.gather(*(check(e) for e in market["plugins"]))
    assert sum(map(len, ids)) == len(set.union(*ids)) == 16


if __name__ == "__main__":
    asyncio.run(main())
