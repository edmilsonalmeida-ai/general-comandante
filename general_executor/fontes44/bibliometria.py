"""Metadados públicos e resolução conservadora por DOI."""

import re

from .base import api, integer, require, tool, topic


def doi(value):
    if not value:
        return None
    key = re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
        "",
        value.strip(),
        flags=re.IGNORECASE,
    ).lower()
    return key if re.fullmatch(r"10\.[0-9]{4,9}/[^\s]{1,500}", key) else None


def _count(value):
    require(value is None or (type(value) is int and value >= 0), "citacoes_invalidas")
    return value


def _alex(tema, limite, pagina):
    data = api(
        "https://api.openalex.org/works",
        {
            "search": topic(tema),
            "per_page": integer(limite, 1, 20),
            "page": integer(pagina, 1, 50),
            "select": "id,doi,title,publication_year,cited_by_count,is_retracted",
        },
    )
    rows = data["results"]
    require(
        type(rows) is list and len(rows) <= limite and data["meta"]["page"] == pagina
    )
    result = []
    for x in rows:
        require(re.fullmatch(r"https://openalex.org/W[0-9]+", x["id"]))
        require(x["title"] is None or isinstance(x["title"], str), "titulo_invalido")
        require(type(x["is_retracted"]) is bool, "retracao_invalida")
        result.append(
            {
                "fonte": "OpenAlex",
                "id": x["id"],
                "doi": doi(x["doi"]),
                "titulo": x["title"],
                "ano": x["publication_year"],
                "citacoes": _count(x["cited_by_count"]),
                "retratado": x["is_retracted"],
            }
        )
    return {
        "pagina": pagina,
        "obras": result,
        "cota_informada_usd": data["meta"].get("cost_usd"),
        "nota": "Uso da cota pública. O custo da cota não comprova cobrança.",
    }


def _cross(tema, limite, pagina, scielo):
    require(type(scielo) is bool)
    base = "https://api.crossref.org/" + ("prefixes/10.1590/" if scielo else "")
    data = api(
        base + "works",
        {
            "query.bibliographic": topic(tema),
            "rows": integer(limite, 1, 20),
            "offset": (integer(pagina, 1, 50) - 1) * limite,
        },
    )
    require(data["status"] == "ok" and data["message-type"] == "work-list")
    rows = data["message"]["items"]
    require(type(rows) is list and len(rows) <= limite)
    result = []
    for x in rows:
        titles = x.get("title")
        require(
            titles is None
            or (isinstance(titles, list) and all(isinstance(t, str) for t in titles)),
            "titulo_invalido",
        )
        key = doi(x["DOI"])
        require(key and (not scielo or key.startswith("10.1590/")), "doi_divergente")
        date = x.get("issued", {}).get("date-parts") or []
        result.append(
            {
                "fonte": "Crossref",
                "id": key,
                "doi": key,
                "titulo": (x.get("title") or [None])[0],
                "tipo": x.get("type"),
                "ano": date[0][0] if date and date[0] else None,
                "citacoes": _count(x.get("is-referenced-by-count")),
            }
        )
    return {
        "pagina": pagina,
        "obras": result,
        "recorte": "Prefixo 10.1590. Cobertura parcial da SciELO."
        if scielo
        else "Índice Crossref",
    }


@tool("openalex_obras")
def openalex(tema: str, limite: int = 5, pagina: int = 1) -> dict[str, object]:
    """Pesquisa obras por tema público no OpenAlex, com sinalização de retratação."""
    return _alex(tema, limite, pagina)


@tool("crossref_obras")
def crossref(
    tema: str, limite: int = 5, pagina: int = 1, prefixo_scielo: bool = False
) -> dict[str, object]:
    """Busca bibliográfica no Crossref. O filtro SciELO seleciona o prefixo 10.1590."""
    return _cross(tema, limite, pagina, prefixo_scielo)


def _merge(rows):
    groups = {}
    for row in rows:
        key = row["doi"] or (row["fonte"], row["id"])
        group = groups.setdefault(key, {"doi": row["doi"], "registros": []})
        group["registros"].append(row)
    return list(groups.values())


@tool("bibliometria_comparar")
def comparar(tema: str, limite: int = 5) -> dict[str, object]:
    """Agrupa a primeira página de cada índice por DOI e mantém contagens separadas."""
    a = _alex(tema, limite, 1)
    b = _cross(tema, limite, 1, False)
    return {
        "obras": _merge(a["obras"] + b["obras"]),
        "cota_openalex_usd": a["cota_informada_usd"],
        "nota": "Amostra por índice, sem somar citações. Sem DOI, não unir por semelhança.",
    }
