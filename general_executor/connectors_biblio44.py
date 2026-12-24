"""Pure DOI singleton adapters for GENERAL #44 (LAB, inactive).

Only explicit fixture callbacks are supported. This module contains no HTTP
client or credentials. A future reviewed host must enforce the endpoint,
no-redirect and response-size contract before returning bytes. A fixture
receipt never constitutes evidence of a provider call or of reading a work.
"""
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import math
import re
from typing import Callable
from urllib.parse import quote

VERSION = "biblio44-v1"
MAX_BYTES = 262_144
MAX_DOI_CHARS = 256
CROSSREF = "crossref"
OPENALEX = "openalex"
_PREFIX = {
    CROSSREF: "https://api.crossref.org/works/",
    OPENALEX: "https://api.openalex.org/works/https://doi.org/",
}
_DOI = re.compile(r"10\.[0-9]{4,9}/[-a-z0-9._;()/+:]+\Z", re.ASCII)
_WORK_ID = re.compile(r"https://openalex\.org/W[1-9][0-9]{0,19}\Z", re.ASCII)
_KIND = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{6})?\+00:00\Z", re.ASCII)
_OPEN_OA = frozenset({"gold", "hybrid", "green", "bronze", "diamond"})
_OA_STATUS = _OPEN_OA | {"closed", "unknown"}
_JSON_CONTENT_TYPE = re.compile(r'application/json(?:;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?\Z',
                                re.ASCII | re.IGNORECASE)


class BiblioError(RuntimeError):
    """Fixed error codes: never expose raw response, headers or transport error."""


def normalize_doi(raw: str) -> str:
    """Accept a conservative ASCII DOI subset, not free-form URLs.

    Bare DOI, doi: prefix, or https://doi.org/ wrapper; case-insensitive.
    Reject encoded, ambiguous, whitespace/control and unsafe path segments.
    Some valid DOIs lie outside this subset and require manual review.
    """
    if type(raw) is not str or not raw.isascii() or len(raw) > MAX_DOI_CHARS + 16:
        raise BiblioError("invalid_doi")
    value = raw.lower()
    if value.startswith("https://doi.org/"):
        value = value[len("https://doi.org/"):]
    elif value.startswith("doi:"):
        value = value[4:]
    if len(value) > MAX_DOI_CHARS or not _DOI.fullmatch(value):
        raise BiblioError("invalid_doi")
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise BiblioError("invalid_doi_path")
    return value


def singleton_url(provider: str, raw_doi: str) -> str:
    """Build the only allowed GET path for the selected provider."""
    if type(provider) is not str or provider not in _PREFIX:
        raise BiblioError("invalid_provider")
    doi = normalize_doi(raw_doi)
    # Encode reserved chars in the identifier; fixed path slash remains.
    return _PREFIX[provider] + quote(doi, safe="/-._~")


@dataclass(frozen=True)
class RawResponse:
    url: str
    status: int
    content_type: str
    body: bytes
    encoding: str = "identity"
    redirected: bool = False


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
    cost_micro_usd: int


@dataclass(frozen=True)
class WorkMetadata:
    provider: str
    doi: str
    source_record_id: str
    titles: tuple[str, ...]
    publication_year: int | None
    publication_date: str | None
    work_type: str | None
    is_oa: bool | None
    oa_status: str | None
    provider_retraction_flag: bool | None
    update_notice_present: bool | None
    evidence_level: str = "metadata_only"
    license_verified: bool = False
    fulltext_verified: bool = False


@dataclass(frozen=True)
class BibliographicResult:
    value: WorkMetadata
    evidence: Evidence


@dataclass(frozen=True)
class SameDoiGroup:
    doi: str
    records: tuple[BibliographicResult, ...]
    disagreement_fields: tuple[str, ...]
    study_family_id: str | None = None


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite JSON constant")


def _finite_float(raw):
    number = float(raw)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number")
    return number


def _digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=True, separators=(",", ":"),
                             sort_keys=True, allow_nan=False).encode("ascii")).hexdigest()


def _decode(url, response):
    if type(response) is not RawResponse:
        raise BiblioError("invalid_transport_result")
    if type(response.redirected) is not bool or response.redirected:
        raise BiblioError("redirect_not_allowed")
    if type(response.url) is not str or response.url != url:
        raise BiblioError("endpoint_mismatch")
    if type(response.status) is not int or response.status != 200:
        raise BiblioError("http_not_success")
    if (type(response.content_type) is not str or
            not _JSON_CONTENT_TYPE.fullmatch(response.content_type)):
        raise BiblioError("content_type_mismatch")
    if type(response.encoding) is not str or response.encoding != "identity":
        raise BiblioError("unsupported_encoding")
    if type(response.body) is not bytes or not 0 < len(response.body) <= MAX_BYTES:
        raise BiblioError("response_size_limit")
    try:
        obj = json.loads(response.body.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_reject_constant, parse_float=_finite_float)
    except (UnicodeError, ValueError, RecursionError, OverflowError):
        raise BiblioError("invalid_json") from None
    if type(obj) is not dict:
        raise BiblioError("unexpected_schema")
    return obj


def _title(value):
    if (type(value) is not str or not value or value != value.strip() or
            not value.isprintable() or len(value) > 1000 or "<" in value or ">" in value):
        raise BiblioError("invalid_title")
    return value


def _kind(value):
    if value is not None and (type(value) is not str or not _KIND.fullmatch(value)):
        raise BiblioError("invalid_work_type")
    return value


def _year(value):
    if value is not None and (type(value) is not int or not 1 <= value <= 9999):
        raise BiblioError("invalid_publication_date")
    return value


def _optional_bool(value):
    if value is not None and type(value) is not bool:
        raise BiblioError("invalid_boolean")
    return value


def _crossref_date(obj):
    if obj is None:
        return None, None
    if type(obj) is not dict:
        raise BiblioError("invalid_publication_date")
    parts = obj.get("date-parts")
    if (type(parts) is not list or len(parts) != 1 or type(parts[0]) is not list or
            not 1 <= len(parts[0]) <= 3 or any(type(v) is not int for v in parts[0])):
        raise BiblioError("invalid_publication_date")
    year, *rest = parts[0]
    month, day = (rest + [1, 1])[:2]
    try:
        result = date(year, month, day).isoformat()
    except (ValueError, OverflowError):
        raise BiblioError("invalid_publication_date") from None
    return year, result[:(4, 7, 10)[len(rest)]]


def _openalex_date(year, value):
    year = _year(year)
    if value is None:
        return year, None
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value, re.ASCII):
        raise BiblioError("invalid_publication_date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise BiblioError("invalid_publication_date") from None
    if year is not None and year != parsed.year:
        raise BiblioError("publication_year_conflict")
    # Preserve the date independently; do not invent a missing provider year.
    return year, value


def _require_matching_doi(value, doi):
    try:
        returned = normalize_doi(value)
    except BiblioError:
        raise BiblioError("record_doi_invalid") from None
    if returned != doi:
        raise BiblioError("record_doi_mismatch")


def _crossref(obj, doi):
    if obj.get("status") != "ok" or obj.get("message-type") != "work" or type(obj.get("message")) is not dict:
        raise BiblioError("unexpected_crossref_schema")
    m = obj["message"]
    _require_matching_doi(m.get("DOI"), doi)
    titles = m.get("title")
    if type(titles) is not list or not 1 <= len(titles) <= 10:
        raise BiblioError("invalid_title")
    year, publication_date = _crossref_date(m.get("published"))
    notices = []
    for k in ("update-to", "updated-by"):
        if k in m and m[k] is not None:
            if type(m[k]) is not list or any(type(x) is not dict for x in m[k]):
                raise BiblioError("unexpected_update_notice_schema")
            notices.append(bool(m[k]))
    # A notice flag indicates metadata supplied a relation, never that the
    # underlying article is definitely retracted or free of corrections.
    return WorkMetadata(CROSSREF, doi, doi, tuple(_title(t) for t in titles),
                        year, publication_date, _kind(m.get("type")), None, None,
                        None, any(notices) if notices else None)


def _check_oa(is_oa, status):
    _optional_bool(is_oa)
    if status is not None and (type(status) is not str or status not in _OA_STATUS):
        raise BiblioError("invalid_open_access_status")
    if (is_oa is False and status in _OPEN_OA) or (is_oa is True and status == "closed"):
        raise BiblioError("open_access_flag_conflict")


def _openalex(obj, doi):
    _require_matching_doi(obj.get("doi"), doi)
    record_id = obj.get("id")
    if type(record_id) is not str or not _WORK_ID.fullmatch(record_id):
        raise BiblioError("invalid_openalex_id")
    titles = tuple(dict.fromkeys(_title(obj[k]) for k in ("display_name", "title")
                                 if k in obj and obj[k] is not None))
    if not titles:
        raise BiblioError("invalid_title")
    year, publication_date = _openalex_date(obj.get("publication_year"), obj.get("publication_date"))
    oa = obj.get("open_access")
    is_oa, oa_status = None, None
    if oa is not None:
        if type(oa) is not dict:
            raise BiblioError("unexpected_open_access_schema")
        is_oa, oa_status = _optional_bool(oa.get("is_oa")), _kind(oa.get("oa_status"))
        _check_oa(is_oa, oa_status)
    return WorkMetadata(OPENALEX, doi, record_id, titles, year, publication_date,
                        _kind(obj.get("type")), is_oa, oa_status,
                        _optional_bool(obj.get("is_retracted")), None)



def _validate_work(value):
    """Revalidate even caller-constructed immutable metadata objects.

    Hash equality by itself does not attest a true source record. This gate
    prevents a syntactically consistent forged fixture from claiming stronger
    evidence, a different source identity, or an impossible date.
    """
    if type(value) is not WorkMetadata:
        raise BiblioError("invalid_result_metadata")
    if (type(value.provider) is not str or value.provider not in _PREFIX or
            type(value.evidence_level) is not str or value.evidence_level != "metadata_only" or
            value.fulltext_verified is not False or value.license_verified is not False):
        raise BiblioError("invalid_result_metadata")
    doi = normalize_doi(value.doi)
    if doi != value.doi or type(value.titles) is not tuple or not 1 <= len(value.titles) <= 10:
        raise BiblioError("invalid_result_metadata")
    for title in value.titles:
        _title(title)
    _year(value.publication_year)
    _kind(value.work_type)
    _optional_bool(value.provider_retraction_flag)
    _optional_bool(value.update_notice_present)
    if value.provider == CROSSREF:
        if (type(value.source_record_id) is not str or value.source_record_id != doi or
                value.is_oa is not None or value.oa_status is not None or
                value.provider_retraction_flag is not None):
            raise BiblioError("invalid_result_metadata")
        if value.publication_date is None:
            if value.publication_year is not None:
                raise BiblioError("invalid_publication_date")
        else:
            if type(value.publication_date) is not str or not re.fullmatch(
                    r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value.publication_date, re.ASCII):
                raise BiblioError("invalid_publication_date")
            parts = [int(p) for p in value.publication_date.split("-")]
            year, formatted = _crossref_date({"date-parts": [parts]})
            if year != value.publication_year or formatted != value.publication_date:
                raise BiblioError("invalid_publication_date")
    else:
        if (type(value.source_record_id) is not str or not _WORK_ID.fullmatch(value.source_record_id) or
                len(value.titles) > 2 or len(set(value.titles)) != len(value.titles) or
                value.update_notice_present is not None):
            raise BiblioError("invalid_result_metadata")
        _openalex_date(value.publication_year, value.publication_date)
        _check_oa(value.is_oa, value.oa_status)
    return doi


def _validate_evidence(value, evidence, doi):
    if type(evidence) is not Evidence:
        raise BiblioError("invalid_result_provenance")
    if any(type(getattr(evidence, name)) is not str for name in (
            "adapter_version", "operation", "source_url", "captured_at_utc", "transport",
            "request_sha256", "raw_sha256", "normalized_sha256", "cost_mode")):
        raise BiblioError("invalid_result_provenance")
    if (not _TIMESTAMP.fullmatch(evidence.captured_at_utc) or
            not all(_DIGEST.fullmatch(digest) for digest in (evidence.raw_sha256,
                    evidence.request_sha256, evidence.normalized_sha256))):
        raise BiblioError("invalid_result_provenance")
    try:
        captured = datetime.fromisoformat(evidence.captured_at_utc)
    except ValueError:
        raise BiblioError("invalid_result_provenance") from None
    if captured > datetime.now(timezone.utc):
        raise BiblioError("invalid_result_provenance")
    if (evidence.adapter_version != VERSION or evidence.transport != "fixture" or
            evidence.cost_mode != "fixture_no_charge" or type(evidence.cost_micro_usd) is not int or
            evidence.cost_micro_usd != 0 or type(evidence.status_code) is not int or
            evidence.status_code != 200 or type(evidence.raw_bytes) is not int or
            not 0 < evidence.raw_bytes <= MAX_BYTES or
            evidence.source_url != singleton_url(value.provider, doi) or
            evidence.operation != value.provider + ".work.get_by_doi" or
            evidence.normalized_sha256 != _digest(asdict(value)) or
            evidence.request_sha256 != _digest({"version": VERSION, "operation": evidence.operation,
                                                "doi": doi, "url": evidence.source_url})):
        raise BiblioError("invalid_result_provenance")


class BiblioLab:
    """Pure explicit fixture path; no network, retries, cache or live mode."""
    def __init__(self, *, fixture_transport: Callable[[str], RawResponse] | None = None):
        if fixture_transport is not None and not callable(fixture_transport):
            raise BiblioError("invalid_transport_policy")
        self._transport = fixture_transport

    def lookup(self, provider: str, raw_doi: str) -> BibliographicResult:
        doi = normalize_doi(raw_doi)
        url = singleton_url(provider, doi)
        if self._transport is None:
            raise BiblioError("live_disabled")
        try:
            response = self._transport(url)
        except Exception:
            raise BiblioError("fixture_transport_failed") from None
        obj = _decode(url, response)
        value = (_crossref if provider == CROSSREF else _openalex)(obj, doi)
        _validate_work(value)
        operation = provider + ".work.get_by_doi"
        evidence = Evidence(VERSION, operation, url, datetime.now(timezone.utc).isoformat(),
                            response.status, "fixture", _digest({"version": VERSION,
                            "operation": operation, "doi": doi, "url": url}),
                            sha256(response.body).hexdigest(), _digest(asdict(value)),
                            len(response.body), "fixture_no_charge", 0)
        return BibliographicResult(value, evidence)


def combine_same_doi(a: BibliographicResult, b: BibliographicResult) -> SameDoiGroup:
    """Exact DOI dedup only; both source records and receipts are retained.

    This does NOT resolve study-family relations or establish scientific
    equivalence of translations, preprints, corrections or distinct DOIs.
    """
    if type(a) is not BibliographicResult or type(b) is not BibliographicResult:
        raise BiblioError("invalid_result")
    for result in (a, b):
        doi = _validate_work(result.value)
        _validate_evidence(result.value, result.evidence, doi)
    if a.value.doi != b.value.doi:
        raise BiblioError("different_dois_not_mergeable")
    if {a.value.provider, b.value.provider} != {CROSSREF, OPENALEX}:
        raise BiblioError("duplicate_provider")
    fields = []
    # Absence is not a contradiction. Dates of different precision, or
    # titles in different languages with no exact match, merit inspection.
    for name in ("publication_year", "publication_date", "work_type"):
        # Work-type labels come from different taxonomies; mismatch is a raw
        # field discrepancy, not a conclusion that studies differ.
        left, right = getattr(a.value, name), getattr(b.value, name)
        if left is not None and right is not None and left != right:
            fields.append(name)
    if not ({t.casefold() for t in a.value.titles} & {t.casefold() for t in b.value.titles}):
        fields.append("titles")
    return SameDoiGroup(a.value.doi, tuple(sorted((a, b), key=lambda x: x.value.provider)), tuple(fields))
