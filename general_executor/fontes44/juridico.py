"""Consultas públicas sem expor partes ou textos de publicações."""

import os
import re
import shutil
import subprocess
import unicodedata

from .base import Failure, api, get, integer, require, tool, topic
from .lote import canon

DOEMT = "https://www.iomat.mt.gov.br/portal/edicoes/download/"
TJMT = "https://api-publica.datajud.cnj.jus.br/api_publica_tjmt/_search"


def _normalize(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


@tool("diario_mt_paginas")
def diario(edicao_id: int, termo: str) -> dict[str, object]:
    """Localiza termo literal no PDF do DOE-MT pelo ID interno da IOMAT. Retorna páginas."""
    needle = _normalize(topic(termo))
    require(len(needle) >= 2, "termo_invalido")
    program = shutil.which("pdftotext")
    require(program, "instale_poppler_pdftotext")
    link = DOEMT + str(integer(edicao_id, 1, 999999))
    raw = get(link, cap=24_000_000, timeout=90)
    require(raw.startswith(b"%PDF-") and b"%%EOF" in raw[-4096:], "pdf_invalido")
    try:
        run = subprocess.run(
            [program, "-enc", "UTF-8", "-layout", "-", "-"],
            check=False,
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=30,
            env={
                k: v
                for k, v in os.environ.items()
                if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "LANG", "TMP", "TEMP"}
            },
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Failure("falha_extracao_pdf") from None
    require(run.returncode == 0 and len(run.stdout) < 40_000_000, "falha_extracao_pdf")
    pages = run.stdout.decode().removesuffix("\f").split("\f")
    empty = [i for i, page in enumerate(pages, 1) if not page.strip()]
    require(len(empty) < len(pages), "pdf_sem_texto_pesquisavel")
    hits = [i for i, page in enumerate(pages, 1) if needle in _normalize(page)]
    return {
        "id_iomat": edicao_id,
        "url": link,
        "total_paginas": len(pages),
        "paginas_com_termo": hits,
        "paginas_sem_texto": empty,
        "nota": "Busca textual em páginas físicas do PDF, sem OCR. Conferir a edição e o ato na origem.",
    }


@tool("datajud_tjmt")
def datajud(classe: int, ano: int, mes: int) -> dict[str, object]:
    """Total de registros públicos no TJMT por classe processual e mês. Não consulta partes."""
    integer(classe, 1, 999999)
    integer(ano, 1990, 2026)
    integer(mes, 1, 12)
    key = os.getenv("DATAJUD_API_KEY", "")
    require(re.fullmatch(r"[a-zA-Z0-9+/=_-]{16,256}", key), "chave_publica_cnj_ausente")
    start = f"{ano}{mes:02d}01000000"
    until = f"{ano + (mes == 12)}{mes % 12 + 1:02d}01000000"
    filters = [
        {"term": {"classe.codigo": classe}},
        {"range": {"dataAjuizamento": {"gte": start, "lt": until}}},
    ]
    payload = {
        "size": 0,
        "track_total_hits": True,
        "query": {"bool": {"filter": filters}},
    }
    data = api(
        TJMT,
        headers={"Authorization": "APIKey " + key, "Content-Type": "application/json"},
        body=canon(payload),
        timeout=90,
    )
    shards = data["_shards"]
    require(
        data["timed_out"] is False
        and shards["failed"] == 0
        and shards["total"] == shards["successful"] > 0
        and not data.get("terminated_early"),
        "busca_parcial",
    )
    count = data["hits"]["total"]
    require(
        count["relation"] == "eq"
        and type(count["value"]) is int
        and count["value"] >= 0
        and data["hits"]["hits"] == [],
        "contagem_inconclusiva",
    )
    return {
        "tribunal": "TJMT",
        "codigo_classe": classe,
        "mes": mes,
        "ano": ano,
        "registros_indexados": count["value"],
        "nota": "Contagem do índice público por data de ajuizamento. Não certifica inexistência de processo.",
    }
