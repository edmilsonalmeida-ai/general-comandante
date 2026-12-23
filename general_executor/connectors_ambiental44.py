"""GENERAL #44 environmental catalogues, LAB; no geometry, downloads or networking."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
import re

VERSION = "ambiental44-catalogue-v1.2"
MAX_BYTES = 1_048_576
MAP = "https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/"
MAP_LICENSE = "https://brasil.mapbiomas.org/uso-de-dados/"
PRODES = "https://data.inpe.br/biomasbr/prodes-monitoramento-anual-da-supressao-de-vegetacao-nativa/"
DETER = "https://data.inpe.br/biomasbr/deter-monitoramento-diario-da-supressao-e-degradacao-de-vegetacao-nativa/"
INPE_LICENSE = "https://terrabrasilis.dpi.inpe.br/citacoes-e-licenca-de-uso/"
WFS_DOCS = "https://terrabrasilis.dpi.inpe.br/download-de-dados/"
MAP_TABLE = "MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY"


class CatalogueError(RuntimeError):
    pass


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    content_type: str
    body: bytes
    encoding: str = "identity"


@dataclass(frozen=True)
class Metadata:
    product: str
    scope: str
    frequency: str
    year_start: int | None
    year_end: int | None
    collection: int | None
    resolution_metres: int | None
    unit: str | None
    catalogue_id: str | None
    release_date: str | None
    licence_reference: str
    licence_described: str
    caveat: str
    wfs_docs: str | None = None
    dataset_status: str = "dataset_not_fetched"
    dataset_licence_verified: bool = False
    machine_interface_verified: bool = False
    value: None = None
    municipal_code: None = None


@dataclass(frozen=True)
class Receipt:
    metadata: Metadata
    source_url: str
    parsed_at: str
    raw_sha256: str
    raw_size: int
    normalized_sha256: str
    adapter_version: str = VERSION
    origin: str = "injected_unverified"


def norm(parts):
    return " ".join(" ".join(parts).split())


class _Structure(HTMLParser):
    """Extract explicit visible row cells and paragraphs, not full CSS rendering."""
    VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
    SKIP = frozenset("head script style template noscript svg".split())
    CAP = frozenset({"td", "th", "p"})
    INLINE = frozenset("a abbr b br cite code em i mark small span strong sub sup u".split())
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.visible = []
        self.paragraphs = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        hidden = bool(self.stack and self.stack[-1]["hidden"]) or tag in self.SKIP
        for k, v in attrs:
            if k == "hidden" or k == "aria-hidden" and (v or "").strip().lower() == "true":
                hidden = True
            if k == "style":
                style = re.sub(r"/\*.*?\*/", "", (v or "").lower(), flags=re.S)
                for rule in style.split(";"):
                    prop, _, value = rule.partition(":")
                    value = re.sub(r"\s*!\s*important\s*$", "", value).strip()
                    if (prop.strip(), value) in {("display", "none"), ("visibility", "hidden"),
                                                  ("visibility", "collapse")}:
                        hidden = True
        if not hidden and self.stack and self.stack[-1]["tag"] == "tr" and tag not in {"td", "th"}:
            self.stack[-1]["valid"] = False
        if not hidden and tag in {"td", "th"} and (not self.stack or self.stack[-1]["tag"] != "tr"):
            for frame in reversed(self.stack):
                if frame["tag"] == "tr":
                    frame["valid"] = False
                    break
        if not hidden and tag not in self.INLINE:
            for frame in self.stack:
                if frame["tag"] in self.CAP:
                    frame["valid"] = False
        if tag in self.VOID:
            return
        if len(self.stack) >= 256:
            raise CatalogueError("html_depth_limit")
        ancestors = [frame["tag"] for frame in self.stack]
        valid = True
        if tag == "tr":
            valid = (bool(ancestors) and (ancestors[-1] == "table" or
                     len(ancestors) >= 2 and ancestors[-2] == "table"
                     and ancestors[-1] in {"thead", "tbody", "tfoot"}))
        elif tag in {"td", "th"}:
            valid = bool(ancestors) and ancestors[-1] == "tr" and self.stack[-1]["valid"]
        self.stack.append(dict(tag=tag, hidden=hidden, valid=valid, parts=[], cells=[]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        index = next((i for i in range(len(self.stack)-1, -1, -1)
                      if self.stack[i]["tag"] == tag), None)
        if index is None:
            return
        if any(not f["hidden"] and f["tag"] in self.CAP | {"tr"}
               for f in self.stack[index+1:]):
            raise CatalogueError("incomplete_structure")
        frame = self.stack[index]
        del self.stack[index:]
        if frame["hidden"]:
            return
        if frame["tag"] in self.CAP | {"tr"} and not frame["valid"]:
            if frame["tag"] in {"td", "th"}:
                for ancestor in reversed(self.stack):
                    if ancestor["tag"] == "tr":
                        ancestor["valid"] = False
                        break
            return
        if tag in {"td", "th"}:
            for row in reversed(self.stack):
                if row["tag"] == "tr":
                    row["cells"].append(norm(frame["parts"]))
                    break
        elif tag == "tr":
            self.rows.append(tuple(frame["cells"]))
        elif tag == "p":
            self.paragraphs.append(norm(frame["parts"]))

    def handle_data(self, data):
        if self.stack and self.stack[-1]["hidden"]:
            return
        self.visible.append(data)
        for f in self.stack:
            if f["tag"] in self.CAP:
                f["parts"].append(data)


def _read(r, endpoint):
    if type(r) is not Response or r.url != endpoint or type(r.status) is not int:
        raise CatalogueError("invalid_response")
    if r.status != 200:
        raise CatalogueError("http_not_success")
    if type(r.content_type) is not str or r.content_type.split(";")[0].strip().lower() != "text/html":
        raise CatalogueError("content_type")
    charsets = []
    for part in r.content_type.split(";")[1:]:
        key, sep, val = part.partition("=")
        if key.strip().lower() == "charset":
            charsets.append(val.strip().strip('"').lower() if sep else "")
    if charsets and charsets != ["utf-8"]:
        raise CatalogueError("charset")
    if r.encoding != "identity" or type(r.body) is not bytes or not 0 < len(r.body) <= MAX_BYTES:
        raise CatalogueError("body_limit_or_encoding")
    p = _Structure()
    try:
        p.feed(r.body.decode("utf-8", "strict"))
        p.close()
    except (UnicodeError, ValueError, RecursionError):
        raise CatalogueError("invalid_html") from None
    if any(f["hidden"] or f["tag"] in p.CAP | {"tr"} for f in p.stack):
        raise CatalogueError("incomplete_structure")
    return p


def _affirmative(block):
    # Conservative fixed-edition parser; cannot interpret arbitrary language.
    return not re.search(r"\b(não|nunca|sem|exceto|antiga|anterior|substituída)\b",
                         block.lower())


def parse_mapbiomas(r):
    p = _read(r, MAP)
    rows = [row for row in p.rows if row and row[0] == MAP_TABLE]
    if len(rows) != 1 or len(rows[0]) != 4:
        raise CatalogueError("mapbiomas_catalogue_row")
    _, scope, description, release = rows[0]
    periods = [block for block in p.paragraphs if re.search(
        r"\bColeção 11\b", block) and set(re.findall(r"\bcoleção\s+(\d+)\b", block.lower())) == {"11"}
        and "série histórica" in block.lower()
        and re.search(r"\b1985\s+a\s+2025\b", block) and _affirmative(block)]
    if (scope != "Biomas, estados e municípios brasileiros"
            or "hectare (ha)" not in description
            or "classe de cobertura e uso da terra" not in description
            or "Coleção 11 do MapBiomas 30m" not in description
            or release != "v1 - Publicada em 12 de agosto de 2026"
            or len(periods) != 1 or not _affirmative(description)):
        raise CatalogueError("mapbiomas_catalogue_drift")
    return Metadata("MapBiomas Cobertura", "Brasil: biomas, UF e municípios", "anual",
                    1985, 2025, 11, 30, "ha", MAP_TABLE, "2026-08-12",
                    MAP_LICENSE, "CC BY 4.0 (referência atual do portal)",
                    "Área classificada por pixel; não é contagem de árvores, área cadastral ou prova escolar.")


def parse_prodes(r):
    p = _read(r, PRODES)
    if not any(x.startswith("O Prodes é o sistema de monitoramento anual") 
               and "supressão de vegetação nativa" in x
               and "todos os biomas brasileiros" in x and _affirmative(x)
               for x in p.paragraphs):
        raise CatalogueError("prodes_scope_drift")
    return Metadata("INPE PRODES", "todos os biomas brasileiros; consultar recorte por produto",
                    "anual", None, None, None, None, None, None, None,
                    INPE_LICENSE, "CC BY-SA 4.0 (referência do Programa BiomasBR)",
                    "Distinguir taxa, incremento e recorte. Ano, unidade e versão de camada não verificados.",
                    WFS_DOCS)


def parse_deter(r):
    p = _read(r, DETER)
    if not any(x.startswith("O Deter é o sistema de monitoramento diário")
               and "alertas" in x and "Amazônia Legal Brasileira" in x
               and "nos biomas Cerrado e Pantanal" in x
               and re.search(r"áreas de Não-Floresta(?:\s+\d+)? na Amazônia", x)
               and _affirmative(x.replace("Não-Floresta", "NaoFloresta"))
               for x in p.paragraphs):
        raise CatalogueError("deter_scope_drift")
    return Metadata("INPE DETER", "Amazônia Legal, Cerrado, Pantanal e áreas não florestais da Amazônia",
                    "diária (monitoramento), não taxa anual", None, None, None, None,
                    None, None, None, INPE_LICENSE,
                    "CC BY-SA 4.0 (referência do Programa BiomasBR)",
                    "Alertas para fiscalização; não somar como taxa oficial anual PRODES nem inferir legalidade.",
                    WFS_DOCS)


class EnvironmentalCataloguesLab:
    def __init__(self, *, transport=None):
        if transport is not None and not callable(transport):
            raise CatalogueError("invalid_transport")
        self._transport = transport

    def _query(self, url, parser):
        if self._transport is None:
            raise CatalogueError("transport_disabled")
        r = self._transport(url)
        data = parser(r)
        normalized = json.dumps(asdict(data), sort_keys=True, ensure_ascii=True,
                                separators=(",", ":"), allow_nan=False).encode("ascii")
        return Receipt(data, r.url, datetime.now(timezone.utc).isoformat(),
                       sha256(r.body).hexdigest(), len(r.body), sha256(normalized).hexdigest())

    def mapbiomas(self):
        return self._query(MAP, parse_mapbiomas)

    def prodes(self):
        return self._query(PRODES, parse_prodes)

    def deter(self):
        return self._query(DETER, parse_deter)
