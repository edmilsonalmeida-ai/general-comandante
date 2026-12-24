import unittest
from copy import deepcopy
from dataclasses import asdict
from core import br_science_catalog44 as m


def success(**kw):
    return {"success": True, "result": kw}


# Provider-observed field projections; not complete raw responses or receipts.
PACKAGE = success(id=m.DATASET_ID, name=m.DATASET_SLUG, private=False,
                  resources=[{"id": m.RESOURCE_ID}])
RESOURCE = success(id=m.RESOURCE_ID, name="BR-CAPES-BTD-2024-2025-12-01",
                   url=m.DOWNLOAD, format="CSV", datastore_active=True,
                   size=506649988, last_modified="2025-11-19T18:08:16.958378")
SCHEMA = success(resource_id=m.RESOURCE_ID, total=2000, records=[],
                 fields=[{"id": f} for f in m.FIELDS])
# Synthetic extrapolation of the documented response schema, NOT actual PID.
SCIELO = {"meta": {"limit": 1, "offset": 0, "filter": {
    "processing_date": {"$gte": "2025-01-01", "$lte": "2025-12-31"}}},
    "objects": [{"code": "S2179-08922025000000001", "collection": "scl",
                 "doi": None, "processing_date": "2025-07-02"}]}


class CatalogueTest(unittest.TestCase):
    def test_disabled_plans(self):
        self.assertEqual(len(m.PLANS), 4)
        for p in m.PLANS:
            self.assertFalse(p.transport_enabled)
            self.assertTrue(p.metadata_only)
            self.assertTrue(p.url.startswith("https://"))
        self.assertEqual(m.PLANS[-1].availability, "blocked_timeout")

    def test_package_projected(self):
        p = m.parse_capes_package(PACKAGE)
        self.assertEqual(dict(p.fields)["listed_resource_count"], 1)
        self.assertEqual(dict(p.fields)["target_resource_id"], m.RESOURCE_ID)

    def test_resource_projected(self):
        r = m.parse_capes_resource(RESOURCE)
        self.assertEqual(dict(r.fields)["declared_csv_size_bytes"], 506649988)
        self.assertFalse(r.coverage_complete)
        self.assertFalse(r.network_receipt_verified)

    def test_preview_never_population(self):
        p = m.parse_capes_datastore_schema(SCHEMA)
        self.assertEqual(dict(p.fields)["reported_preview_count_not_population"], 2000)
        self.assertEqual(dict(p.fields)["rows_ingested"], 0)
        self.assertFalse(p.coverage_complete)

    def test_flags_not_verified(self):
        for f, v in ((m.parse_capes_package, PACKAGE), (m.parse_capes_resource, RESOURCE),
                     (m.parse_capes_datastore_schema, SCHEMA),
                     (m.parse_scielo_identifiers_fixture, SCIELO)):
            p = f(v)
            for flag in ("coverage_complete", "fulltext_verified", "license_verified",
                         "network_receipt_verified"):
                self.assertIs(getattr(p, flag), False)

    def test_unsupported_shapes_and_success(self):
        for v in (None, 1, [], {"success": 1, "result": {}}, {"success": False},
                  {"success": True, "result": []}):
            for f in (m.parse_capes_package, m.parse_capes_resource, m.parse_capes_datastore_schema):
                with self.assertRaises(m.CatalogError):
                    f(v)

    def test_ckan_contradictory_error(self):
        for f, fixture in ((m.parse_capes_package, PACKAGE), (m.parse_capes_resource, RESOURCE),
                           (m.parse_capes_datastore_schema, SCHEMA)):
            for err in (None, {}, {"message": "contradictory"}):
                v = deepcopy(fixture); v["error"] = err
                with self.assertRaises(m.CatalogError):
                    f(v)

    def test_public_package_explicit(self):
        for bad in (True, 0, 1, None, "false"):
            v = deepcopy(PACKAGE); v["result"]["private"] = bad
            with self.assertRaises(m.CatalogError):
                m.parse_capes_package(v)
        v = deepcopy(PACKAGE); del v["result"]["private"]
        with self.assertRaises(m.CatalogError):
            m.parse_capes_package(v)

    def test_package_identity(self):
        for key, value in (("name", "elsewhere"), ("id", m.RESOURCE_ID)):
            v = deepcopy(PACKAGE); v["result"][key] = value
            with self.assertRaises(m.CatalogError):
                m.parse_capes_package(v)

    def test_resource_list_duplicate(self):
        for bad in ([{"id": m.RESOURCE_ID}]*2, [None], [], [{"id": "invalid"}]):
            v = deepcopy(PACKAGE); v["result"]["resources"] = bad
            with self.assertRaises(m.CatalogError):
                m.parse_capes_package(v)

    def test_resource_untrusted_urls(self):
        for uri in ("http://example.org/", m.DOWNLOAD + "?redirect=x", "https://evil.test/"):
            v = deepcopy(RESOURCE); v["result"]["url"] = uri
            with self.assertRaises(m.CatalogError):
                m.parse_capes_resource(v)

    def test_resource_size_and_date(self):
        for key, value in (("size", True), ("size", -1), ("size", 1.5),
                           ("last_modified", "2025-02-30T12:00:00"),
                           ("last_modified", "invalid"), ("datastore_active", 1)):
            v = deepcopy(RESOURCE); v["result"][key] = value
            with self.assertRaises(m.CatalogError):
                m.parse_capes_resource(v)

    def test_no_rows(self):
        for bad in ([{"name": "NOT_RETURNED"}], {}, None):
            v = deepcopy(SCHEMA); v["result"]["records"] = bad
            with self.assertRaises(m.CatalogError):
                m.parse_capes_datastore_schema(v)

    def test_schema_malformed(self):
        for key, value in (("total", True), ("total", -1),
                           ("resource_id", m.DATASET_ID), ("fields", [{}]),
                           ("fields", SCHEMA["result"]["fields"]+[{"id": "_id"}])):
            v = deepcopy(SCHEMA); v["result"][key] = value
            with self.assertRaises(m.CatalogError):
                m.parse_capes_datastore_schema(v)

    def test_preview_count_bounded_and_serializable(self):
        v = deepcopy(SCHEMA); v["result"]["total"] = 10**12
        p = m.parse_capes_datastore_schema(v)
        self.assertEqual(dict(p.fields)["reported_preview_count_not_population"], 10**12)
        import json
        json.dumps(asdict(p))
        for bad in (10**12 + 1, 10**10000):
            v["result"]["total"] = bad
            with self.assertRaises(m.CatalogError):
                m.parse_capes_datastore_schema(v)

    def test_scielo_reference_fixture_only(self):
        p = m.parse_scielo_identifiers_fixture(SCIELO)
        self.assertEqual(dict(p.fields)["availability"], "blocked_timeout")
        self.assertEqual(dict(p.fields)["date_kind"], "processing_date_not_publication_date")
        self.assertIsNone(dict(p.fields)["identifiers"][0][1])

    def test_scielo_empty_means_no_fixture_rows_not_coverage(self):
        v = deepcopy(SCIELO); v["objects"] = []
        p = m.parse_scielo_identifiers_fixture(v)
        self.assertFalse(p.coverage_complete)
        self.assertEqual(dict(p.fields)["identifiers"], ())

    def test_scielo_scope_date_and_doi(self):
        for key, value in (("collection", "spa"), ("code", "evil"),
                           ("code", "S0100-879X1998000800011"),
                           ("processing_date", "2024-01-01"), ("processing_date", "2025-02-30"),
                           ("doi", "https://evil.test/x"), ("doi", True)):
            v = deepcopy(SCIELO); v["objects"][0][key] = value
            with self.assertRaises(m.CatalogError):
                m.parse_scielo_identifiers_fixture(v)

    def test_scielo_page_and_meta(self):
        for key, value in (("limit", True), ("limit", 2), ("offset", 1), ("filter", [])):
            v = deepcopy(SCIELO); v["meta"][key] = value
            with self.assertRaises(m.CatalogError):
                m.parse_scielo_identifiers_fixture(v)

    def test_scielo_filter_scope(self):
        v = deepcopy(SCIELO)
        v["meta"]["filter"].update(collection="scl", issn=m.SCIELO_ISSN)
        m.parse_scielo_identifiers_fixture(v)
        for key, bad in (("collection", "spa"), ("issn", "0000-0000"),
                         ("collection", None), ("issn", [])):
            w = deepcopy(v); w["meta"]["filter"][key] = bad
            with self.assertRaises(m.CatalogError):
                m.parse_scielo_identifiers_fixture(w)

    def test_scielo_extra_period_operator(self):
        v = deepcopy(SCIELO)
        v["meta"]["filter"]["processing_date"]["$gt"] = "2025-12-31"
        with self.assertRaises(m.CatalogError):
            m.parse_scielo_identifiers_fixture(v)

    def test_unrecognized_content_not_returned(self):
        v = deepcopy(SCIELO)
        v["objects"][0]["body"] = "PRIVATE_CONTENT_NOT_RETURNED"
        v["objects"][0]["title"] = "PRIVATE_CONTENT_NOT_RETURNED"
        self.assertNotIn("PRIVATE_CONTENT_NOT_RETURNED", repr(asdict(m.parse_scielo_identifiers_fixture(v))))
        for f, fixture in ((m.parse_capes_package, PACKAGE), (m.parse_capes_resource, RESOURCE),
                           (m.parse_capes_datastore_schema, SCHEMA)):
            v = deepcopy(fixture); v["result"]["arbitrary"] = "PRIVATE_CONTENT_NOT_RETURNED"
            self.assertNotIn("PRIVATE_CONTENT_NOT_RETURNED", repr(asdict(f(v))))


if __name__ == "__main__":
    unittest.main()
