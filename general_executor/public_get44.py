"""Shared public GET transport for GENERAL #44. No network by default.

Capability registry is source-reviewed code, not caller-supplied URLs/headers.
Only the two IBGE operations from PR #47 are enrolled in this stack.
Host opt-in is not proof of authenticated actor authority.
"""
from dataclasses import dataclass
from enum import Enum
from http.client import HTTPException
import re
import socket
import ssl
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MAX_BYTES = 65536
TIMEOUT_SECONDS = 15
LOCAL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios/"
SIDRA = "https://apisidra.ibge.gov.br/values/t/4714/n6/"
SIDRA_END = "/v/93/p/2022"
UF = {
    11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO",
    21: "MA", 22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL",
    28: "SE", 29: "BA", 31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR",
    42: "SC", 43: "RS", 50: "MS", 51: "MT", 52: "GO", 53: "DF",
}

class ConnectorError(RuntimeError):
    """Fixed error codes only."""

class Capability(Enum):
    MUNICIPALITY = "ibge.municipality.get"
    POPULATION = "sidra.population_2022.get"

def municipality_code(code):
    if type(code) is not int or not 1_000_000 <= code <= 9_999_999 or code // 100_000 not in UF:
        raise ConnectorError("invalid_municipality")
    return code

@dataclass(frozen=True)
class GetSpec:
    capability: Capability
    municipality: int

    @property
    def url(self):
        code = municipality_code(self.municipality)
        if self.capability is Capability.MUNICIPALITY:
            return LOCAL + str(code)
        if self.capability is Capability.POPULATION:
            return SIDRA + str(code) + SIDRA_END
        raise ConnectorError("capability_not_registered")

def spec_for_url(url):
    # Compatibility adapter for legacy IBGE private transport helper only.
    if type(url) is not str:
        raise ConnectorError("endpoint_not_allowed")
    for cap, prefix, suffix in (
        (Capability.MUNICIPALITY, LOCAL, ""),
        (Capability.POPULATION, SIDRA, SIDRA_END),
    ):
        m = re.fullmatch(re.escape(prefix) + r"([0-9]{7})" + re.escape(suffix), url, re.ASCII)
        if m:
            spec = GetSpec(cap, int(m.group(1)))
            if spec.url == url:
                return spec
    raise ConnectorError("endpoint_not_allowed")

@dataclass(frozen=True)
class RawResponse:
    url: str
    status: int
    content_type: str
    body: bytes
    encoding: str = "identity"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def _transport_category(exc):
    if isinstance(exc, URLError):
        exc = exc.reason
    if isinstance(exc, socket.gaierror):
        return "transport_dns"
    if isinstance(exc, ssl.SSLError):
        return "transport_tls"
    if isinstance(exc, TimeoutError):
        return "transport_timeout"
    if isinstance(exc, ConnectionError):
        return "transport_connection"
    return "transport_failed"

class PublicGet:
    """Exact capability opt-in per host; no retries, redirects or proxy env."""
    def __init__(self, *, allowed=frozenset()):
        if type(allowed) is not frozenset or any(type(c) is not Capability for c in allowed):
            raise ConnectorError("invalid_transport_policy")
        self._allowed = allowed

    def fetch(self, spec: GetSpec) -> RawResponse:
        if type(spec) is not GetSpec or type(spec.capability) is not Capability:
            raise ConnectorError("capability_not_registered")
        url = spec.url
        if spec.capability not in self._allowed:
            raise ConnectorError("live_disabled")
        request = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "identity",
                                        "User-Agent": "GENERAL-LAB-PUBLIC44/1"}, method="GET")
        started = monotonic()
        try:
            # Empty explicit proxy configuration; default urllib TLS validates server certificates.
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=TIMEOUT_SECONDS) as response:
                if response.geturl() != url:
                    raise ConnectorError("endpoint_mismatch")
                if type(response.status) is not int or response.status != 200:
                    raise ConnectorError("http_not_success")
                encoding = response.headers.get("Content-Encoding", "identity").lower()
                if encoding != "identity":
                    raise ConnectorError("unsupported_encoding")
                length = response.headers.get("Content-Length")
                if length is not None and (not re.fullmatch(r"[0-9]{1,12}", length)
                                           or int(length) > MAX_BYTES):
                    raise ConnectorError("response_size_limit")
                chunks, total = [], 0
                while total <= MAX_BYTES:
                    if monotonic() - started > TIMEOUT_SECONDS:
                        raise ConnectorError("response_deadline")
                    chunk = response.read1(min(8192, MAX_BYTES + 1 - total))
                    if monotonic() - started > TIMEOUT_SECONDS:
                        raise ConnectorError("response_deadline")
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                if total > MAX_BYTES:
                    raise ConnectorError("response_size_limit")
                body = b"".join(chunks)
                if length is not None and len(body) != int(length):
                    raise ConnectorError("response_truncated")
                return RawResponse(url, response.status, response.headers.get("Content-Type", ""), body, encoding)
        except HTTPError as exc:
            code = exc.code
            if type(code) is int and 100 <= code < 600:
                raise ConnectorError("http_error_" + str(code)) from None
            raise ConnectorError("http_not_success") from None
        except (URLError, TimeoutError, OSError, HTTPException) as exc:
            raise ConnectorError(_transport_category(exc)) from None
