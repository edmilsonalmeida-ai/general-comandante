"""Edições fixas e verificáveis do Censo Escolar e do Fundeb."""

import csv
import hashlib
import io
import re
import tempfile
import time
import zlib
from decimal import Decimal

from .base import Failure, code_ibge, get, require, tool

INEP = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2025_.zip"
FNDE = (
    "https://www.gov.br/fnde/pt-br/acesso-a-informacao/acoes-e-programas/"
    "financiamento/fundeb/2026-1/publicacoes-2026/3-publicacoes/"
    "1-receita-total-do-fundeb-por-ente-federado-p-11.csv/@@download/file"
)
# Diretório central da edição V2 de 31/07/2026. Membro ZIP_STORED.
MEMBER = b"microdados_censo_escolar_2025_v2/dados/Tabela_Escola_2025_V2.csv"
HEADER, START, LENGTH, CRC = 97271187, 97271281, 141425160, 2605014845
INDICATORS = (
    "IN_AGUA_POTAVEL",
    "IN_BIBLIOTECA",
    "IN_SALA_LEITURA",
    "IN_LABORATORIO_CIENCIAS",
    "IN_LABORATORIO_INFORMATICA",
    "IN_QUADRA_ESPORTES",
    "IN_SALA_ATENDIMENTO_ESPECIAL",
)
NETWORKS = {"1": "federal", "2": "estadual", "3": "municipal", "4": "privada"}


def _download_school(fd):
    header = get(INEP, span=(HEADER, START - 1), cap=1024)
    require(
        header[:4] == b"PK\x03\x04"
        and header[8:10] == b"\0\0"
        and header[30:] == MEMBER,
        "edicao_inep_alterada",
    )
    crc, digest = 0, hashlib.sha256()
    deadline = time.monotonic() + 540
    for pos in range(START, START + LENGTH, 2_000_000):
        require(time.monotonic() < deadline, "tempo_total_inep")
        end = min(pos + 2_000_000, START + LENGTH) - 1
        # Um novo GET de intervalo é seguro. Nunca repetir inferências pagas.
        try:
            block = get(INEP, span=(pos, end), cap=2_000_000)
        except Failure as exc:
            if str(exc) not in ("http_503", "http_502", "http_504", "rede_ou_timeout"):
                raise
            time.sleep(2)
            block = get(INEP, span=(pos, end), cap=2_000_000)
        crc = zlib.crc32(block, crc)
        digest.update(block)
        fd.write(block)
    require(fd.tell() == LENGTH and crc == CRC, "csv_inep_incompleto")
    require(
        digest.hexdigest()
        == "f737d25dc5e80879e08f868d06d55f2bc1178cbb893dc14589a2123151f5b523",
        "edicao_inep_alterada",
    )
    fd.seek(0)
    return digest.hexdigest()


def _count(rows, codigo):
    reader = csv.reader(rows, delimiter=";")
    fields = next(reader, [])
    mandatory = {
        "NU_ANO_CENSO",
        "CO_MUNICIPIO",
        "CO_ENTIDADE",
        "TP_DEPENDENCIA",
        "TP_SITUACAO_FUNCIONAMENTO",
        *INDICATORS,
    }
    require(
        mandatory.issubset(fields) and len(fields) == len(set(fields)), "cabecalho_inep"
    )
    idx = fields.index("CO_MUNICIPIO")
    seen, counts = set(), {}
    for row in reader:
        if not row:
            continue
        require(len(row) == len(fields), "linha_inep_incompleta")
        if row[idx] != codigo:
            continue
        item = dict(zip(fields, row))
        require(
            item["NU_ANO_CENSO"] == "2025"
            and item["TP_SITUACAO_FUNCIONAMENTO"] in ("1", "2", "3")
        )
        if item["TP_SITUACAO_FUNCIONAMENTO"] != "1":
            continue
        school = item["CO_ENTIDADE"]
        require(school and school not in seen, "escola_duplicada_ou_sem_codigo")
        seen.add(school)
        group = NETWORKS[item["TP_DEPENDENCIA"]]
        if group not in counts:
            counts[group] = {
                "escolas": 0,
                **{k: {"sim": 0, "nao": 0, "ausente": 0} for k in INDICATORS},
            }
        counts[group]["escolas"] += 1
        for field in INDICATORS:
            value = item[field].strip()
            require(value in ("1", "0", ""), "categoria_inep_inesperada")
            counts[group][field][{"1": "sim", "0": "nao", "": "ausente"}[value]] += 1
    require(seen, "sem_escolas_ativas_no_recorte")
    return {
        "ano": 2025,
        "codigo": codigo,
        "edicao": "V2",
        "redes": counts,
        "escolas_ativas": len(seen),
        "unidade": "escola em funcionamento",
        "nota": "Redes sem registros não aparecem. Ausente não equivale a não.",
    }


@tool("inep_escolas")
def escolas(codigo: str) -> dict[str, object]:
    """Conta escolas ativas e sete indicadores por rede em 2025. Lê 141 MB do INEP."""
    code_ibge(codigo)
    with tempfile.TemporaryFile() as fd:
        digest = _download_school(fd)
        with io.TextIOWrapper(fd, encoding="latin-1", newline="") as rows:
            return {**_count(rows, codigo), "csv_sha256": digest}


def _brl(value):
    value = value.strip()
    if value in ("-", ""):
        return None
    require(
        re.fullmatch(r"(?:[0-9]{1,3}(?:\.[0-9]{3})*|[0-9]+),[0-9]{2}", value),
        "valor_invalido",
    )
    return str(Decimal(value.replace(".", "").replace(",", ".")))


@tool("fnde_fundeb")
def fundeb(codigo: str) -> dict[str, object]:
    """Consulta a previsão de receita por ente na 3ª publicação do Fundeb 2026."""
    code_ibge(codigo)
    raw = get(FNDE)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    require(
        "Receita total prevista do Fundeb 2026" in text[:1600]
        and "11, de 28 de Agosto de 2026" in text[:1600],
        "edicao_fnde_divergente",
    )
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    expected = [
        "UF",
        "Código IBGE",
        "Entidade",
        "Receita da contribuição de estados e municípios ao Fundeb",
        "Complementação VAAF",
        "Complementação VAAT",
        "Complementação VAAR",
        "Complementação da União Total",
        "Total das receitas previstas",
    ]
    require(
        any([" ".join(v.split()) for v in r] == expected for r in rows[:20]),
        "cabecalho_fnde",
    )
    found = [r for r in rows if len(r) > 1 and r[1].strip() == codigo]
    require(len(found) == 1 and len(found[0]) == 9, "ente_ausente_ou_ambiguo")
    row = found[0]
    nums = [_brl(value) for value in row[3:]]
    require(nums[-1] is not None, "previsao_indisponivel")
    return {
        "codigo": codigo,
        "uf": row[0],
        "ente": row[2],
        "ano": 2026,
        "unidade": "BRL",
        "edicao": "3ª publicação, Portaria MEC/MF 11 de 28/08/2026",
        "tipo": "Receita prevista. Não comprova transferência ou pagamento.",
        **dict(
            zip(
                (
                    "contribuicao",
                    "vaaf",
                    "vaat",
                    "vaar",
                    "complementacao",
                    "total_previsto",
                ),
                nums,
            )
        ),
    }
