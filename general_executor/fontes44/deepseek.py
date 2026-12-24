"""Avaliação L4 restrita a casos sintéticos. A autoridade de gasto é externa."""

import json
import os
import re
from datetime import UTC, datetime
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .lote import CASOS, DESAFIOS, canon, question, sha

EXPECTED = {
    k: "SIM" if k in {"K2", "V5", "Z4", "P9", "B2", "R3", "F8"} else "NAO"
    for k in CASOS
}
MODEL = "deepseek-flash"
URL = "https://api.deepseek.com/chat/completions"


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


def preparar(desafio: str = "") -> dict[str, object]:
    """Produz a solicitação L4 sintética. Não envia nem consome créditos."""
    if desafio != "" and desafio not in DESAFIOS:
        raise ValueError("desafio_invalido")
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": question(desafio or None)}],
        "thinking": {"type": "disabled"},
        "max_tokens": 2048,
        "stream": False,
        "response_format": {"type": "json_object"},
    }


def conferir(resposta: str, desafio: str = "") -> dict[str, object]:
    """Confere o JSON de uma avaliação. Nunca autentica autoria ou cobrança."""
    return score(resposta, desafio or None)


def parse_api(raw, challenge=None):
    doc = strict(raw)
    if (
        doc["model"] != MODEL
        or len(doc["choices"]) != 1
        or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,160}", doc["id"])
    ):
        raise ValueError("origem_invalida")
    choice = doc["choices"][0]
    if choice["finish_reason"] != "stop" or choice["message"]["role"] != "assistant":
        raise ValueError("resposta_incompleta")
    usage = doc["usage"]
    prompt, output, total = [
        usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    ]
    if (
        any(type(v) is not int or v <= 0 for v in (prompt, output, total))
        or prompt + output != total
        or output > 2048
    ):
        raise ValueError("consumo_invalido")
    raw_answer = choice["message"]["content"]
    result = score(raw_answer, challenge)
    return {
        **result,
        "provider_id": doc["id"],
        "modelo": doc["model"],
        "prompt_tokens": prompt,
        "completion_tokens": output,
        "custo_usd": None,
        "utc": datetime.now(UTC).isoformat(),
    }, strict(raw_answer)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _post(data, key):
    request = Request(
        URL,
        data=data,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    with build_opener(_NoRedirect()).open(request, timeout=75) as response:
        if response.status != 200:
            raise ValueError("resposta_http_invalida")
        return response.read(128001)


def dispatch(authority, challenge=None):
    """Somente para host autenticado. Sem exposição em CLI, MCP ou CI.

    reserve_once deve vincular a reserva durável aos bytes, à rodada, à
    missão, ao teto e ao solicitante. Em falha, o host mantém a reserva.
    record_usage armazena o uso para conciliação, sem presumir custo pago.
    """
    key = os.getenv("GENERAL_DEEPSEEK_API_KEY")
    if (
        not key
        or authority is None
        or not callable(getattr(authority, "record_usage", None))
    ):
        raise PermissionError("host_ou_credencial_ausente")
    payload = preparar(challenge or "")
    data = canon(payload)
    stage = "contestacao" if challenge else "avaliacao"
    ticket = authority.reserve_once("GENERAL-DADOS-PESQUISA-001", stage, data)
    if not isinstance(ticket, str) or not ticket.strip():
        raise PermissionError("sem_reserva")
    try:
        receipt, answer = parse_api(_post(data, key), challenge)
        receipt["sha256_envio"] = sha(payload)
        if authority.record_usage(ticket, receipt) is not True:
            raise RuntimeError("baixa_pendente")
        return receipt, answer
    except Exception:  # noqa: BLE001 - suprimir dados privados do host ou provedor.
        raise RuntimeError("reserva_pendente_conciliar_sem_reenvio") from None
