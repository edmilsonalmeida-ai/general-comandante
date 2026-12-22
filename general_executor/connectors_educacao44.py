"""GENERAL #44: INEP/FNDE educational catalogue parser (LAB, no transport).

This is discovery of public metadata, not a numerical indicator connector.
The only transport is an explicit injected callback; evidence does not attest
to live origin, identity, authorisation or cost of injected bytes.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from typing import Callable

VERSION = "educacao44-catalogue-v1"
MAX_BYTES = 524_288
INEP_URL = (
    "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/"
    "indicadores-educacionais/taxas-de-distorcao-idade-serie/2025"
)
FNDE_URL = "https://www.gov.br/fnde/pt-br/acesso-a-informacao/dados-abertos/o-que-se-pode-acessar"
FNDE_REPASSES_URL = "https://www.fnde.gov.br/plataforma-antonieta-de-barros/dados/tabela-de-repasses"
TDI_ROOT = "https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2025/"
TDI_UF_ZIP = TDI_ROOT + "TDI_2025_BRASIL_REGIOES_UFS.zip"
TDI_MUNICIPIO_ZIP = TDI_ROOT + "TDI_2025_MUNICIPIOS.zip"
TDI_METHOD = (
    "https://download.inep.gov.br/publicacoes/institucionais/estatisticas_e_indicadores/"
    "dicionario_de_indicadores_educacionais_formulas_de_calculo.pdf#page=18"
)
SITE_LICENSE = "https://creativecommons.org/licenses/by-nd/3.0/deed.pt_BR"
LICENSE_LABEL = "Creative Commons Atribuição-SemDerivações 3.0 Não Adaptada"

FNDE_PROGRAMS = (
    ("PNAE", "Programa Nacional de Alimentação Escolar (PNAE):",
     "repasse financeiro, referência mensal"),
    ("FUNDEB", "Fundo de Manutenção e Desenvolvimento da Educação Básica (FUNDEB):",
     "distribuição, transferências e matrículas de cálculo, referência anual"),
    ("PDDE", "Programa Dinheiro Direto na Escola (PDDE):",
     "execução financeira e prestação de contas; periodicidade não confirmada"),
)


class CatalogueError(RuntimeError):
    """Sanitised public error code; never relay provider HTML."""


@dataclass(frozen=True)
class CatalogueResponse:
    url: str
    status: int
    content_type: str
    body: bytes
    encoding: str = "identity"


@dataclass(frozen=True)
class CatalogueEvidence:
    adapter_version: str
    source_url: str
    status_code: int
    parsed_at_utc: str
    transport: str
    raw_sha256: str
    raw_bytes: int
    normalized_sha256: str


@dataclass(frozen=True)
class DatasetLink:
    scope: str
    url: str
    data_status: str = "dataset_not_fetched"
    dataset_license_verified: bool = False


@dataclass(frozen=True)
class TdiCatalogue:
    indicator: str
    year: int
    published_date: str
    unit: str
    denominator_concept: str
    method_source: str
    links: tuple[DatasetLink, ...]
    site_license_url: str
    value_status: str = "dataset_not_fetched"
    value: None = None
    numerator_count: None = None
    denominator_count: None = None


@dataclass(frozen=True)
class ProgramCatalogue:
    program: str
    listed_subject: str
    data_status: str = "dataset_not_fetched"
    dataset_license_verified: bool = False


@dataclass(frozen=True)
class FndeCatalogue:
    publication_date: str
    modified_date: str
    programs: tuple[ProgramCatalogue, ...]
    public_repasses_reference: str
    site_license_url: str
    machine_data_interface_verified: bool = False
    data_status: str = "dataset_not_fetched"


@dataclass(frozen=True)
class CatalogueResult:
    value: TdiCatalogue | FndeCatalogue
    evidence: CatalogueEvidence


def _norm(parts):
    return " ".join(" ".join(parts).split())


class _Visible(HTMLParser):
    """Extract limited visible structure; data/links inside script are ignored."""

    _SKIP = frozenset({"script", "style", "template", "noscript", "svg"})
    _CAPTURE = frozenset({"a", "h1", "strong"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = []
        self.capture = []
        self.visible = []
        self.links = []
        self.heads = []
        self.strong = []

    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag in self._SKIP:
                self.skip.append(tag)
            return
        if tag in self._SKIP:
            self.skip.append(tag)
            return
        if tag in self._CAPTURE:
            hrefs = [v for k, v in attrs if k == "href"]
            if tag == "a" and len(hrefs) > 1:
                raise CatalogueError("duplicate_href")
            self.capture.append((tag, hrefs[0] if len(hrefs) == 1 else None, []))

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag not in self._CAPTURE:
            return
        if not self.capture or self.capture[-1][0] != tag:
            return
        _, href, parts = self.capture.pop()
        label = _norm(parts)
        if tag == "a":
            self.links.append((href, label))
        elif tag == "h1":
            self.heads.append(label)
        else:
            self.strong.append(label)

    def handle_data(self, data):
        if self.skip:
            return
        self.visible.append(data)
        for _, _, parts in self.capture:
            parts.append(data)


def _read_document(response, expected_url):
    if type(response) is not CatalogueResponse or type(response.url) is not str:
        raise CatalogueError("invalid_transport_result")
    if response.url != expected_url:
        raise CatalogueError("endpoint_mismatch")
    if type(response.status) is not int or response.status != 200:
        raise CatalogueError("http_not_success")
    if (type(response.content_type) is not str or
            response.content_type.split(";", 1)[0].strip().lower() != "text/html"):
        raise CatalogueError("content_type_mismatch")
    if response.encoding != "identity":
        raise CatalogueError("unsupported_encoding")
    if type(response.body) is not bytes or not 0 < len(response.body) <= MAX_BYTES:
        raise CatalogueError("response_size_limit")
    try:
        parser = _Visible()
        parser.feed(response.body.decode("utf-8", errors="strict"))
        parser.close()
    except (UnicodeError, ValueError, RecursionError):
        raise CatalogueError("invalid_html") from None
    if parser.skip or parser.capture:
        raise CatalogueError("incomplete_html_structure")
    if parser.links.count((SITE_LICENSE, LICENSE_LABEL)) != 1:
        raise CatalogueError("site_license_not_confirmed")
    return parser


def _fixed_link(parser, url, label):
    matches = [(href, text) for href, text in parser.links if href == url]
    if matches != [(url, label)]:
        raise CatalogueError("dataset_link_mismatch")


def parse_inep_tdi_2025(response: CatalogueResponse) -> TdiCatalogue:
    parser = _read_document(response, INEP_URL)
    visible = _norm(parser.visible)
    if (parser.heads.count("2025") != 1 or "Taxas de Distorção Idade-série" not in visible
            or "Publicado em 26/02/2026" not in visible):
        raise CatalogueError("inep_edition_mismatch")
    _fixed_link(parser, TDI_UF_ZIP, "Brasil, regiões e Ufs")
    _fixed_link(parser, TDI_MUNICIPIO_ZIP, "Municípios")
    # Do not expose or download the separate school-level file.
    return TdiCatalogue(
        "taxa_distorcao_idade_serie", 2025, "2026-02-26", "percentual",
        "matrículas elegíveis na série ou etapa e no mesmo recorte territorial",
        TDI_METHOD,
        (DatasetLink("brasil_regioes_ufs", TDI_UF_ZIP),
         DatasetLink("municipios", TDI_MUNICIPIO_ZIP)),
        SITE_LICENSE,
    )


def parse_fnde_catalogue(response: CatalogueResponse) -> FndeCatalogue:
    parser = _read_document(response, FNDE_URL)
    visible = _norm(parser.visible)
    if (parser.heads.count("O que se pode acessar?") != 1 or
            "Publicado em 11/08/2023" not in visible or
            "Modificado em 05/03/2026" not in visible):
        raise CatalogueError("fnde_edition_mismatch")
    expected_subject_terms = {
        "PNAE": ("repasses financeiros mensais",),
        "FUNDEB": ("Dados anuais", "transferências constitucionais", "matrículas"),
        "PDDE": ("Execução financeira", "prestação de contas"),
    }
    for program, label, _ in FNDE_PROGRAMS:
        if parser.strong.count(label) != 1 or visible.count(label) != 1:
            raise CatalogueError("fnde_program_mismatch")
        following = visible.split(label, 1)[1][:340]
        # Only the program's own paragraph: exclude the next program label.
        if "Programa Dinheiro Direto na Escola (PDDE):" in following:
            following = following.split("Programa Dinheiro Direto na Escola (PDDE):", 1)[0]
        if "Fundo de Manutenção e Desenvolvimento da Educação Básica (FUNDEB):" in following:
            following = following.split("Fundo de Manutenção e Desenvolvimento da Educação Básica (FUNDEB):", 1)[0]
        if "Fundo de Financiamento Estudantil (FIES):" in following:
            following = following.split("Fundo de Financiamento Estudantil (FIES):", 1)[0]
        if not all(term in following for term in expected_subject_terms[program]):
            raise CatalogueError("fnde_subject_mismatch")
    # These subjects are catalogue descriptions, not proof that a specific
    # dataset, endpoint or reference period is available. No values extracted.
    return FndeCatalogue("2023-08-11", "2026-03-05",
                         tuple(ProgramCatalogue(program, subject)
                               for program, _, subject in FNDE_PROGRAMS),
                         FNDE_REPASSES_URL, SITE_LICENSE)


def _evidence(response, result):
    normalized = json.dumps(asdict(result), sort_keys=True, ensure_ascii=True,
                            separators=(",", ":"), allow_nan=False).encode("ascii")
    return CatalogueEvidence(VERSION, response.url, response.status,
                             datetime.now(timezone.utc).isoformat(),
                             "injected_unverified", sha256(response.body).hexdigest(),
                             len(response.body), sha256(normalized).hexdigest())


class EducationCataloguesLab:
    """No default transport. Only fixed catalogue reads; never fetch ZIPs."""

    def __init__(self, *, transport: Callable[[str], CatalogueResponse] | None = None):
        if transport is not None and not callable(transport):
            raise CatalogueError("invalid_transport")
        self._transport = transport

    def _request(self, url, parser):
        if self._transport is None:
            raise CatalogueError("transport_disabled")
        if url not in (INEP_URL, FNDE_URL):
            raise CatalogueError("endpoint_not_allowed")
        response = self._transport(url)
        value = parser(response)
        return CatalogueResult(value, _evidence(response, value))

    def inep_tdi_2025(self) -> CatalogueResult:
        return self._request(INEP_URL, parse_inep_tdi_2025)

    def fnde_catalogue(self) -> CatalogueResult:
        return self._request(FNDE_URL, parse_fnde_catalogue)
