"""Transporte e recibos. Nunca enviar mensagens ou anexos recebidos às IAs."""

import csv
import hashlib
import inspect
import json
import re
import threading
import time
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import VERSION
from .lote import sha

ALLOWED = frozenset(
    {
        "servicodados.ibge.gov.br",
        "download.inep.gov.br",
        "www.gov.br",
        "articlemeta.scielo.org",
        "dadosabertos.capes.gov.br",
        "api.openalex.org",
        "api.crossref.org",
        "data.inpe.br",
        "api-publica.datajud.cnj.jus.br",
        "www.iomat.mt.gov.br",
    }
)
_trace = ContextVar("trace")
_crossref = threading.Lock()
_last_cross = 0.0


class Failure(Exception):
    """Somente códigos públicos. Nunca propagar o corpo de erros do servidor."""


def require(condition, code="esquema_inesperado"):
    if not condition:
        raise Failure(code)


def code_ibge(code):
    require(
        isinstance(code, str) and re.fullmatch(r"[1-5][0-9]{6}", code),
        "codigo_ibge_invalido",
    )
    return code


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, "inteiro_fora_do_intervalo")
    return value


def topic(text):
    require(
        isinstance(text, str)
        and len(text) <= 100
        and len(text.strip()) >= 2
        and re.fullmatch(r"[\w ,().\-á-úÁ-Ú]+", text)
        and sum(c.isdigit() for c in text) < 7
        and not re.search(
            r"(?:sk|gh[pousr]|github_pat|Bearer)[ _-]", text, re.IGNORECASE
        ),
        "use_apenas_tema_publico",
    )
    return text.strip()


def now():
    return datetime.now(UTC).isoformat()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _fetch(request, limit, timeout):
    with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        raw = response.read(limit + 1)
        require(len(raw) <= limit, "resposta_grande")
        return response.status, raw, response.headers


def get(
    url, query=None, *, headers=None, body=None, cap=3_000_000, timeout=30, span=None
):
    """Endpoints definidos no código. Nenhuma URL fornecida pelo usuário."""
    global _last_cross
    parts = urlsplit(url)
    require(
        parts.scheme == "https"
        and parts.netloc in ALLOWED
        and not parts.query
        and not parts.fragment,
        "origem_bloqueada",
    )
    if body is not None or (headers or {}).get("Authorization"):
        require(parts.netloc == "api-publica.datajud.cnj.jus.br", "post_bloqueado")
    h = {
        "User-Agent": "GENERAL-Fontes44/0.1 (https://github.com/edmilsonalmeida-ai/general-comandante/issues/44)",
        "Accept-Encoding": "identity",
        **(headers or {}),
    }
    if span:
        h["Range"] = f"bytes={span[0]}-{span[1]}"
    target = url + ("?" + urlencode(query) if query else "")
    request = Request(target, headers=h, data=body)
    entry = {
        "origem": url,
        "metodo": request.get_method(),
        "consulta_sha256": sha(query or {}),
        "utc": now(),
        "http": None,
    }
    if body:
        entry["corpo_sha256"] = hashlib.sha256(body).hexdigest()
    _trace.get().append(entry)
    try:
        if parts.netloc == "api.crossref.org":
            with _crossref:
                time.sleep(max(0, 1.1 - (time.monotonic() - _last_cross)))
                _last_cross = time.monotonic()
                status, raw, meta = _fetch(request, cap, timeout)
        else:
            status, raw, meta = _fetch(request, cap, timeout)
    except HTTPError as exc:
        entry["http"] = exc.code
        raise Failure("http_" + str(exc.code)) from None
    except (OSError, HTTPException):
        raise Failure("rede_ou_timeout") from None
    entry.update(http=status, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    if span:
        start, end = span
        entry["intervalo"] = [start, end]
        require(
            status == 206
            and len(raw) == end - start + 1
            and re.fullmatch(
                f"bytes {start}-{end}/[0-9]+", meta.get("Content-Range", "")
            ),
            "intervalo_invalido",
        )
        entry["tamanho_arquivo"] = int(meta["Content-Range"].split("/")[-1])
    else:
        require(status == 200, "http_inesperado")
    return raw


def api(url, query=None, **opts):
    def unique(pairs):
        result = dict(pairs)
        require(len(pairs) == len(result), "json_duplicado")
        return result

    raw = get(url, query, **opts)
    return json.loads(
        raw,
        object_pairs_hook=unique,
        parse_constant=lambda _: require(False, "numero_nao_finito"),
    )


def tool(name):
    def register(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            bound = inspect.signature(fn).bind(*args, **kwargs)
            bound.apply_defaults()
            trace = []
            token = _trace.set(trace)
            receipt = {
                "missao": "GENERAL-DADOS-PESQUISA-001",
                "versao": VERSION,
                "operacao": name,
                "utc": now(),
                "fontes": trace,
                "custo_usd": None,
            }
            try:
                receipt["entrada_sha256"] = sha(bound.arguments)
                data = fn(*args, **kwargs)
                receipt["resultado_sha256"] = sha(data)
                result = {"status": "OK", "dados": data}
            except Failure as exc:
                result = {"status": "INCONCLUSIVO", "motivo": str(exc)}
            except (
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                UnicodeError,
                OverflowError,
                RecursionError,
                csv.Error,
            ):
                result = {"status": "INCONCLUSIVO", "motivo": "formato_invalido"}
            finally:
                _trace.reset(token)
            receipt["status"] = result["status"]
            receipt["fim_utc"] = now()
            receipt["recibo_sha256"] = sha(receipt)
            result["recibo"] = receipt
            return result

        call.name44 = name
        return call

    return register
