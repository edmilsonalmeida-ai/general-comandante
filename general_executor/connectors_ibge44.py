"""Own IBGE adapters for GENERAL #44, disabled by default (LAB only).

Two narrow public aggregate GET operations; no agent enrolment, provider key,
broker dispatch, mutable cache, paid calls, or automatic network retries.
The caller must be an authorized trusted LAB host separately; live=True does
not prove actor/session authentication. Fixture receipts cannot claim live.
"""
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
import json
import re
from time import monotonic
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


VERSION = "ibge44-v1.1"
MAX_BYTES = 65_536
TIMEOUT_SECONDS = 15
TABLE = 4714
VARIABLE = 93
YEAR = 2022
# Censo 2022, segunda apuração nacional (rever em futura versão se revisado).
# https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Populacao_e_domicilios_Primeiros_resultados/Resultados_da_2a_apuracao_20231027/POP2022_Municipios_Primeiros_Resultados_20231222.pdf#page=1
MAX_POPULATION_2022 = 203_080_756
UF = {
    11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO",
    21: "MA", 22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL",
    28: "SE", 29: "BA", 31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR",
    42: "SC", 43: "RS", 50: "MS", 51: "MT", 52: "GO", 53: "DF",
}
LOCAL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios/"
SIDRA = "https://apisidra.ibge.gov.br/values/t/4714/n6/"
SIDRA_END = "/v/93/p/2022"
ALLOWED = re.compile(
    r"(https://servicodados\.ibge\.gov\.br/api/v1/localidades/municipios/|"
    r"https://apisidra\.ibge\.gov\.br/values/t/4714/n6/)([0-9]{7})(/v/93/p/2022)?\Z", re.ASCII
)
SIDRA_FIELDS = frozenset({"NC", "NN", "MC", "MN", "V", "D1C", "D1N", "D2C", "D2N", "D3C", "D3N"})
SIDRA_HEADER = {
    "NC": "Nível Territorial (Código)", "NN": "Nível Territorial",
    "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida",
    "V": "Valor", "D1C": "Município (Código)", "D1N": "Município",
    "D2C": "Variável (Código)", "D2N": "Variável",
    "D3C": "Ano (Código)", "D3N": "Ano",
}
# SIDRA API help, "Caracteres especiais": https://apisidra.ibge.gov.br/home/ajuda
# Censo 2022 conventions: https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102161.pdf#page=5
# Preserve the exact source token and its meaning. Never map missing/suppressed to zero.
SYMBOLS = {
    "-": (0, "zero_exact"),
    "0": (0, "zero_calculated_or_rounded"),
    "-0": (0, "zero_rounded_negative"),
    "..": (None, "not_applicable"),
    "...": (None, "unavailable"),
    "X": (None, "suppressed"),
    "x": (None, "suppressed"),
}


class ConnectorError(RuntimeError):
    """Public error code only; do not propagate raw provider bodies or credentials."""


def _municipality(code):
    if (type(code) is not int or not 1_000_000 <= code <= 9_999_999
            or code // 100_000 not in UF):
        raise ConnectorError("invalid_municipality")
    return code


def _label(value):
    if type(value) is not str or not value or value != value.strip() or len(value) > 200 or not value.isprintable():
        raise ConnectorError("invalid_label")
    return value


def _allowed(url):
    if type(url) is not str:
        raise ConnectorError("endpoint_not_allowed")
    match = ALLOWED.fullmatch(url)
    if not match:
        raise ConnectorError("endpoint_not_allowed")
    prefix, code, suffix = match.groups()
    _municipality(int(code))
    if (prefix == LOCAL and suffix is not None) or (prefix == SIDRA and suffix != SIDRA_END):
        raise ConnectorError("endpoint_not_allowed")


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite JSON constant")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class RawResponse:
    url: str
    status: int
    content_type: str
    body: bytes
    encoding: str = "identity"


@dataclass(frozen=True)
class Evidence:
    adapter_version: str
    operation: str
    source_url: str
    captured_at_utc: str
    status_code: int
    transport: str
    request_sha256: str
    raw_sha256: str
    normalized_sha256: str
    raw_bytes: int
    cost_mode: str


@dataclass(frozen=True)
class Municipality:
    code: int
    name: str
    uf_code: int
    uf: str


@dataclass(frozen=True)
class Population2022:
    municipality_code: int
    municipality_name: str
    source_table: int
    source_variable: int
    year: int
    unit: str
    status: str
    count: int | None
    source_symbol: str | None
    label_status: str


@dataclass(frozen=True)
class MunicipalityResult:
    value: Municipality
    evidence: Evidence


@dataclass(frozen=True)
class PopulationResult:
    value: Population2022
    evidence: Evidence


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Reject ALL redirects, including redirects on the same host.
        return None


def _https_get(url):
    _allowed(url)
    request = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity",
                                    "User-Agent": "GENERAL-LAB-IBGE44/1"}, method="GET")
    started = monotonic()
    try:
        with build_opener(_NoRedirect()).open(request, timeout=TIMEOUT_SECONDS) as response:
            encoding = response.headers.get("Content-Encoding", "identity").lower()
            if encoding != "identity":
                raise ConnectorError("unsupported_encoding")
            length = response.headers.get("Content-Length")
            if length is not None and (not re.fullmatch(r"[0-9]{1,12}", length)
                                       or int(length) > MAX_BYTES):
                raise ConnectorError("response_size_limit")
            # Limit bytes and check elapsed time between bounded socket reads.
            # A host watchdog must enforce a hard end-to-end deadline in production.
            chunks, total = [], 0
            while total <= MAX_BYTES:
                if monotonic() - started > TIMEOUT_SECONDS:
                    raise ConnectorError("response_deadline")
                chunk = response.read1(min(8192, MAX_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > MAX_BYTES:
                raise ConnectorError("response_size_limit")
            body = b"".join(chunks)
            if length is not None and len(body) != int(length):
                raise ConnectorError("response_truncated")
            return RawResponse(response.geturl(), response.status,
                               response.headers.get("Content-Type", ""), body, encoding)
    except HTTPError as error:
        raise ConnectorError("http_error_" + str(error.code)) from None
    except (URLError, TimeoutError, OSError, HTTPException):
        raise ConnectorError("transport_failed") from None


def _parse(url, response):
    if type(response) is not RawResponse:
        raise ConnectorError("invalid_transport_result")
    if response.url != url:
        raise ConnectorError("endpoint_mismatch")
    if type(response.status) is not int or response.status != 200:
        raise ConnectorError("http_not_success")
    if (type(response.content_type) is not str
            or response.content_type.split(";", 1)[0].strip().lower() != "application/json"):
        raise ConnectorError("content_type_mismatch")
    if response.encoding != "identity":
        raise ConnectorError("unsupported_encoding")
    if type(response.body) is not bytes or not 0 < len(response.body) <= MAX_BYTES:
        raise ConnectorError("response_size_limit")
    try:
        return json.loads(response.body.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise ConnectorError("invalid_json") from None


def _municipality_value(obj, code):
    if type(obj) is not dict or type(obj.get("id")) is not int or obj["id"] != code:
        raise ConnectorError("municipality_mismatch")
    name = _label(obj.get("nome"))
    states = []
    for region, subregion in (("microrregiao", "mesorregiao"),
                              ("regiao-imediata", "regiao-intermediaria")):
        if obj.get(region) is None:
            continue
        try:
            state = obj[region][subregion]["UF"]
            sid, sigla = state["id"], state["sigla"]
        except (KeyError, TypeError):
            raise ConnectorError("invalid_geography") from None
        if type(sid) is not int or sid != code // 100_000 or sigla != UF[sid]:
            raise ConnectorError("uf_mismatch")
        states.append((sid, sigla))
    if not states:
        raise ConnectorError("missing_uf")
    return Municipality(code, name, *states[0])


def _population_value(obj, code):
    if type(obj) is not list or len(obj) != 2 or obj[0] != SIDRA_HEADER or type(obj[1]) is not dict:
        raise ConnectorError("unexpected_sidra_schema")
    row = obj[1]
    if (set(row) != SIDRA_FIELDS
            or any(type(v) is not str for v in row.values())):
        raise ConnectorError("unexpected_sidra_schema")
    expected = {
        "NC": "6", "NN": "Município", "MC": "45", "MN": "Pessoas", "D1C": str(code),
        "D2C": str(VARIABLE), "D2N": "População residente",
        "D3C": str(YEAR), "D3N": str(YEAR),
    }
    if any(row[k] != v for k, v in expected.items()):
        raise ConnectorError("sidra_dimension_or_unit_mismatch")
    name = _label(row["D1N"])
    if not name.endswith(" (" + UF[code // 100_000] + ")"):
        raise ConnectorError("sidra_uf_mismatch")
    raw = row["V"]
    if raw in SYMBOLS:
        count, status = SYMBOLS[raw]
        symbol = raw
    elif re.fullmatch(r"[1-9][0-9]{0,11}", raw, flags=re.ASCII):
        count, status, symbol = int(raw), "observed", None
        if count > MAX_POPULATION_2022:
            raise ConnectorError("population_exceeds_national_2022_limit")
    else:
        raise ConnectorError("invalid_population_value")
    return Population2022(code, name, TABLE, VARIABLE, YEAR, row["MN"], status, count, symbol,
                          "upstream_only")


class IbgeLab:
    """Narrow host adapter. No request performs transport by default.

    An explicitly configured fixture callback is always labelled fixture.
    Live mode is plain public HTTPS GET and requires explicit host opt-in.
    No method accepts a free-form URL, header, credential or query string.
    """
    def __init__(self, *, live=False, fixture_transport: Callable[[str], RawResponse] | None = None):
        if type(live) is not bool or (live and fixture_transport is not None):
            raise ConnectorError("invalid_transport_policy")
        if fixture_transport is not None and not callable(fixture_transport):
            raise ConnectorError("invalid_transport_policy")
        self._transport = _https_get if live else fixture_transport
        self._mode = "live_http" if live else "fixture"

    def _request(self, url, code, operation, normalize, *, validation_context=None):
        _allowed(url)
        if self._transport is None:
            raise ConnectorError("live_disabled")
        response = self._transport(url)
        obj = _parse(url, response)
        value = normalize(obj, code)
        evidence = Evidence(
            VERSION, operation, url, datetime.now(timezone.utc).isoformat(),
            response.status, self._mode,
            _digest({"operation": operation, "municipality": code, "url": url, "version": VERSION,
                     "validation_context": validation_context}),
            sha256(response.body).hexdigest(), _digest(asdict(value)), len(response.body),
            "unmetered_public_get" if self._mode == "live_http" else "fixture_no_charge",
        )
        return value, evidence

    def municipality(self, code: int) -> MunicipalityResult:
        code = _municipality(code)
        value, evidence = self._request(LOCAL + str(code), code, "ibge.municipality.get", _municipality_value)
        return MunicipalityResult(value, evidence)

    def population_2022(self, code: int, *, expected: Municipality | None = None) -> PopulationResult:
        """Optional caller-supplied, independently validated Localidades value.

        The adapter validates consistency but cannot authenticate that value's
        provenance. A missing comparison is explicit (label_status upstream_only).
        The host should keep both source receipts. No hidden second HTTP call.
        """
        code = _municipality(code)
        reference = None
        if expected is not None:
            if (type(expected) is not Municipality or type(expected.code) is not int
                    or expected.code != code or type(expected.uf_code) is not int
                    or expected.uf_code != code // 100_000 or expected.uf != UF[expected.uf_code]):
                raise ConnectorError("invalid_expected_municipality")
            _label(expected.name)
            reference = asdict(expected)

        def normalize(obj, requested):
            result = _population_value(obj, requested)
            if expected is None:
                return result
            if result.municipality_name != expected.name + " (" + expected.uf + ")":
                raise ConnectorError("sidra_municipality_label_mismatch")
            return replace(result, label_status="matched_supplied_reference")

        value, evidence = self._request(SIDRA + str(code) + SIDRA_END, code,
                                        "sidra.population_2022.get", normalize,
                                        validation_context=reference)
        return PopulationResult(value, evidence)
