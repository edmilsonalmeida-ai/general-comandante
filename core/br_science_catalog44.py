"""Pure inactive LAB projections for official CAPES and SciELO catalogues.

No transport, data storage, pagination, full text, credentials or paid actions.
Input dictionaries are untrusted and not proof of network provenance.
"""
from dataclasses import dataclass
from datetime import date, datetime
import re

DATASET_ID = "dbb9b83e-7779-4b99-89d2-1ff8099f36f6"
DATASET_SLUG = "2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil"
RESOURCE_ID = "87133ba7-ac99-4d87-966e-8f580bc96231"
CKAN = "https://dadosabertos.capes.gov.br"
DOWNLOAD = (f"{CKAN}/dataset/{DATASET_ID}/resource/{RESOURCE_ID}"
            "/download/br-capes-btd-2024-2025-12-01.csv")
SCIELO_ISSN = "2179-0892"
FIELDS = ("_id", "AN_BASE", "CD_PROGRAMA", "NM_PROGRAMA", "CD_ENTIDADE_CAPES",
          "SG_ENTIDADE_ENSINO", "NM_ENTIDADE_ENSINO", "ID_ADD_PRODUCAO_INTELECTUAL")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
PID = re.compile(r"S2179-0892[0-9]{13}")
DOI_LITERAL = re.compile(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]{1,200}")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class CatalogError(ValueError):
    pass


def require(ok, error):
    if not ok:
        raise CatalogError(error)


def dictionary(value):
    require(type(value) is dict, "OBJECT_REQUIRED")
    return value


@dataclass(frozen=True)
class CatalogPlan:
    source: str
    operation: str
    url: str
    availability: str
    transport_enabled: bool = False
    metadata_only: bool = True


PLANS = (
    CatalogPlan("CAPES", "package_show", f"{CKAN}/api/3/action/package_show?id={DATASET_SLUG}",
                "previous_public_get_verified"),
    CatalogPlan("CAPES", "resource_show", f"{CKAN}/api/3/action/resource_show?id={RESOURCE_ID}",
                "previous_public_get_verified"),
    CatalogPlan("CAPES", "datastore_schema", f"{CKAN}/api/3/action/datastore_search?resource_id={RESOURCE_ID}&limit=0",
                "previous_public_get_verified"),
    CatalogPlan("SciELO", "article_identifiers",
                "https://articlemeta.scielo.org/api/v1/article/identifiers/"
                "?issn=2179-0892&collection=scl&limit=1&from=2025-01-01&until=2025-12-31",
                "blocked_timeout"),
)


@dataclass(frozen=True)
class CatalogProjection:
    source: str
    operation: str
    fields: tuple
    coverage_complete: bool = False
    fulltext_verified: bool = False
    license_verified: bool = False
    network_receipt_verified: bool = False


def ckan(value):
    v = dictionary(value)
    require(v.get("success") is True and "error" not in v, "CKAN_UNSUCCESSFUL")
    return dictionary(v.get("result"))


def parse_capes_package(value):
    v = ckan(value)
    require(v.get("id") == DATASET_ID and v.get("name") == DATASET_SLUG,
            "DATASET_IDENTITY_MISMATCH")
    require(v.get("private") is False, "PACKAGE_PUBLIC_STATUS_NOT_VERIFIED")
    resources = v.get("resources")
    require(type(resources) is list and 0 < len(resources) <= 1000,
            "RESOURCE_LIST_INVALID")
    ids = []
    for entry in resources:
        i = dictionary(entry).get("id")
        require(type(i) is str and UUID.fullmatch(i), "RESOURCE_ID_INVALID")
        ids.append(i)
    require(len(set(ids)) == len(ids) and RESOURCE_ID in ids, "RESOURCE_LIST_MISMATCH")
    return CatalogProjection("CAPES", "package_show",
                             (("dataset_id", DATASET_ID), ("dataset_slug", DATASET_SLUG),
                              ("listed_resource_count", len(ids)), ("target_resource_id", RESOURCE_ID)))


def parse_capes_resource(value):
    v = ckan(value)
    require(v.get("id") == RESOURCE_ID and v.get("url") == DOWNLOAD
            and v.get("name") == "BR-CAPES-BTD-2024-2025-12-01"
            and v.get("format") == "CSV" and v.get("datastore_active") is True,
            "RESOURCE_METADATA_MISMATCH")
    size, stamp = v.get("size"), v.get("last_modified")
    require(type(size) is int and 0 < size <= 10**12, "DECLARED_FILE_SIZE_INVALID")
    require(type(stamp) is str and 19 <= len(stamp) <= 35, "TIMESTAMP_INVALID")
    try:
        parsed = datetime.fromisoformat(stamp)
        require("T" in stamp and not parsed.tzinfo, "UNSUPPORTED_PROVIDER_TIMESTAMP")
    except ValueError as exc:
        raise CatalogError("TIMESTAMP_INVALID") from exc
    return CatalogProjection("CAPES", "resource_show",
                             (("resource_id", RESOURCE_ID), ("declared_csv_size_bytes", size),
                              ("provider_modified_at_timezone_unspecified", stamp)))


def parse_capes_datastore_schema(value):
    v = ckan(value)
    require(v.get("resource_id") == RESOURCE_ID, "DATASTORE_IDENTITY_MISMATCH")
    require(type(v.get("records")) is list and not v["records"], "ROWS_NOT_PERMITTED")
    total, fields = v.get("total"), v.get("fields")
    require(type(total) is int and 0 <= total <= 10**12, "PREVIEW_COUNT_INVALID")
    require(type(fields) is list and len(FIELDS) <= len(fields) <= 512, "SCHEMA_INVALID")
    names = []
    for item in fields:
        name = dictionary(item).get("id")
        require(type(name) is str and 0 < len(name) <= 128 and name.isascii()
                and name.isidentifier(), "FIELD_NAME_INVALID")
        names.append(name)
    require(len(set(names)) == len(names) and set(FIELDS) <= set(names),
            "SCHEMA_MISMATCH")
    return CatalogProjection("CAPES", "datastore_schema",
                             (("resource_id", RESOURCE_ID),
                              ("reported_preview_count_not_population", total),
                              ("recognized_schema_fields", FIELDS),
                              ("rows_ingested", 0)))


def parse_scielo_identifiers_fixture(value):
    """Reference-schema-only; availability remains blocked, no live receipt."""
    v = dictionary(value)
    meta = dictionary(v.get("meta"))
    require(type(meta.get("limit")) is int and meta["limit"] == 1
            and type(meta.get("offset")) is int and meta["offset"] == 0,
            "SCIELO_UNEXPECTED_PAGE")
    filters = dictionary(meta.get("filter"))
    require(("collection" not in filters or filters["collection"] == "scl")
            and ("issn" not in filters or filters["issn"] == SCIELO_ISSN),
            "SCIELO_FILTER_SCOPE_MISMATCH")
    period = dictionary(filters.get("processing_date"))
    require(period == {"$gte": "2025-01-01", "$lte": "2025-12-31"},
            "SCIELO_PERIOD_MISMATCH")
    rows = v.get("objects")
    require(type(rows) is list and len(rows) <= 1, "SCIELO_OBJECTS_INVALID")
    out = []
    for row in rows:
        row = dictionary(row)
        pid, doi, stamp = row.get("code"), row.get("doi"), row.get("processing_date")
        require(type(pid) is str and PID.fullmatch(pid) and row.get("collection") == "scl",
                "SCIELO_IDENTIFIER_SCOPE_MISMATCH")
        require(doi is None or (type(doi) is str and DOI_LITERAL.fullmatch(doi)),
                "SCIELO_DOI_UNSUPPORTED_LITERAL")
        require(type(stamp) is str and DAY.fullmatch(stamp), "SCIELO_DATE_INVALID")
        try:
            parsed = date.fromisoformat(stamp)
        except ValueError as exc:
            raise CatalogError("SCIELO_DATE_INVALID") from exc
        require(parsed.year == 2025, "SCIELO_PERIOD_MISMATCH")
        out.append((pid, doi, stamp))
    return CatalogProjection("SciELO", "article_identifiers_documented_fixture_only",
                             (("availability", "blocked_timeout"), ("identifiers", tuple(out)),
                              ("date_kind", "processing_date_not_publication_date")))
