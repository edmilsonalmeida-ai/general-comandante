"""Municípios e séries censitárias."""

import re

from .base import api, code_ibge, require, tool

ROOT = "https://servicodados.ibge.gov.br/api/"


@tool("ibge_municipio")
def municipio(codigo: str) -> dict[str, object]:
    """Identifica um município brasileiro pelo código IBGE de sete dígitos."""
    item = api(ROOT + "v1/localidades/municipios/" + code_ibge(codigo))
    require(str(item["id"]) == codigo and item["nome"], "municipio_divergente")
    uf = item["regiao-imediata"]["regiao-intermediaria"]["UF"]
    require(str(uf["id"]) == codigo[:2], "uf_divergente")
    return {
        "codigo": codigo,
        "municipio": item["nome"],
        "uf": uf["sigla"],
        "regiao": uf["regiao"]["nome"],
    }


@tool("sidra_censo")
def censo(codigo: str, variavel: str = "93") -> dict[str, object]:
    """SIDRA 4714, Censo 2022. 93 população, 6318 área, 614 densidade."""
    code_ibge(codigo)
    require(variavel in ("93", "6318", "614"), "variavel_invalida")
    data = api(
        ROOT + "v3/agregados/4714/periodos/2022/variaveis/" + variavel,
        {"localidades": f"N6[{codigo}]"},
    )
    require(
        len(data) == 1 and data[0]["id"] == variavel and data[0]["unidade"],
        "variavel_divergente",
    )
    item = data[0]
    require(
        len(item["resultados"]) == 1 and not item["resultados"][0]["classificacoes"]
    )
    series = item["resultados"][0]["series"]
    require(
        len(series) == 1
        and series[0]["localidade"]["id"] == codigo
        and series[0]["localidade"]["nivel"]["id"] == "N6",
        "municipio_divergente",
    )
    value = series[0]["serie"]["2022"]
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value), "dado_ausente_ou_suprimido")
    units = {
        "93": "pessoas",
        "6318": "quilômetros quadrados",
        "614": "habitante por quilômetro quadrado",
    }
    require(item["unidade"].strip().casefold() == units[variavel], "unidade_invalida")
    if variavel == "93":
        require(
            value.isdigit() and item["unidade"].lower() == "pessoas", "unidade_invalida"
        )
    return {
        "tabela": 4714,
        "ano": 2022,
        "codigo": codigo,
        "local": series[0]["localidade"]["nome"],
        "variavel": item["variavel"],
        "unidade": item["unidade"],
        "valor": value,
    }
