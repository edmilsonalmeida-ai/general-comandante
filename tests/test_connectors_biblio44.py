"""Projection fixtures, not captured HTTP bodies or provider receipts."""
from dataclasses import asdict, replace
from hashlib import sha256
import json
import unittest

from general_executor.connectors_biblio44 import (
    BiblioError, BiblioLab, CROSSREF, OPENALEX, MAX_BYTES, RawResponse,
    combine_same_doi, normalize_doi, singleton_url,
)

DOI = "10.11606/issn.2179-0892.geousp.2025.232084"
CROSS = {"status": "ok", "message-type": "work", "message": {
    "DOI": DOI, "title": ["Por uma Educação Geográfica Poderosa", "For a Powerful Geography Education",
                           "Hacia una educación geográfica potente"],
    "published": {"date-parts": [[2025, 7, 2]]}, "type": "journal-article",
}}
ALEX = {"id": "https://openalex.org/W7213534529", "doi": "https://doi.org/" + DOI,
        "display_name": "Por uma Educação Geográfica Poderosa", "publication_year": 2025,
        "open_access": {"is_oa": True, "oa_status": "diamond",
                        "oa_url": "https://revistas.usp.br/geousp/article/download/232084/214818"}}


def fixture(provider, body, doi=DOI, **kw):
    return RawResponse(singleton_url(provider, doi), 200, "application/json", json.dumps(body).encode(), **kw)


class Bibliographic44Tests(unittest.TestCase):
    def test_normalize_supported_wrappers_and_case(self):
        self.assertEqual(normalize_doi(DOI.upper()), DOI)
        self.assertEqual(normalize_doi("DOI:" + DOI.upper()), DOI)
        self.assertEqual(normalize_doi("HTTPS://DOI.ORG/" + DOI), DOI)

    def test_reject_unsafe_identifiers(self):
        for value in (None, 4, True, "", " " + DOI, DOI + "\n", DOI + "?x=1", DOI + "#foo",
                      DOI + "%2f", DOI + "\\host", "10.1234/a/../b", "10.1234/a/./b",
                      "10.1234/a//b", "10.1234/a/", "https://doi.org.evil/" + DOI,
                      "https://user@doi.org/" + DOI, "https://doi.org:443/" + DOI,
                      "http://doi.org/" + DOI, "10.1234/ç", "10.1234/" + "x"*260):
            with self.subTest(value=value), self.assertRaises(BiblioError):
                normalize_doi(value)

    def test_only_fixed_singleton_paths(self):
        self.assertEqual(singleton_url(CROSSREF, DOI), "https://api.crossref.org/works/" + DOI)
        self.assertEqual(singleton_url(OPENALEX, DOI), "https://api.openalex.org/works/https://doi.org/" + DOI)
        self.assertEqual(singleton_url(CROSSREF, "10.1234/a+b;c(d):e"),
                         "https://api.crossref.org/works/10.1234/a%2Bb%3Bc%28d%29%3Ae")
        for provider in ("crossref?search", "https://api.crossref.org", None, True):
            with self.subTest(provider=provider), self.assertRaisesRegex(BiblioError, "invalid_provider"):
                singleton_url(provider, DOI)

    def test_default_disabled_and_callback_required(self):
        with self.assertRaisesRegex(BiblioError, "live_disabled"):
            BiblioLab().lookup(CROSSREF, DOI)
        with self.assertRaisesRegex(BiblioError, "invalid_transport_policy"):
            BiblioLab(fixture_transport="http")
        with self.assertRaises(TypeError):
            BiblioLab(live=True)

    def test_crossref_receipt_only_fixture(self):
        response = fixture(CROSSREF, CROSS)
        calls = []
        lab = BiblioLab(fixture_transport=lambda url: (calls.append(url), response)[1])
        result = lab.lookup(CROSSREF, DOI.upper())
        self.assertEqual(calls, [response.url])
        self.assertEqual(result.value.doi, DOI)
        self.assertEqual(len(result.value.titles), 3)
        self.assertEqual(result.value.publication_date, "2025-07-02")
        self.assertEqual(result.value.work_type, "journal-article")
        self.assertIsNone(result.value.provider_retraction_flag)
        self.assertFalse(result.value.fulltext_verified)
        self.assertFalse(result.value.license_verified)
        self.assertEqual(result.evidence.transport, "fixture")
        self.assertEqual(result.evidence.cost_mode, "fixture_no_charge")
        self.assertEqual(result.evidence.cost_micro_usd, 0)
        self.assertEqual(result.evidence.raw_sha256, sha256(response.body).hexdigest())
        self.assertNotIn("doi.org/", result.value.source_record_id)

    def test_openalex_metadata_only_omit_fulltext_link(self):
        result = BiblioLab(fixture_transport=lambda _: fixture(OPENALEX, ALEX)).lookup(OPENALEX, DOI)
        self.assertEqual(result.value.source_record_id, "https://openalex.org/W7213534529")
        self.assertEqual(result.value.publication_year, 2025)
        self.assertIsNone(result.value.publication_date)
        self.assertTrue(result.value.is_oa)
        self.assertEqual(result.value.oa_status, "diamond")
        self.assertFalse(result.value.fulltext_verified)
        self.assertFalse(result.value.license_verified)
        self.assertFalse(hasattr(result.value, "oa_url"))
        self.assertEqual(result.value.evidence_level, "metadata_only")

    def test_ignores_extraneous_payload_content(self):
        body = {**ALEX, "abstract_inverted_index": {"word": [0]},
                "authorships": [{"author": {"display_name": "synthetic author"},
                                 "raw_affiliation_strings": ["synthetic institution"]}]}
        result = BiblioLab(fixture_transport=lambda _: fixture(OPENALEX, body)).lookup(OPENALEX, DOI)
        self.assertNotIn("synthetic", repr(result.value))
        self.assertNotIn("abstract", repr(result.value))

    def test_invalid_request_never_calls_callback(self):
        calls = []
        lab = BiblioLab(fixture_transport=lambda url: calls.append(url))
        for provider, doi in (("bad", DOI), (OPENALEX, "10.1234/a?search=1")):
            with self.assertRaises(BiblioError):
                lab.lookup(provider, doi)
        self.assertEqual(calls, [])

    def test_transport_exception_no_retry_or_leak(self):
        calls = []
        def fail(url):
            calls.append(url)
            raise TimeoutError("synthetic hidden provider text")
        with self.assertRaisesRegex(BiblioError, "^fixture_transport_failed$"):
            BiblioLab(fixture_transport=fail).lookup(CROSSREF, DOI)
        self.assertEqual(len(calls), 1)

    def test_response_boundary_rejected(self):
        good = fixture(CROSSREF, CROSS)
        for bad, expected in [
            (None, "invalid_transport_result"),
            (replace(good, url="https://example.org/works/"+DOI), "endpoint_mismatch"),
            (replace(good, redirected=True), "redirect_not_allowed"),
            (replace(good, redirected=1), "redirect_not_allowed"),
            (replace(good, status=302), "http_not_success"),
            (replace(good, status=429), "http_not_success"),
            (replace(good, status=True), "http_not_success"),
            (replace(good, content_type="text/html"), "content_type_mismatch"),
            (replace(good, content_type="application/json; charset=latin1"), "content_type_mismatch"),
            (replace(good, encoding="gzip"), "unsupported_encoding"),
            (replace(good, body=b""), "response_size_limit"),
            (replace(good, body=b" "*(MAX_BYTES+1)), "response_size_limit"),
            (replace(good, body=b"\xff"), "invalid_json"),
            (replace(good, body=b'{"x":1,"x":2}'), "invalid_json"),
            (replace(good, body=b'{"x":NaN}'), "invalid_json"),
            (replace(good, body=b'{"x":1e400}'), "invalid_json"),
            (replace(good, body=b'[]'), "unexpected_schema"),
        ]:
            calls = []
            def transport(url):
                calls.append(url)
                return bad
            with self.subTest(expected=expected), self.assertRaisesRegex(BiblioError, expected):
                BiblioLab(fixture_transport=transport).lookup(CROSSREF, DOI)
            self.assertEqual(len(calls), 1)

    def test_mismatched_record_doi_fails_closed(self):
        wrong = {**CROSS, "message": {**CROSS["message"], "DOI": "10.1234/another"}}
        for provider, body in ((CROSSREF, wrong), (OPENALEX, {**ALEX, "doi": "10.1234/another"})):
            with self.subTest(provider=provider), self.assertRaisesRegex(BiblioError, "record_doi_mismatch"):
                BiblioLab(fixture_transport=lambda _: fixture(provider, body)).lookup(provider, DOI)

    def test_reject_unknown_or_non_doi_return(self):
        for doi in (None, "invalid", "https://evil.test/"+DOI):
            with self.subTest(doi=doi), self.assertRaisesRegex(BiblioError, "record_doi_invalid"):
                BiblioLab(fixture_transport=lambda _: fixture(OPENALEX, {**ALEX, "doi": doi})).lookup(OPENALEX, DOI)

    def test_crossref_bad_title_date_and_singleton_shape(self):
        for changes, code in (
            ({"title": ["<b>metadata</b>"]}, "invalid_title"),
            ({"title": ["bad\nline"]}, "invalid_title"),
            ({"title": "string"}, "invalid_title"),
            ({"title": []}, "invalid_title"),
            ({"published": {"date-parts": [[2025, 2, 29]]}}, "invalid_publication_date"),
            ({"published": {"date-parts": [[True]]}}, "invalid_publication_date"),
            ({"published": {"date-parts": [[10**100]]}}, "invalid_publication_date"),
            ({"published": {"date-parts": [[2025], [2024]]}}, "invalid_publication_date"),
            ({"update-to": "bad"}, "unexpected_update_notice_schema"),
        ):
            obj = {**CROSS, "message": {**CROSS["message"], **changes}}
            with self.subTest(changes=changes), self.assertRaisesRegex(BiblioError, code):
                BiblioLab(fixture_transport=lambda _: fixture(CROSSREF, obj)).lookup(CROSSREF, DOI)
        with self.assertRaisesRegex(BiblioError, "unexpected_crossref_schema"):
            BiblioLab(fixture_transport=lambda _: fixture(CROSSREF, {"status":"ok","message-type":"work-list","message":{"items":[CROSS]}})).lookup(CROSSREF, DOI)

    def test_partial_dates_not_fabricated(self):
        for values, expected in (([2025], "2025"), ([2025, 7], "2025-07")):
            body={**CROSS, "message": {**CROSS["message"], "published": {"date-parts":[values]}}}
            r = BiblioLab(fixture_transport=lambda _: fixture(CROSSREF, body)).lookup(CROSSREF, DOI)
            self.assertEqual(r.value.publication_date, expected)
        body={**CROSS, "message": {k:v for k,v in CROSS["message"].items() if k!="published"}}
        r = BiblioLab(fixture_transport=lambda _: fixture(CROSSREF, body)).lookup(CROSSREF, DOI)
        self.assertIsNone(r.value.publication_date)
        self.assertIsNone(r.value.publication_year)

    def test_openalex_invalid_fields(self):
        for changes, error in (({"id":"https://evil.test/W7213534529"},"invalid_openalex_id"),
                                 ({"publication_year":True},"invalid_publication_date"),
                                 ({"publication_date":"bad"},"invalid_publication_date"),
                                 ({"publication_date":"2024-01-01"},"publication_year_conflict"),
                                 ({"open_access":{"is_oa":"yes"}},"invalid_boolean"),
                                 ({"is_retracted":0},"invalid_boolean")):
            with self.subTest(changes=changes), self.assertRaisesRegex(BiblioError, error):
                BiblioLab(fixture_transport=lambda _: fixture(OPENALEX,{**ALEX,**changes})).lookup(OPENALEX, DOI)

    def test_retraction_flags_not_scientific_decisions(self):
        cross = {**CROSS,"message":{**CROSS["message"],"update-to":[{"type":"retraction"}]}}
        rc=BiblioLab(fixture_transport=lambda _:fixture(CROSSREF,cross)).lookup(CROSSREF,DOI)
        ro=BiblioLab(fixture_transport=lambda _:fixture(OPENALEX,{**ALEX,"is_retracted":True})).lookup(OPENALEX,DOI)
        self.assertTrue(rc.value.update_notice_present)
        self.assertIsNone(rc.value.provider_retraction_flag)
        self.assertTrue(ro.value.provider_retraction_flag)
        self.assertFalse(ro.value.fulltext_verified)

    def test_dedup_exact_doi_retains_both_provenances_without_dispatch(self):
        calls=[]
        def trans(url):
            calls.append(url)
            return ((fixture(CROSSREF,CROSS) if url.startswith("https://api.crossref.org/")
                     else fixture(OPENALEX,ALEX)))
        lab=BiblioLab(fixture_transport=trans)
        c,a=lab.lookup(CROSSREF,DOI),lab.lookup(OPENALEX,DOI)
        group=combine_same_doi(a,c)
        self.assertEqual(group.records,(c,a))
        self.assertEqual(group.doi,DOI)
        self.assertIsNone(group.study_family_id)
        self.assertEqual(group.disagreement_fields,())
        self.assertEqual(len(calls),2)
        self.assertNotEqual(c.evidence.raw_sha256,a.evidence.raw_sha256)

    def test_refuse_distinct_doi_or_duplicate_provider(self):
        c=BiblioLab(fixture_transport=lambda _:fixture(CROSSREF,CROSS)).lookup(CROSSREF,DOI)
        with self.assertRaisesRegex(BiblioError,"duplicate_provider"):
            combine_same_doi(c,c)
        different=DOI+".en"
        other=BiblioLab(fixture_transport=lambda _:fixture(OPENALEX,{**ALEX,"doi":different},doi=different)).lookup(OPENALEX,different)
        with self.assertRaisesRegex(BiblioError,"different_dois_not_mergeable"):
            combine_same_doi(c,other)

    def test_conflicts_not_overwritten(self):
        c=BiblioLab(fixture_transport=lambda _:fixture(CROSSREF,CROSS)).lookup(CROSSREF,DOI)
        a=BiblioLab(fixture_transport=lambda _:fixture(OPENALEX,{**ALEX,"display_name":"Different title","publication_year":2024,"publication_date":"2024-01-01"})).lookup(OPENALEX,DOI)
        g=combine_same_doi(c,a)
        self.assertEqual(g.disagreement_fields,("publication_year","publication_date","titles"))
        self.assertEqual(g.records[0].value.publication_year,2025)
        self.assertEqual(g.records[1].value.publication_year,2024)

    def test_dedup_rejects_inconsistent_receipt(self):
        c=BiblioLab(fixture_transport=lambda _:fixture(CROSSREF,CROSS)).lookup(CROSSREF,DOI)
        a=BiblioLab(fixture_transport=lambda _:fixture(OPENALEX,ALEX)).lookup(OPENALEX,DOI)
        for bad in (replace(a,evidence=replace(a.evidence,source_url="https://evil.test")),
                    replace(a,value=replace(a.value,publication_year=2026)),
                    replace(a,evidence=replace(a.evidence,transport="live_http")),
                    replace(a,evidence=replace(a.evidence,cost_micro_usd=False)),
                    replace(a,evidence=replace(a.evidence,raw_sha256="not-a-hash"))):
            with self.assertRaisesRegex(BiblioError,"invalid_result_provenance"):
                combine_same_doi(c,bad)


    def _pair(self):
        c = BiblioLab(fixture_transport=lambda _: fixture(CROSSREF, CROSS)).lookup(CROSSREF, DOI)
        a = BiblioLab(fixture_transport=lambda _: fixture(OPENALEX, ALEX)).lookup(OPENALEX, DOI)
        return c, a

    def _forge_consistent_digest(self, result, **changes):
        # Mimic an untrusted caller recomputing the public hash. This must not
        # bypass the semantic and shape constraints of the pure fixture API.
        value = replace(result.value, **changes)
        digest = sha256(json.dumps(asdict(value), ensure_ascii=True,
                                   sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()
        return replace(result, value=value, evidence=replace(result.evidence, normalized_sha256=digest))

    def test_forged_fulltext_license_and_evidence_level_rejected_even_with_valid_digest(self):
        c, a = self._pair()
        for changes in ({"fulltext_verified": True}, {"license_verified": True},
                        {"evidence_level": "fulltext_verified"}, {"fulltext_verified": 0}):
            forged = self._forge_consistent_digest(a, **changes)
            with self.subTest(changes=changes), self.assertRaises(BiblioError):
                combine_same_doi(c, forged)

    def test_forged_receipt_timestamp_rejected(self):
        c, a = self._pair()
        for stamp in ("not-time", "2026-02-31T12:00:00+00:00", "2026-12-22T25:00:00+00:00",
                      "2026-12-22T23:00:00-04:00", "2026-12-22T23:00:00", "9999-01-01T00:00:00+00:00", 42):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(BiblioError, "invalid_result_provenance"):
                combine_same_doi(c, replace(a, evidence=replace(a.evidence, captured_at_utc=stamp)))

    def test_forged_invalid_shape_and_source_id_rejected_even_with_valid_digest(self):
        c, a = self._pair()
        for changes in ({"source_record_id": "https://foreign-source.invalid/secret"},
                        {"is_oa": "not-a-bool"}, {"titles": 123}, {"titles": []},
                        {"publication_year": True}, {"provider_retraction_flag": 1},
                        {"update_notice_present": True}):
            forged = self._forge_consistent_digest(a, **changes)
            with self.subTest(changes=changes), self.assertRaises(BiblioError):
                combine_same_doi(c, forged)
        for changes in ({"source_record_id":"https://doi.org/"+DOI}, {"is_oa":False},
                        {"publication_date":"2025-02-30"}, {"provider_retraction_flag":False}):
            with self.subTest(changes=changes), self.assertRaises(BiblioError):
                combine_same_doi(self._forge_consistent_digest(c, **changes), a)

    def test_conflicting_oa_flags_rejected_in_parser_and_combiner(self):
        c, a = self._pair()
        for flag, status in ((False,"diamond"), (True,"closed"), (False,"green"), (True,"not-a-status")):
            body={**ALEX,"open_access":{"is_oa":flag,"oa_status":status}}
            with self.subTest(flag=flag,status=status), self.assertRaises(BiblioError):
                BiblioLab(fixture_transport=lambda _: fixture(OPENALEX,body)).lookup(OPENALEX,DOI)
            with self.subTest(flag=flag,status=status), self.assertRaises(BiblioError):
                combine_same_doi(c,self._forge_consistent_digest(a,is_oa=flag,oa_status=status))

    def test_work_type_conflict_preserved_raw(self):
        c, _ = self._pair()
        for label in ("dataset","article"):
            a = BiblioLab(fixture_transport=lambda _:fixture(OPENALEX,{**ALEX,"type":label})).lookup(OPENALEX,DOI)
            group = combine_same_doi(c,a)
            self.assertEqual(group.disagreement_fields,("work_type",))
            self.assertEqual(group.records[0].value.work_type,"journal-article")
            self.assertEqual(group.records[1].value.work_type,label)

    def test_forged_provider_specific_date_and_cost_status_shape(self):
        c,a=self._pair()
        for changes in ({"publication_date":"2025-13-01"},{"publication_date":"2024-01-01"},
                        {"publication_date":False},{"work_type":"<html>"}, {"titles":("same","same") }):
            with self.subTest(changes=changes), self.assertRaises(BiblioError):
                combine_same_doi(c,self._forge_consistent_digest(a,**changes))
        for change in ({"status_code":True},{"raw_bytes":False},{"raw_bytes":MAX_BYTES+1},
                       {"request_sha256":False},{"normalized_sha256":False},{"raw_sha256":1}):
            with self.subTest(change=change), self.assertRaises(BiblioError):
                combine_same_doi(c,replace(a,evidence=replace(a.evidence,**change)))


if __name__ == "__main__":
    unittest.main()
