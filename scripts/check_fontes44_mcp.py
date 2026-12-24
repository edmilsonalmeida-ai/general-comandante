"""Confere os sete manifestos e a instalação. Sem rede, exceto com --ibge."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE = Path(__file__).resolve().parents[1]
SAMPLES = {
    "territorio": ("ibge_municipio", {"codigo": "abc"}),
    "educacao": ("inep_escolas", {"codigo": "000"}),
    "ciencia": ("capes_teses", {"tema": "@"}),
    "bibliometria": ("bibliometria_comparar", {"tema": "https://invalid.test"}),
    "ambiente": ("mapbiomas_ponto", {"latitude": -100, "longitude": 500}),
    "juridico": ("datajud_tjmt", {"classe": 7, "ano": 2025, "mes": 13}),
    "deepseek": ("deepseek_preparar", {}),
}


async def check(entry, live):
    directory = BASE / entry["source"]["path"]
    name = entry["name"]
    manifest = json.loads((directory / "plugin.json").read_text(encoding="utf-8"))
    assert name == manifest["name"]
    conf = json.loads((directory / "mcp.json").read_text(encoding="utf-8"))[
        "mcpServers"
    ][name]
    group = name.removeprefix("general-")
    assert conf["type"] == "stdio" and conf["command"] == "general-fontes44"
    assert conf["args"] == ["mcp", "--grupo", group] + (
        ["--incluir-inep"] if group == "educacao" else []
    )
    params = StdioServerParameters(
        command=conf["command"],
        args=conf["args"],
        cwd=str(directory),
        env={
            k: v
            for k, v in os.environ.items()
            if k.upper() in {"HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE"}
        },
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
        assert not result.isError, result.content
        data = result.structuredContent
        assert data["status"] == ("OK" if group == "deepseek" else "INCONCLUSIVO")
        assert data["recibo"]["fontes"] == []
        if live and group == "territorio":
            obj = (
                await session.call_tool("sidra_censo", {"codigo": "5107040"})
            ).structuredContent
            assert obj["status"] == "OK" and obj["dados"]["valor"] == "85146", obj
            print("SIDRA", obj["dados"]["valor"], obj["recibo"]["recibo_sha256"])
        print("OK", name, sorted(ids))
        return ids


async def main(live):
    market = json.loads(
        (BASE / ".agents/plugins/marketplace.json").read_text(encoding="utf-8")
    )
    assert len(market["plugins"]) == len(SAMPLES) == 7
    groups = await asyncio.gather(*(check(e, live) for e in market["plugins"]))
    assert sum(map(len, groups)) == len(set.union(*groups)) == 16


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--ibge", action="store_true", help="Faz uma consulta real ao SIDRA"
    )
    asyncio.run(main(parser.parse_args().ibge))
