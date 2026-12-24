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
import re
from typing import Callable

VERSION = "educacao44-catalogue-v1.1"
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
    """Bounded structural extraction, not a browser/CSS renderer.

    Explicitly hidden subtrees and non-content elements cannot supply evidence.
    FNDE subject evidence is limited to closed paragraphs or list items.
    """

    _SKIP = frozenset({"head", "script", "style", "template", "noscript", "svg"})
    _VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"})
    _CAPTURE = frozenset({"a", "h1", "strong"})
    _BLOCK = frozenset({"p", "li"})
    _INLINE = frozenset({"a", "abbr", "b", "br", "cite", "code", "em", "i",
                         "mark", "small", "span", "strong", "sub", "sup", "u"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.visible = []
        self.links = []
        self.heads = []
        self.strong = []
        self.program_blocks = []

    @staticmethod
    def _hidden(tag, attrs):
        if tag in _Visible._SKIP:
            return True
        for key, value in attrs:
            if key == "hidden":
                return True
            if key == "aria-hidden" and (value or "").strip().lower() == "true":
                return True
            if key == "style":
                style = re.sub(r"/\*.*?\*/", "", value or "", flags=re.S).lower()
                for rule in style.split(";"):
                    prop, mark, setting = rule.partition(":")
                    if mark and (prop.strip(), re.sub(r"\s*!\s*important\s*$", "",
                                                    setting).strip()) in {
                        ("display", "none"), ("visibility", "hidden"),
                        ("visibility", "collapse")
                    }:
                        return True
        return False

    def handle_starttag(self, tag, attrs):
        hidden = (bool(self.stack) and self.stack[-1]["hidden"]) or self._hidden(tag, attrs)
        if not hidden and tag not in self._INLINE:
            # A descendant non-inline block cannot supply a parent's subject.
            for frame in self.stack:
                if frame["tag"] in self._BLOCK:
                    frame["valid"] = False
        if tag in self._VOID:
            return
        if len(self.stack) >= 256:
            raise CatalogueError("html_depth_limit")
        hrefs = [v for k, v in attrs if k == "href"]
        if not hidden and tag == "a" and len(hrefs) > 1:
            raise CatalogueError("duplicate_href")
        self.stack.append({"tag": tag, "hidden": hidden, "valid": True,
                           "href": hrefs[0] if len(hrefs) == 1 else None,
                           "parts": [], "labels": []})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self._VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self._VOID:
            return
        index = next((i for i in range(len(self.stack) - 1, -1, -1)
                      if self.stack[i]["tag"] == tag), None)
        if index is None:
            return
        # Capture only explicitly closed elements. Implicit closes of
        # evidence-bearing tags are rejected, not silently reinterpreted.
        for frame in self.stack[index + 1:]:
            if frame["tag"] in self._CAPTURE | self._BLOCK and not frame["hidden"]:
                raise CatalogueError("incomplete_html_structure")
        frame = self.stack[index]
        del self.stack[index:]
        if frame["hidden"]:
            return
        label = _norm(frame["parts"])
        if tag == "a":
            self.links.append((frame["href"], label))
        elif tag == "h1":
            self.heads.append(label)
        elif tag == "strong":
            self.strong.append(label)
            for parent in reversed(self.stack):
                if parent["tag"] in self._BLOCK:
                    parent["labels"].append(label)
                    break
        elif tag in self._BLOCK and frame["valid"]:
            self.program_blocks.append((label, tuple(frame["labels"])))

    def handle_data(self, data):
        if self.stack and self.stack[-1]["hidden"]:
            return
        self.visible.append(data)
        for frame in self.stack:
            if frame["tag"] in self._CAPTURE | self._BLOCK:
                frame["parts"].append(data)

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
    # Require UTF-8 if a charset was supplied; reject ambiguous parameters.
    charset = []
    for parameter in response.content_type.split(";")[1:]:
        key, sep, value = parameter.partition("=")
        if key.strip().lower() == "charset":
            if not sep:
                raise CatalogueError("charset_mismatch")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            charset.append(value.lower())
    if charset and charset != ["utf-8"]:
        raise CatalogueError("charset_mismatch")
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
    if any(frame["hidden"] or frame["tag"] in parser._CAPTURE | parser._BLOCK
           for frame in parser.stack):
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
        blocks = [(block, labels) for block, labels in parser.program_blocks
                  if label in labels]
        if len(blocks) != 1:
            raise CatalogueError("fnde_subject_mismatch")
        block, labels = blocks[0]
        if labels.count(label) != 1 or not block.startswith(label):
            raise CatalogueError("fnde_subject_mismatch")
        following = block[len(label):]
        if any(other in following for _, other, _ in FNDE_PROGRAMS):
            raise CatalogueError("fnde_subject_mismatch")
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
