"""Shared CLI/MCP dispatch. Only the two #54 territory operations have network code."""

import hashlib
import json
from dataclasses import asdict
from datetime import date

from core import br_science_catalog44 as ciencia
from general_executor import connectors_ambiental44 as ambiente
from general_executor import connectors_biblio44 as biblio
from general_executor import connectors_educacao44 as educacao
from general_executor import connectors_legal44 as legal
from general_executor import tools_registry44 as territory
from general_executor.public_get44 import ConnectorError, municipality_code

from . import deepseek
from .lote import DESAFIOS, canon

LIMIT = 2_400_000
GROUPS = {
    "territorio": tuple(territory.TOOLS),
    "educacao": ("inep_tdi_2025", "fnde_catalogo"),
    "ciencia": ("capes_catalogo", "scielo_identificadores"),
    "bibliometria": ("crossref_doi", "openalex_doi", "comparar_doi"),
    "ambiente": ("mapbiomas_catalogo", "inpe_prodes", "inpe_deter"),
    "juridico": ("iomat_diarios", "iomat_edicoes"),
    "deepseek": ("deepseek_preparar", "deepseek_conferir"),
}
NAMES = {n: group for group, names in GROUPS.items() for n in names}
EDU = {
    "inep_tdi_2025": (educacao.INEP_URL, "inep_tdi_2025"),
    "fnde_catalogo": (educacao.FNDE_URL, "fnde_catalogue"),
}
ENV = {
    "mapbiomas_catalogo": (ambiente.MAP, "mapbiomas"),
    "inpe_prodes": (ambiente.PRODES, "prodes"),
    "inpe_deter": (ambiente.DETER, "deter"),
}
SCI = {
    "capes_catalogo": (ciencia.PLANS[0], ciencia.parse_capes_package),
    "scielo_identificadores": (
        ciencia.PLANS[3],
        ciencia.parse_scielo_identifiers_fixture,
    ),
}
DESCRIPTIONS = {
    "inep_tdi_2025": "INEP, distorção idade-série de 2025. Só catálogo, sem baixar ZIP.",
    "fnde_catalogo": "FNDE, programas e dados abertos. Não certifica pagamentos.",
    "capes_catalogo": "CAPES, catálogo de teses e dissertações de 2021 a 2024.",
    "scielo_identificadores": "SciELO Brasil, ISSN 2179-0892, amostra de 2025.",
    "crossref_doi": "Crossref, metadados de um DOI.",
    "openalex_doi": "OpenAlex, metadados de um DOI.",
    "comparar_doi": "Compara dois registros do mesmo DOI e preserva divergências.",
    "mapbiomas_catalogo": "MapBiomas, catálogo da Coleção 11.",
    "inpe_prodes": "INPE PRODES, monitoramento anual da supressão.",
    "inpe_deter": "INPE DETER, alertas diários.",
    "iomat_diarios": "IOMAT, diários de Mato Grosso. Sem pesquisa de pessoas.",
    "iomat_edicoes": "IOMAT, catálogo de edições de uma data. Diário 1 ou 5.",
    "deepseek_preparar": "Prepara 14 casos sintéticos do piloto, sem envio.",
    "deepseek_conferir": "Pontua o JSON do piloto, sem verificar autoria ou cobrança.",
}


def _string(limit):
    return {"type": "string", "minLength": 1, "maxLength": limit}


def _schema(name):
    properties, required = {}, []
    if name in territory.TOOLS:
        return next(t for t in territory.manifest()["tools"] if t["name"] == name)
    if name in EDU or name in ENV:
        properties["html"] = _string(
            educacao.MAX_BYTES if name in EDU else ambiente.MAX_BYTES
        )
    elif name in SCI or name in GROUPS["juridico"]:
        properties["json"] = _string(legal.MAX_BYTES)
        if name == "iomat_edicoes":
            properties.update(
                diario={"type": "integer", "enum": [1, 5]},
                dia={"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
            )
            required.extend(["diario", "dia"])
    elif name in GROUPS["bibliometria"]:
        properties["doi"] = _string(272)
        required.append("doi")
        if name == "comparar_doi":
            properties.update(
                crossref=_string(biblio.MAX_BYTES), openalex=_string(biblio.MAX_BYTES)
            )
        else:
            properties["json"] = _string(biblio.MAX_BYTES)
    elif name in GROUPS["deepseek"]:
        properties["desafio"] = {"type": "string", "enum": list(DESAFIOS)}
        if name == "deepseek_conferir":
            properties["resposta"] = _string(128_000)
            required.append("resposta")
    else:
        raise ValueError("tool_not_registered")
    note = (
        ""
        if name in GROUPS["deepseek"]
        else " Sem rede. Retorna o endereço oficial ou analisa uma cópia pública fornecida."
    )
    return {
        "name": name,
        "description": DESCRIPTIONS[name] + note,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }


def catalog(group=None):
    if group is not None and group not in GROUPS:
        raise ValueError("invalid_group")
    return [_schema(n) for n, g in NAMES.items() if group is None or g == group]


def _validate(name, args, group):
    if (
        type(name) is not str
        or name not in NAMES
        or (group is not None and group != NAMES[name])
    ):
        raise ValueError("tool_not_registered")
    spec = _schema(name)["inputSchema"]
    fields = spec["properties"]
    if (
        type(args) is not dict
        or set(args) - fields.keys()
        or set(spec["required"]) - args.keys()
    ):
        raise ValueError("invalid_arguments")
    for k, x in args.items():
        field = fields[k]
        if field["type"] == "integer":
            if type(x) is not int:
                raise ValueError("invalid_integer")
        elif type(x) is not str or not 1 <= len(x) <= field.get("maxLength", 64):
            raise ValueError("invalid_string")
        if "enum" in field and x not in field["enum"]:
            raise ValueError("invalid_choice")
    if len(canon(args)) > LIMIT:
        raise ValueError("limit")
    if name in territory.TOOLS:
        municipality_code(args["municipality"])
    if "doi" in args:
        biblio.normalize_doi(args["doi"])
    if name == "comparar_doi" and ("crossref" in args) != ("openalex" in args):
        raise ValueError("both_records_required")
    if "dia" in args:
        day = date.fromisoformat(args["dia"])
        if day.isoformat() != args["dia"]:
            raise ValueError("invalid_day")
        legal.request_editions(args["diario"], day)


def _offline(name, a):
    if name == "deepseek_preparar":
        return deepseek.preparar(**a)
    if name == "deepseek_conferir":
        return deepseek.score(a["resposta"], a.get("desafio"))
    if name in EDU or name in ENV:
        url, method = (EDU if name in EDU else ENV)[name]
        if "html" not in a:
            return {"enderecos": [url]}
        response, driver = (
            (educacao.CatalogueResponse, educacao.EducationCataloguesLab)
            if name in EDU
            else (ambiente.Response, ambiente.EnvironmentalCataloguesLab)
        )
        body = a["html"].encode("utf-8")
        host = driver(
            transport=lambda endpoint: response(
                endpoint, 200, "text/html; charset=utf-8", body
            )
        )
        return asdict(getattr(host, method)())
    if name in SCI:
        plan, parser = SCI[name]
        if "json" not in a:
            return {"enderecos": [plan.url], "plano": asdict(plan)}
        raw = a["json"]
        if len(raw.encode()) > legal.MAX_BYTES:
            raise ValueError("limit")
        return {
            "fonte": plan.url,
            "sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "projecao": asdict(parser(load_json(raw))),
        }
    if name in GROUPS["juridico"]:
        params = (a["diario"], date.fromisoformat(a["dia"])) if "dia" in a else ()
        req = legal.request_editions(*params) if params else legal.request_diaries()
        if "json" not in a:
            return {"enderecos": [req.url]}
        client = legal.LegalCatalogLab(
            fixture_transport=lambda r: legal.HttpSnapshot(
                r.url, 200, "application/json", a["json"].encode(), 0, "identity"
            )
        )
        return asdict(client.editions(*params) if params else client.diaries())
    if name in GROUPS["bibliometria"]:
        providers = {
            "crossref_doi": ["crossref"],
            "openalex_doi": ["openalex"],
            "comparar_doi": ["crossref", "openalex"],
        }[name]
        doi = biblio.normalize_doi(a["doi"])
        if len(a) == 1:
            return {
                "doi": doi,
                "enderecos": [biblio.singleton_url(p, doi) for p in providers],
            }

        def parse(provider):
            raw = a["json" if len(providers) == 1 else provider].encode()
            client = biblio.BiblioLab(
                fixture_transport=lambda url: biblio.RawResponse(
                    url, 200, "application/json", raw
                )
            )
            return client.lookup(provider, doi)

        records = [parse(p) for p in providers]
        return asdict(
            biblio.combine_same_doi(*records) if len(records) == 2 else records[0]
        )
    raise ValueError("tool_not_registered")


def load_json(raw):
    def _invalid(_):
        raise ValueError("invalid_number")

    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError("duplicate")
        return d

    if len(raw) > LIMIT:
        raise ValueError("limit")
    value = json.loads(raw, object_pairs_hook=unique, parse_constant=_invalid)
    if len(canon(value)) > LIMIT:
        raise ValueError("limit")
    return value


def call(name, args, *, group=None, approved=frozenset()):
    _validate(name, args, group)
    host = territory.ToolRegistry(approved=approved)
    if name in territory.TOOLS:
        return host.call(name, args)
    result = _offline(name, args)
    mode = (
        "piloto_textual"
        if name in GROUPS["deepseek"]
        else ("plano" if "enderecos" in result else "copia_local_sem_origem_verificada")
    )
    return {"modo": mode, "rede": False, "dados": result}


def safe_call(name, args, **policy):
    try:
        return {"ok": True, "result": call(name, args, **policy)}
    except ConnectorError as exc:
        return {"ok": False, "error": str(exc)}
    except (
        ValueError,
        TypeError,
        RuntimeError,
        OverflowError,
        LookupError,
        AttributeError,
        AssertionError,
    ):
        return {"ok": False, "error": "invalid_input_or_snapshot"}


def server(group, approved=frozenset()):
    from asyncio import to_thread

    from mcp import types
    from mcp.server.lowlevel import Server

    territory.ToolRegistry(approved=approved)
    if group not in GROUPS or (approved and group != "territorio"):
        raise ValueError("invalid_policy")
    app = Server("general-" + group)

    @app.list_tools()
    async def tools():
        return [types.Tool(**schema) for schema in catalog(group)]

    @app.call_tool(validate_input=False)
    async def invoke(name, arguments):
        # Strict checks in _validate avoid numeric coercion. Never reflect payload in errors.
        out = await to_thread(
            safe_call, name, arguments, group=group, approved=approved
        )
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=canon(out).decode())],
            structuredContent=out,
            isError=not out["ok"],
        )

    return app


async def serve(group, approved):
    from mcp.server.stdio import stdio_server

    app = server(group, approved)
    async with stdio_server() as (read, write):
        await app.run(read, write, app.create_initialization_options())
