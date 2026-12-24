"""Piloto textual, sem cliente de API ou despacho."""

import json

from .lote import CASOS, DESAFIOS, question, sha

EXPECTED = {
    k: "SIM" if k in {"K2", "V5", "Z4", "P9", "B2", "R3", "F8"} else "NAO"
    for k in CASOS
}


def strict(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("campo_duplicado")
        return obj

    def invalid(_):
        raise ValueError("numero_invalido")

    if not isinstance(raw, (str, bytes)) or len(raw) > 128_000:
        raise ValueError("tamanho_invalido")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def score(raw, challenge=None):
    if challenge is not None and challenge not in DESAFIOS:
        raise ValueError("desafio_invalido")
    doc = strict(raw)
    keys = {"itens", "controle"} if challenge else {"itens"}
    if type(doc) is not dict or set(doc) != keys or type(doc["itens"]) is not dict:
        raise ValueError("formato_invalido")
    if challenge and (
        type(doc["controle"]) is not str
        or not 12 <= len(doc["controle"].strip()) <= 300
    ):
        raise ValueError("controle_invalido")
    if set(doc["itens"]) != set(CASOS):
        raise ValueError("lote_incompleto")
    errors = []
    for code, item in doc["itens"].items():
        if (
            type(item) is not list
            or len(item) != 2
            or item[0] not in ("SIM", "NAO")
            or not isinstance(item[1], str)
            or not 8 <= len(item[1].strip()) <= 160
        ):
            raise ValueError("decisao_invalida")
        if item[0] != EXPECTED[code]:
            errors.append(code)
    return {
        "acertos": len(CASOS) - len(errors),
        "total": len(CASOS),
        "divergencias": sorted(errors),
        "sha256_lote": sha(CASOS),
        "sha256_gabarito": sha(EXPECTED),
        "sha256_resposta": sha(doc),
        "desafio": challenge,
        "homologado": False,
        "escopo": "Pontuação textual. Exige revisão das razões e prova de origem.",
    }


def preparar(desafio=""):
    if desafio and desafio not in DESAFIOS:
        raise ValueError("desafio_invalido")
    return {
        "prompt": question(desafio or None),
        "origem": "piloto_sintetico_14",
        "enviado": False,
    }
