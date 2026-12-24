"""Produção brasileira. Não fornece o texto integral do trabalho."""

import html
import re

from .base import api, integer, require, tool, topic

SCIELO = "https://articlemeta.scielo.org/api/v1/article/"
CAPES = "https://dadosabertos.capes.gov.br/api/3/action/datastore_search"
BTD2024 = "87133ba7-ac99-4d87-966e-8f580bc96231"


@tool("scielo_periodico")
def periodico(issn: str, limite: int = 5, inicio: int = 0) -> dict[str, object]:
    """Lista identificadores na SciELO Brasil por ISSN, com paginação por deslocamento."""
    require(
        isinstance(issn, str) and re.fullmatch(r"[0-9]{4}-[0-9]{3}[0-9X]", issn),
        "issn_invalido",
    )
    data = api(
        SCIELO + "identifiers/",
        {
            "collection": "scl",
            "issn": issn,
            "limit": integer(limite, 1, 20),
            "offset": integer(inicio, 0, 100000),
        },
    )
    meta = data["meta"]
    require(meta["filter"]["code_title"] == issn and meta["offset"] == inicio)
    require(type(data["objects"]) is list and len(data["objects"]) <= limite)
    docs = []
    for r in data["objects"]:
        require(r["collection"] == "scl" and r["code"].startswith("S" + issn))
        docs.append({"pid": r["code"], "processamento": r["processing_date"]})
    return {
        "issn": issn,
        "colecao": "SciELO Brasil",
        "inicio": inicio,
        "total_indice": meta["total"],
        "documentos": docs,
        "nota": "Data de processamento pode diferir da publicação.",
    }


@tool("scielo_documento")
def documento(pid: str) -> dict[str, object]:
    """Obtém título, ano, tipo e DOI quando disponível pelo PID SciELO Brasil."""
    require(
        isinstance(pid, str)
        and re.fullmatch(r"S[0-9]{4}-[0-9]{3}[0-9X][0-9A-Za-z]{13,20}", pid),
        "pid_invalido",
    )
    item = api(SCIELO, {"code": pid, "collection": "scl"}, cap=6_000_000)
    require(item["code"] == pid and item["collection"] == "scl", "pid_divergente")
    art = item["article"]
    titles = [
        {
            "idioma": v.get("l"),
            "titulo": html.unescape(re.sub("<[^>]+>", "", v["_"]))[:600],
        }
        for v in art["v12"]
        if v["_"].strip()
    ]
    require(titles, "sem_titulo")
    doi = next(
        (v["_"] for v in art.get("v237", []) if v.get("_", "").startswith("10.")), None
    )
    return {
        "pid": pid,
        "titulos": titles,
        "ano": item["publication_year"],
        "tipo": item["document_type"],
        "doi": doi,
        "colecao": "SciELO Brasil",
    }


@tool("capes_teses")
def teses(tema: str, limite: int = 5, inicio: int = 0) -> dict[str, object]:
    """Busca tema público no catálogo de teses e dissertações CAPES, ano-base 2024."""
    fields = (
        "AN_BASE",
        "ID_PRODUCAO_INTELECTUAL",
        "NM_PRODUCAO",
        "NM_SUBTIPO_PRODUCAO",
        "NM_GRAU_ACADEMICO",
        "SG_ENTIDADE_ENSINO",
        "SG_UF_IES",
    )
    data = api(
        CAPES,
        {
            "resource_id": BTD2024,
            "q": topic(tema),
            "limit": integer(limite, 1, 20),
            "offset": integer(inicio, 0, 100000),
            "fields": ",".join(fields),
        },
    )
    require(
        data["success"] is True and data["result"]["resource_id"] == BTD2024,
        "recurso_capes",
    )
    rows = data["result"]["records"]
    require(type(rows) is list and len(rows) <= limite)
    found = []
    for item in rows:
        require(
            str(item["AN_BASE"]) == "2024"
            and item["NM_PRODUCAO"]
            and item["ID_PRODUCAO_INTELECTUAL"]
        )
        found.append(
            dict(
                zip(
                    ("ano", "id", "titulo", "tipo", "grau", "ies", "uf"),
                    [item[k] for k in fields],
                )
            )
        )
    return {
        "catalogo": "CAPES BTD 2024",
        "recurso": BTD2024,
        "inicio": inicio,
        "trabalhos": found,
        "nota": "Busca no registro. O catálogo não garante acesso ao texto.",
    }
