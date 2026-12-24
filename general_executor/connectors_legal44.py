"""Metadata-only official legal catalogs for GENERAL #44 (inactive LAB).

No network implementation, arbitrary search, DataJud, individual cases,
judgment text, downloads, or legal conclusion. The trusted host must supply
a separately authorized GET transport (or explicit fixture). Response and
transport labels do not prove independent runtime authentication.
"""
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import math
import re
from typing import Callable, Generic, TypeVar
from uuid import UUID

VERSION = "legal44-v1.1"
IOMAT_DIARIES = "https://api.iomat.mt.gov.br/transparencia/v1/diarios"
STJ_SLUG = "espelhos-de-acordaos-corte-especial"
STJ_PACKAGE = "https://dadosabertos.web.stj.jus.br/api/3/action/package_show?id=" + STJ_SLUG
STJ_TITLE = "Espelhos de acórdãos - Corte Especial"
MAX_BYTES = 262_144
TIMEOUT_SECONDS = 15
MAX_PAGE = 20
MAX_DIARIES = 20
MAX_RESOURCES = 200
# IDs observed in the institutional IOMAT catalogue. Others require review.
DIARY_IDS = frozenset({1, 5})
DIARY_NAMES = {1: frozenset({"Diário Oficial"}),
               5: frozenset({"Diário Justiça", "Diário da Justiça"})}


class CatalogError(RuntimeError):
    """Sanitized error; do not include arbitrary upstream content or keys."""


@dataclass(frozen=True)
class GetRequest:
    operation: str
    url: str
    method: str = "GET"
    max_bytes: int = MAX_BYTES
    timeout_s: int = TIMEOUT_SECONDS


@dataclass(frozen=True)
class HttpSnapshot:
    final_url: str
    status: int
    content_type: str
    body: bytes
    # These are claims of the injected transport, not verified network facts.
    redirects: int
    encoding: str
    received_at_utc_claim: str | None = None


@dataclass(frozen=True)
class Evidence:
    adapter_version: str
    operation: str
    source_url: str
    parsed_at_utc: str
    received_at_utc_claim: str | None
    http_status_claim: int
    transport: str
    request_sha256: str
    raw_sha256: str
    normalized_sha256: str
    raw_bytes: int
    cost_mode: str
    evidence_scope: str = "catalog_metadata_only"


@dataclass(frozen=True)
class Diary:
    source_key: str
    diary_id: int
    name: str
    metadata_sha256: str


@dataclass(frozen=True)
class Edition:
    source_key: str
    diary_id: int
    edition_id: int
    edition_number: int
    edition_date: str
    page_count: int | None
    supplement: str | None
    diary_name: str | None
    metadata_sha256: str
    # Dates of individual acts/judgments or their validity cannot be inferred.
    individual_publication_date: None = None
    judgment_date: None = None
    effective_date: None = None


@dataclass(frozen=True)
class DiaryCatalog:
    rows: tuple[Diary, ...]
    returned_count: int
    exact_duplicate_count: int
    upstream_total: int | None
    coverage: str = "catalog_snapshot_not_exhaustiveness_proof"


@dataclass(frozen=True)
class EditionPage:
    diary_id: int
    requested_day: str
    limit: int
    rows: tuple[Edition, ...]
    returned_count: int
    exact_duplicate_count: int
    upstream_total: int | None
    more_by_upstream_total: bool | None
    coverage: str = "bounded_first_page_not_exhaustiveness_proof"


@dataclass(frozen=True)
class StjResource:
    source_key: str
    resource_id: str
    filename: str
    format: str
    extraction_date: str | None
    last_modified_literal: str | None
    size_bytes: int | None
    metadata_sha256: str
    judgment_date: None = None
    publication_date: None = None
    # Resource URLs, contents and case identifiers are deliberately not exposed.


@dataclass(frozen=True)
class StjPackage:
    source_key: str
    package_id: str
    slug: str
    title: str
    license_id_claim: str
    metadata_modified_literal: str | None
    resources: tuple[StjResource, ...]
    returned_count: int
    exact_duplicate_count: int
    upstream_resource_count: int | None
    coverage: str = "resource_catalog_not_case_count_or_legal_authority"


T = TypeVar("T")
@dataclass(frozen=True)
class CatalogResult(Generic[T]):
    value: T
    evidence: Evidence


def _fail(code):
    raise CatalogError(code)


def _int(value, minimum=1, maximum=2**63-1):
    if type(value) is not int or not minimum <= value <= maximum:
        _fail("invalid_integer")
    return value


def _text(value, maximum=200):
    if (type(value) is not str or not value or value != value.strip()
            or len(value) > maximum or not value.isprintable()):
        _fail("invalid_metadata_text")
    return value


def _optional_text(value):
    if value is None or value == "":
        return None
    return _text(value)


def _day(value):
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        _fail("invalid_date")
    try:
        return date.fromisoformat(value)
    except ValueError:
        _fail("invalid_date")


def _identifier(value):
    if type(value) is not str or not re.fullmatch(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value):
        _fail("invalid_ckan_id")
    try:
        uid = UUID(value)
    except ValueError:
        _fail("invalid_ckan_id")
    if uid.int == 0 or str(uid) != value:
        _fail("invalid_ckan_id")
    return value


def _timestamp(value):
    if value is None:
        return None
    if type(value) is not str:
        _fail("invalid_metadata_timestamp")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        _day(value)
        return value
    if not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})?", value):
        _fail("invalid_metadata_timestamp")
    try:
        datetime.fromisoformat(value)
    except ValueError:
        _fail("invalid_metadata_timestamp")
    return value  # exact provider literal; no invented timezone or event meaning


def _unique_json(items):
    result = {}
    for key, value in items:
        if key in result:
            _fail("duplicate_json_field")
        result[key] = value
    return result


def _reject_constant(_):
    _fail("nonfinite_json")


def _finite_float(value):
    result = float(value)
    if not math.isfinite(result):
        _fail("nonfinite_json")
    return result


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def _projection_hash(value):
    fields = asdict(value)
    del fields["metadata_sha256"]
    return replace(value, metadata_sha256=_digest(fields))


def _duplicates(rows):
    by_key = {}
    duplicates = 0
    for row in rows:
        previous = by_key.get(row.source_key)
        if previous is None:
            by_key[row.source_key] = row
        elif row.metadata_sha256 == previous.metadata_sha256:
            duplicates += 1
        else:
            # Same ID, conflicting projected versions within a single snapshot.
            # Do not silently select or overwrite one.
            _fail("conflicting_metadata_for_source_id")
    return tuple(by_key[key] for key in sorted(by_key)), duplicates


def _collection(obj, cap):
    # Public observations returned arrays; OpenAPI also documents a data
    # array in an envelope with collection metadata. Never follow URLs there.
    upstream_total = None
    if type(obj) is list:
        rows = obj
    elif type(obj) is dict and type(obj.get("data")) is list:
        rows = obj["data"]
        if "collection" in obj:
            meta = obj["collection"]
            if type(meta) is not dict:
                _fail("invalid_pagination_metadata")
            if "total" in meta:
                upstream_total = _int(meta["total"], 0)
            if "count" in meta and _int(meta["count"], 0) != len(rows):
                _fail("pagination_count_mismatch")
            if "pages" in meta and _int(meta["pages"], 0) == 0 and (rows or upstream_total):
                _fail("pagination_pages_mismatch")
    else:
        _fail("invalid_collection")
    if len(rows) > cap or (upstream_total is not None and upstream_total < len(rows)):
        _fail("invalid_collection_size")
    if any(type(row) is not dict for row in rows):
        _fail("invalid_catalog_row")
    return rows, upstream_total


def request_diaries():
    return GetRequest("iomat.diaries.catalog", IOMAT_DIARIES)


def request_editions(diary_id: int, day: date, limit: int = 3):
    _int(diary_id)
    if diary_id not in DIARY_IDS:
        _fail("unreviewed_diary")
    if type(day) is not date or not 1900 <= day.year <= 2100:
        _fail("invalid_publication_day")
    _int(limit, 1, MAX_PAGE)
    return GetRequest("iomat.editions.by_day",
                      f"{IOMAT_DIARIES}/{diary_id}/edicoes?data={day.isoformat()}&limite={limit}")


def request_stj_package():
    return GetRequest("stj.ckan.catalog", STJ_PACKAGE)


def _parse_json(request, snapshot):
    if type(snapshot) is not HttpSnapshot:
        _fail("invalid_snapshot")
    if snapshot.final_url != request.url or type(snapshot.redirects) is not int or snapshot.redirects != 0:
        _fail("endpoint_or_redirect_mismatch")
    if type(snapshot.status) is not int or snapshot.status != 200:
        _fail("http_not_success")
    if (type(snapshot.content_type) is not str
            or not re.fullmatch(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*',
                                snapshot.content_type.strip(), re.IGNORECASE | re.ASCII)):
        _fail("invalid_media_type")
    if snapshot.encoding != "identity":
        _fail("unsupported_encoding")
    if snapshot.received_at_utc_claim is not None:
        stamped = _timestamp(snapshot.received_at_utc_claim)
        try:
            parsed = datetime.fromisoformat(stamped)
        except (TypeError, ValueError):
            _fail("invalid_transport_timestamp")
        if "T" not in stamped or parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0 or parsed > datetime.now(timezone.utc):
            _fail("invalid_transport_timestamp")
    if type(snapshot.body) is not bytes or not 0 < len(snapshot.body) <= request.max_bytes:
        _fail("response_size_limit")
    try:
        return json.loads(snapshot.body.decode("utf-8"), object_pairs_hook=_unique_json,
                          parse_constant=_reject_constant, parse_float=_finite_float)
    except (UnicodeError, ValueError, RecursionError):
        _fail("invalid_json")


def _parse_diaries(obj):
    rows, total = _collection(obj, MAX_DIARIES)
    normalized = []
    for row in rows:
        ident = _int(row.get("id"))
        if ident not in DIARY_IDS:
            _fail("unreviewed_diary_catalog_change")
        name = _text(row.get("nome"))
        if name not in DIARY_NAMES[ident]:
            _fail("diary_label_mismatch")
        normalized.append(_projection_hash(Diary(f"iomat:diary:{ident}", ident, name, "")))
    values, duplicates = _duplicates(normalized)
    return DiaryCatalog(values, len(rows), duplicates, total)


def _parse_editions(obj, diary_id, day, limit):
    rows, total = _collection(obj, limit)
    normalized = []
    for row in rows:
        edition_id = _int(row.get("id"))
        number = _int(row.get("numero"))
        if _day(row.get("data")) != day:
            _fail("edition_day_mismatch")
        if "diario_id" in row and _int(row["diario_id"]) != diary_id:
            _fail("edition_diary_mismatch")
        diary_name = _optional_text(row.get("diario"))
        if diary_name is not None and diary_name not in DIARY_NAMES[diary_id]:
            _fail("edition_diary_label_mismatch")
        pages = None if row.get("numpag") is None else _int(row["numpag"], 0, 100_000)
        supplement = _optional_text(row.get("suplemento"))
        # Only institutional supplement labels. No free text/process/people.
        if supplement is not None and not re.fullmatch(
                r"(?:Suplemento|Extra(?:ordinário)?|Edição Extra|Caderno|Parte)(?:[ -](?:[0-9]{1,4}|I|II|III|IV|V|VI|VII|VIII|IX|X|A|B|C))?",
                supplement, re.IGNORECASE):
            _fail("unreviewed_supplement_label")
        normalized.append(_projection_hash(Edition(
            f"iomat:edition:{diary_id}:{edition_id}", diary_id, edition_id, number,
            day.isoformat(), pages, supplement, diary_name, "")))
    values, duplicates = _duplicates(normalized)
    more = None if total is None else total > len(rows)
    return EditionPage(diary_id, day.isoformat(), limit, values, len(rows), duplicates, total, more)


def _parse_stj(obj):
    if type(obj) is not dict or obj.get("success") is not True or "error" in obj:
        _fail("ckan_action_failed")
    package = obj.get("result")
    if type(package) is not dict or package.get("name") != STJ_SLUG:
        _fail("unexpected_stj_package")
    if package.get("private") is not False:
        _fail("package_not_proven_public")
    if package.get("title") != STJ_TITLE or package.get("license_id") != "cc-by":
        _fail("package_title_or_license_changed")
    if "state" in package and package["state"] != "active":
        _fail("inactive_package")
    ident = _identifier(package.get("id"))
    rows = package.get("resources")
    if type(rows) is not list or len(rows) > MAX_RESOURCES:
        _fail("invalid_resource_catalog")
    count = package.get("num_resources")
    if count is not None and _int(count, 0, MAX_RESOURCES) != len(rows):
        _fail("resource_count_mismatch")
    normalized = []
    for row in rows:
        if type(row) is not dict:
            _fail("invalid_resource_row")
        resource_id = _identifier(row.get("id"))
        if "package_id" in row and _identifier(row["package_id"]) != ident:
            _fail("resource_package_mismatch")
        if "state" in row and row["state"] != "active":
            _fail("inactive_resource")
        filename = _text(row.get("name"), 80)
        form = _text(row.get("format"), 8).upper()
        extraction = None
        match = re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})\.(zip|json)", filename)
        if match:
            y, m, d, extension = match.groups()
            extraction = _day(f"{y}-{m}-{d}").isoformat()
            if form != extension.upper():
                _fail("resource_format_mismatch")
        elif filename != "dicionario-espelhodoacordao.csv" or form != "CSV":
            _fail("unreviewed_resource_filename")
        size = None if row.get("size") is None else _int(row["size"], 0)
        normalized.append(_projection_hash(StjResource(
            f"stj:ckan:{ident}:resource:{resource_id}", resource_id, filename, form,
            extraction, _timestamp(row.get("last_modified")), size, "")))
    values, duplicates = _duplicates(normalized)
    return StjPackage(f"stj:ckan:{ident}", ident, STJ_SLUG, STJ_TITLE, "cc-by",
                      _timestamp(package.get("metadata_modified")), values, len(rows), duplicates, count)


def _result(request, snapshot, value, mode):
    return CatalogResult(value, Evidence(
        VERSION, request.operation, request.url, datetime.now(timezone.utc).isoformat(),
        snapshot.received_at_utc_claim, snapshot.status, mode, _digest(asdict(request)), sha256(snapshot.body).hexdigest(),
        _digest(asdict(value)), len(snapshot.body),
        "fixture_no_charge" if mode == "fixture" else "host_supplied_public_get_cost_not_audited"))


class LegalCatalogLab:
    """Default disabled. Transport is injected by trusted host or fixture.

    No urllib, requests, HTTP session, browser, credentials or direct I/O.
    Host must enforce method, TLS, egress, zero redirects, timeout and byte
    limits while reading. Checking snapshot claims here is not authentication.
    """
    def __init__(self, *, fixture_transport: Callable[[GetRequest], HttpSnapshot] | None = None,
                 host_transport: Callable[[GetRequest], HttpSnapshot] | None = None):
        if fixture_transport is not None and host_transport is not None:
            _fail("ambiguous_transport_policy")
        self._transport = host_transport if host_transport is not None else fixture_transport
        if self._transport is not None and not callable(self._transport):
            _fail("invalid_transport_policy")
        self._mode = "fixture" if host_transport is None else "host_supplied_unverified"

    def _execute(self, request, normalize):
        if self._transport is None:
            _fail("transport_disabled")
        try:
            snapshot = self._transport(request)
        except Exception:
            _fail("host_transport_failure")
        obj = _parse_json(request, snapshot)
        return _result(request, snapshot, normalize(obj), self._mode)

    def diaries(self) -> CatalogResult[DiaryCatalog]:
        return self._execute(request_diaries(), _parse_diaries)

    def editions(self, diary_id: int, day: date, limit: int = 3) -> CatalogResult[EditionPage]:
        return self._execute(request_editions(diary_id, day, limit),
                             lambda obj: _parse_editions(obj, diary_id, day, limit))

    def stj_package(self) -> CatalogResult[StjPackage]:
        return self._execute(request_stj_package(), _parse_stj)
