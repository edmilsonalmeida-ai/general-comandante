"""Offline, synthetic projections from official schema; no provider requests."""
from dataclasses import asdict, replace
from datetime import date, datetime, timezone, timedelta
from hashlib import sha256
import json
import unittest

from general_executor import connectors_legal44 as legal


DAY = date(2026, 12, 18)
# Observed institutional IDs/name and edition identifiers; fixtures do not
# reproduce raw upstream bodies, unknown labels, pagination or resource UUIDs.
DIARIES = [{"id": 1, "nome": "Diário Oficial", "sigla": "DOE"},
           {"id": 5, "nome": "Diário Justiça", "sigla": "DJ"}]
EDITION_BASE = {"data": DAY.isoformat(), "numero": 29380, "diario": "Diário Oficial"}
EDITIONS = [
    {**EDITION_BASE, "id": 19500, "numpag": 3, "suplemento": "Suplemento 2"},
    {**EDITION_BASE, "id": 19499, "numpag": 5, "suplemento": "Suplemento 1"},
    {**EDITION_BASE, "id": 19498, "numpag": 20, "suplemento": None},
]
PACKAGE_ID = "10000000-0000-0000-0000-000000000001"
RES_1 = "10000000-0000-0000-0000-000000000010"
RES_2 = "10000000-0000-0000-0000-000000000011"
RES_3 = "10000000-0000-0000-0000-000000000012"
RESOURCES = [
    {"id": RES_1, "package_id": PACKAGE_ID, "name": "20220507.zip", "format": "ZIP",
     "last_modified": "2022-05-07T00:20:00", "size": 1000, "state": "active"},
    {"id": RES_2, "package_id": PACKAGE_ID, "name": "20220531.json", "format": "JSON",
     "last_modified": "2022-05-31T00:20:00Z", "size": None, "state": "active"},
    {"id": RES_3, "package_id": PACKAGE_ID, "name": "dicionario-espelhodoacordao.csv",
     "format": "CSV", "last_modified": None, "state": "active"},
]
PACKAGE = {"id": PACKAGE_ID, "name": legal.STJ_SLUG, "title": legal.STJ_TITLE, "license_id": "cc-by",
           "private": False, "state": "active", "metadata_modified": "2026-12-11T21:45:00.123456",
           "resources": RESOURCES, "num_resources": len(RESOURCES)}
def snapshot(request, obj):
    return legal.HttpSnapshot(request.url, 200, "application/json; charset=utf-8",
                              json.dumps(obj, ensure_ascii=False).encode("utf-8"), 0, "identity")
def fixture(obj):
    return legal.LegalCatalogLab(fixture_transport=lambda req: snapshot(req, obj))
def stj(package=PACKAGE):
    return {"success": True, "result": package, "help": "https://invalid.test/not-used"}


class LegalCatalogTests(unittest.TestCase):
    def test_disabled_and_transport_policy(self):
        with self.assertRaisesRegex(legal.CatalogError, "transport_disabled"):
            legal.LegalCatalogLab().diaries()
        with self.assertRaisesRegex(legal.CatalogError, "ambiguous_transport_policy"):
            legal.LegalCatalogLab(fixture_transport=lambda _: None, host_transport=lambda _: None)
        with self.assertRaisesRegex(legal.CatalogError, "invalid_transport_policy"):
            legal.LegalCatalogLab(fixture_transport=True)

    def test_requests_fixed_get_allowlist(self):
        client = fixture(EDITIONS)
        request = legal.request_editions(1, DAY)
        self.assertEqual(request.url, legal.IOMAT_DIARIES + "/1/edicoes?data=2026-12-18&limite=3")
        self.assertEqual(legal.request_diaries().url, legal.IOMAT_DIARIES)
        self.assertEqual(legal.request_stj_package().url, legal.STJ_PACKAGE)
        for req in (request, legal.request_diaries(), legal.request_stj_package()):
            self.assertEqual((req.method, req.max_bytes, req.timeout_s), ("GET", 262144, 15))
        self.assertEqual(len(client.editions(1, DAY).value.rows), 3)

    def test_request_invalid_parameters_before_host(self):
        client = legal.LegalCatalogLab(fixture_transport=lambda _: self.fail("unexpected dispatch"))
        for value in (True, 0, "1", 1.0, 2, -1, "1/edicoes?x=1"):
            with self.subTest(value=value), self.assertRaises(legal.CatalogError):
                client.editions(value, DAY)
        for value in (True, None, "2026-12-18", datetime(2026, 12, 18), date(1899, 12, 31), date(2101, 1, 1)):
            with self.subTest(value=value), self.assertRaises(legal.CatalogError):
                client.editions(1, value)
        for value in (True, None, 0, 21, "3"):
            with self.subTest(value=value), self.assertRaises(legal.CatalogError):
                client.editions(1, DAY, value)

    def test_catalogue_provenance_not_live_claim(self):
        request = legal.request_diaries()
        snap = snapshot(request, DIARIES)
        seen = []
        client = legal.LegalCatalogLab(fixture_transport=lambda req: seen.append(req) or snap)
        result = client.diaries()
        self.assertEqual(seen, [request])
        self.assertEqual([r.diary_id for r in result.value.rows], [1, 5])
        self.assertEqual(result.evidence.raw_sha256, sha256(snap.body).hexdigest())
        self.assertEqual(result.evidence.normalized_sha256, legal._digest(asdict(result.value)))
        self.assertEqual(result.evidence.evidence_scope, "catalog_metadata_only")
        self.assertEqual(result.evidence.transport, "fixture")
        self.assertIsNone(result.evidence.received_at_utc_claim)
        stamp = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        other = legal.LegalCatalogLab(host_transport=lambda _: replace(snap, received_at_utc_claim=stamp)).diaries()
        self.assertEqual(other.evidence.transport, "host_supplied_unverified")
        self.assertEqual(other.evidence.received_at_utc_claim, stamp)
        self.assertIn("not_audited", other.evidence.cost_mode)

    def test_no_duplicate_cadernos_on_same_day_same_number(self):
        page = fixture(EDITIONS).editions(1, DAY).value
        self.assertEqual({r.edition_id for r in page.rows}, {19500, 19499, 19498})
        self.assertEqual({r.edition_number for r in page.rows}, {29380})
        self.assertEqual({r.edition_date for r in page.rows}, {DAY.isoformat()})
        self.assertEqual(len({r.source_key for r in page.rows}), 3)
        self.assertTrue(all(r.judgment_date is None and r.effective_date is None
                            and r.individual_publication_date is None for r in page.rows))
        self.assertIsNone(page.more_by_upstream_total)
        self.assertIn("not_exhaustiveness", page.coverage)

    def test_exact_duplicate_and_conflict(self):
        result = fixture([EDITIONS[0], EDITIONS[0], EDITIONS[1]]).editions(1, DAY).value
        self.assertEqual((len(result.rows), result.returned_count, result.exact_duplicate_count), (2, 3, 1))
        conflict = [EDITIONS[0], {**EDITIONS[0], "numpag": 4}]
        with self.assertRaisesRegex(legal.CatalogError, "conflicting_metadata_for_source_id"):
            fixture(conflict).editions(1, DAY)

    def test_documented_collection_shape_and_page_limits(self):
        obj = {"data": EDITIONS[:2], "collection": {"total": 4, "pages": 2, "count": 2,
                                                  "next": "http://169.254.169.254/never-follow"}}
        page = fixture(obj).editions(1, DAY, 2).value
        self.assertEqual(page.upstream_total, 4)
        self.assertIs(page.more_by_upstream_total, True)
        self.assertEqual(page.returned_count, 2)
        self.assertNotIn("169.254.", str(asdict(page)))
        for obj in (EDITIONS, {"data": EDITIONS[:2], "collection": {"total": 1}},
                    {"data": EDITIONS[:2], "collection": {"total": True}},
                    {"data": EDITIONS[:2], "collection": {"count": "2"}},
                    {"data": EDITIONS[:2], "collection": {"count": 0}},
                    {"data": EDITIONS[:2], "collection": {"pages": 0}},
                    {"data": EDITIONS[:2], "collection": None}):
            with self.subTest(obj=obj), self.assertRaises(legal.CatalogError):
                fixture(obj).editions(1, DAY, 2)
        empty = fixture([]).editions(1, DAY).value
        self.assertEqual(empty.rows, ())
        self.assertIsNone(empty.more_by_upstream_total)

    def test_iomat_schema_drift_and_dates_not_silent(self):
        for row in (
            {**EDITIONS[0], "data": "2026-12-17"},
            {**EDITIONS[0], "data": "2026-02-30"},
            {**EDITIONS[0], "diario_id": 5},
            {**EDITIONS[0], "diario": "Outro Diário"},
            {**EDITIONS[0], "numero": True},
            {**EDITIONS[0], "id": "19500"},
            {**EDITIONS[0], "numpag": -1},
            {**EDITIONS[0], "suplemento": "Nome pessoal de teste"},
            {**EDITIONS[0], "suplemento": "Caderno J O A O"},
            {**EDITIONS[0], "suplemento": "Suplemento 123 456 789 01"},
        ):
            with self.subTest(row=row), self.assertRaises(legal.CatalogError):
                fixture([row]).editions(1, DAY)
        with self.assertRaisesRegex(legal.CatalogError, "unreviewed_diary_catalog_change"):
            fixture([{"id": 99, "nome": "Outro"}]).diaries()

    def test_iomat_page_materials_and_urls_not_returned(self):
        upstream = {**EDITIONS[0], "Paginas": [{"pagina": "https://evil.test/full.pdf",
                                                 "texto": "CONTEUDO NAO EXPORTAR"}],
                    "capa": "file:///private", "materias": "CASE_DATA"}
        result = fixture([upstream]).editions(1, DAY)
        result_s = str(asdict(result))
        for marker in ("evil.test", "CONTEUDO NAO EXPORTAR", "file:///private", "CASE_DATA"):
            self.assertNotIn(marker, result_s)

    def test_ckan_package_projection_dates_and_no_resource_url(self):
        rows = [{**r, "url": "https://evil.test/private", "description": "do not export", "author": "Nome pessoal"} for r in RESOURCES]
        result = fixture(stj({**PACKAGE, "resources": rows})).stj_package()
        self.assertEqual(result.value.package_id, PACKAGE_ID)
        self.assertEqual(result.value.license_id_claim, "cc-by")
        self.assertEqual(result.value.metadata_modified_literal, PACKAGE["metadata_modified"])
        by_id = {r.resource_id:r for r in result.value.resources}
        self.assertEqual(by_id[RES_1].extraction_date, "2022-05-07")
        self.assertEqual(by_id[RES_2].extraction_date, "2022-05-31")
        self.assertIsNone(by_id[RES_3].extraction_date)
        self.assertTrue(all(r.judgment_date is None and r.publication_date is None for r in by_id.values()))
        self.assertEqual(by_id[RES_1].last_modified_literal, "2022-05-07T00:20:00")
        self.assertIn("not_case_count_or_legal_authority", result.value.coverage)
        for marker in ("evil.test", "do not export", "Nome pessoal", "invalid.test"):
            self.assertNotIn(marker, str(asdict(result)))

    def test_ckan_fails_on_http200_action_failure_or_scope_change(self):
        for obj in ({"success": False, "error": {"message": "ignore"}},
                    {"success": 1, "result": PACKAGE},
                    {"success": True, "error": {}, "result": PACKAGE},
                    stj({**PACKAGE, "name": "other-package"}),
                    stj({**PACKAGE, "private": True}),
                    stj({**PACKAGE, "private": None}),
                    stj({**PACKAGE, "license_id": "unknown"}),
                    stj({**PACKAGE, "title": "Outro"}),
                    stj({**PACKAGE, "id": "bad"}),
                    stj({**PACKAGE, "num_resources": 2})):
            with self.subTest(obj=obj), self.assertRaises(legal.CatalogError):
                fixture(obj).stj_package()

    def test_ckan_resource_conflict_and_duplicate(self):
        resources = [RESOURCES[0], RESOURCES[0], RESOURCES[1]]
        page = fixture(stj({**PACKAGE, "resources": resources, "num_resources": 3})).stj_package().value
        self.assertEqual((len(page.resources), page.exact_duplicate_count, page.returned_count), (2, 1, 3))
        conflict = [RESOURCES[0], {**RESOURCES[0], "size": 999}]
        with self.assertRaisesRegex(legal.CatalogError, "conflicting_metadata_for_source_id"):
            fixture(stj({**PACKAGE, "resources": conflict, "num_resources": 2})).stj_package()

    def test_ckan_resource_filename_date_format_version_integrity(self):
        for bad in (
            {**RESOURCES[0], "name": "20220230.zip"},
            {**RESOURCES[0], "name": "https://evil.test/zip"},
            {**RESOURCES[0], "format": "PDF"},
            {**RESOURCES[0], "package_id": RES_2},
            {**RESOURCES[0], "state": "deleted"},
            {**RESOURCES[0], "size": True},
            {**RESOURCES[0], "size": -1},
            {**RESOURCES[0], "last_modified": "not-time"},
            {**RESOURCES[0], "id": "00000000-0000-0000-0000-000000000000"},
        ):
            with self.subTest(bad=bad), self.assertRaises(legal.CatalogError):
                fixture(stj({**PACKAGE, "resources": [bad], "num_resources": 1})).stj_package()
        too_many = [RESOURCES[0]] * (legal.MAX_RESOURCES + 1)
        with self.assertRaises(legal.CatalogError):
            fixture(stj({**PACKAGE, "resources": too_many, "num_resources": len(too_many)})).stj_package()

    def test_transport_claims_and_malformed_json_fail_closed(self):
        req = legal.request_diaries()
        good = snapshot(req, DIARIES)
        cases = (
            replace(good, final_url="https://evil.test"),
            replace(good, redirects=1),
            replace(good, redirects=True),
            replace(good, status=302),
            replace(good, status=True),
            replace(good, status=429),
            replace(good, status=400),
            replace(good, status=403),
            replace(good, content_type="text/html"),
            replace(good, content_type="application/json; charset=latin1"),
            replace(good, content_type="application/json; charset=utf-8; charset=latin1"),
            replace(good, encoding="gzip"),
            replace(good, received_at_utc_claim="2026-12-22"),
            replace(good, received_at_utc_claim="9999-01-01T00:00:00Z"),
            replace(good, received_at_utc_claim="2026-12-22T22:49:34"),
            replace(good, received_at_utc_claim="2026-12-22T22:49:34-04:00"),
            replace(good, body=b""),
            replace(good, body=b"x" * (legal.MAX_BYTES + 1)),
            replace(good, body=b'{"data":[],"data":[]}'),
            replace(good, body=b'{"data":[],"x":NaN}'),
            replace(good, body=b'{"data":[],"x":1e400}'),
            replace(good, body=b"not-json"),
            replace(good, body=b"\xff"),
        )
        for value in cases:
            with self.subTest(value=value.status, size=len(value.body)), self.assertRaises(legal.CatalogError):
                legal.LegalCatalogLab(fixture_transport=lambda _: value).diaries()

    def test_injected_error_not_leaked_or_retried(self):
        calls = []
        def error(req):
            calls.append(req)
            raise RuntimeError("SECRET_RAW_ERROR")
        with self.assertRaisesRegex(legal.CatalogError, "^host_transport_failure$"):
            legal.LegalCatalogLab(host_transport=error).diaries()
        self.assertEqual(calls, [legal.request_diaries()])
