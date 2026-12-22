"""Fixture-only regression suite for narrow IBGE/SIDRA adapters."""
import json
from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from general_executor import connectors_ibge44 as ibge
from general_executor import public_get44 as transport


CODE = 5107040
LOCAL_URL = ibge.LOCAL + str(CODE)
SIDRA_URL = ibge.SIDRA + str(CODE) + ibge.SIDRA_END

# Representative normalized fixture copied from official response field shape.
# A fresh fixture JSON serialization is NOT the raw provider response or its hash.
LOCAL = {"id": CODE, "nome": "Primavera do Leste",
         "microrregiao": {"mesorregiao": {"UF": {"id": 51, "sigla": "MT"}}},
         "regiao-imediata": {"regiao-intermediaria": {"UF": {"id": 51, "sigla": "MT"}}}}
SIDRA_ROW = {"NC": "6", "NN": "Município", "MC": "45", "MN": "Pessoas",
             "V": "85146", "D1C": str(CODE), "D1N": "Primavera do Leste (MT)",
             "D2C": "93", "D2N": "População residente", "D3C": "2022", "D3N": "2022"}


def fixture(url, obj):
    return ibge.RawResponse(url, 200, "application/json; charset=utf-8",
                            json.dumps(obj, ensure_ascii=False).encode("utf-8"))


class IbgeTests(unittest.TestCase):
    def test_default_disabled_and_invalid_switch(self):
        with patch.object(ibge, "_https_get") as net:
            with self.assertRaisesRegex(ibge.ConnectorError, "live_disabled"):
                ibge.IbgeLab().municipality(CODE)
            with self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(live=1)
            with self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(live=True, fixture_transport=net)
            net.assert_not_called()

    def test_municipality_uses_exact_endpoint_and_hashes(self):
        response = fixture(LOCAL_URL, LOCAL)
        seen = []
        def transport(url):
            seen.append(url)
            return response
        result = ibge.IbgeLab(fixture_transport=transport).municipality(CODE)
        self.assertEqual(seen, [LOCAL_URL])
        self.assertEqual(asdict(result.value), dict(code=CODE, name="Primavera do Leste", uf_code=51, uf="MT"))
        self.assertEqual(result.evidence.raw_sha256, sha256(response.body).hexdigest())
        self.assertEqual(result.evidence.normalized_sha256, ibge._digest(asdict(result.value)))
        self.assertEqual(result.evidence.transport, "fixture")
        self.assertEqual(result.evidence.cost_mode, "fixture_no_charge")
        self.assertTrue(result.evidence.captured_at_utc.endswith("+00:00"))

    def test_sidra_exact_aggregate_with_provenance(self):
        seen = []
        response = fixture(SIDRA_URL, [dict(ibge.SIDRA_HEADER), SIDRA_ROW])
        result = ibge.IbgeLab(fixture_transport=lambda url: seen.append(url) or response).population_2022(CODE)
        self.assertEqual(seen, [SIDRA_URL])
        self.assertEqual((result.value.count, result.value.year, result.value.unit,
                          result.value.source_table, result.value.source_variable),
                         (85146, 2022, "Pessoas", 4714, 93))
        self.assertEqual(result.value.status, "observed")
        self.assertEqual(result.value.label_status, "upstream_only")
        self.assertEqual(result.evidence.raw_sha256, sha256(response.body).hexdigest())
        self.assertEqual(result.evidence.source_url, SIDRA_URL)

    def test_invalid_municipality_rejected_before_transport(self):
        def no_call(_):
            self.fail("invalid identifier reached transport")
        client = ibge.IbgeLab(fixture_transport=no_call)
        for bad in (True, False, "5107040", 5107040.0, -1, 999999, 10000000, 9900000,
                    "5107040?x=1", "5107040/../../"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ibge.ConnectorError, "invalid_municipality"):
                client.municipality(bad)
            with self.subTest(bad=bad), self.assertRaises(ibge.ConnectorError):
                client.population_2022(bad)

    def test_endpoint_allowlist(self):
        for url in (
            LOCAL_URL + "?x=1", LOCAL_URL + "/v/93/p/2022", SIDRA_URL.removesuffix(ibge.SIDRA_END),
            SIDRA_URL.replace("/t/4714", "/t/4715"), SIDRA_URL.replace("/v/93", "/v/94"),
            SIDRA_URL.replace("/2022", "/2023"), SIDRA_URL.replace("https", "http"),
            SIDRA_URL.replace("apisidra.ibge.gov.br", "apisidra.ibge.gov.br.evil.test"),
            SIDRA_URL.replace("apisidra.ibge.gov.br", "evil@apisidra.ibge.gov.br"),
            SIDRA_URL.replace("apisidra.ibge.gov.br", "apisidra.ibge.gov.br:443"),
            "https://127.0.0.1", "file:///etc/hosts", LOCAL_URL + "#fragment",
        ):
            with self.subTest(url=url), self.assertRaises(ibge.ConnectorError):
                ibge._allowed(url)
        ibge._allowed(LOCAL_URL)
        ibge._allowed(SIDRA_URL)

    def test_no_redirect_and_http_error_no_retry(self):
        no_redirect = ibge._NoRedirect()
        self.assertIsNone(no_redirect.redirect_request(None, None, 301, None, {}, "https://evil.test"))
        for status in (301, 401, 404, 429, 500):
            with self.subTest(status=status), patch.object(transport, "build_opener") as factory:
                opener = factory.return_value
                opener.open.side_effect = HTTPError(LOCAL_URL, status, "raw sensitive body", None, None)
                with self.assertRaisesRegex(ibge.ConnectorError, "http_error_" + str(status)):
                    ibge._https_get(LOCAL_URL)
                opener.open.assert_called_once()
                args, kwargs = opener.open.call_args
                self.assertEqual(args[0].get_method(), "GET")
                self.assertEqual(args[0].full_url, LOCAL_URL)
                self.assertEqual(kwargs["timeout"], ibge.TIMEOUT_SECONDS)
                self.assertFalse(args[0].has_header("Authorization"))

    def test_live_transport_timeout_sanitized(self):
        with patch.object(transport, "build_opener") as factory:
            factory.return_value.open.side_effect = URLError("sensitive raw error")
            with self.assertRaisesRegex(ibge.ConnectorError, "^transport_failed$"):
                ibge._https_get(LOCAL_URL)
            factory.return_value.open.assert_called_once()

    def test_http_transport_bounded_response_and_length(self):
        class FakeResponse(BytesIO):
            def __init__(self, body, headers):
                super().__init__(body)
                self.headers, self.status = headers, 200
            def geturl(self):
                return LOCAL_URL
        cases = (
            (b"a" * (ibge.MAX_BYTES + 1), {}, "response_size_limit"),
            (b"x", {"Content-Length": str(ibge.MAX_BYTES + 1)}, "response_size_limit"),
            (b"x", {"Content-Length": "2"}, "response_truncated"),
            (b"x", {"Content-Length": "invalid"}, "response_size_limit"),
            (b"x", {"Content-Encoding": "gzip"}, "unsupported_encoding"),
        )
        for body, headers, error in cases:
            with self.subTest(error=error), patch.object(transport, "build_opener") as factory:
                opener = factory.return_value
                opener.open.return_value = FakeResponse(body, headers)
                with self.assertRaisesRegex(ibge.ConnectorError, error):
                    ibge._https_get(LOCAL_URL)
                opener.open.assert_called_once()
        with patch.object(transport, "build_opener") as factory:
            opener = factory.return_value
            opener.open.return_value = FakeResponse(b"{}", {"Content-Type": "application/json", "Content-Length": "2"})
            self.assertEqual(ibge._https_get(LOCAL_URL).body, b"{}")

    def test_http_transport_elapsed_time_guard(self):
        class FakeResponse(BytesIO):
            headers, status = {}, 200
            def geturl(self):
                return LOCAL_URL
        with patch.object(transport, "build_opener") as factory, patch.object(transport, "monotonic", side_effect=[0, 16]):
            factory.return_value.open.return_value = FakeResponse(b"{}")
            with self.assertRaisesRegex(ibge.ConnectorError, "response_deadline"):
                ibge._https_get(LOCAL_URL)

    def test_transport_receipt_invalid(self):
        response = fixture(LOCAL_URL, LOCAL)
        cases = (
            replace(response, url=SIDRA_URL),
            replace(response, status=True),
            replace(response, status=302),
            replace(response, status=429),
            replace(response, content_type="text/html"),
            replace(response, encoding="gzip"),
            replace(response, body=b""),
            replace(response, body=b"0" * (ibge.MAX_BYTES + 1)),
            replace(response, body=b"not json"),
            replace(response, body=b'{"id":1,"id":2}'),
            replace(response, body=b'{"id":NaN}'),
            replace(response, body=b"\xff"),
        )
        for bad in cases:
            with self.subTest(status=bad.status, size=len(bad.body)), self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(fixture_transport=lambda _: bad).municipality(CODE)

    def test_municipality_mismatch_or_uf_missing(self):
        cases = (
            {**LOCAL, "id": CODE + 1},
            {**LOCAL, "id": str(CODE)},
            {**LOCAL, "nome": "\ninvalid"},
            {**LOCAL, "microrregiao": {"mesorregiao": {"UF": {"id": 52, "sigla": "GO"}}}},
            {"id": CODE, "nome": "Primavera do Leste"},
            {**LOCAL, "regiao-imediata": {"regiao-intermediaria": {"UF": {"id": 51, "sigla": "GO"}}}},
        )
        for obj in cases:
            with self.subTest(obj=obj), self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(fixture_transport=lambda url: fixture(url, obj)).municipality(CODE)
        recent = {**LOCAL, "microrregiao": None}
        self.assertEqual(ibge.IbgeLab(fixture_transport=lambda url: fixture(url, recent)).municipality(CODE).value.uf, "MT")

    def test_sidra_dimensions_mismatch_not_silently_normalized(self):
        for key, value in (("NC", "2"), ("MC", "46"), ("MN", "Percentual"), ("D1C", "5103403"),
                           ("D2C", "94"), ("D3C", "2023"), ("D3N", "2023"),
                           ("D2N", "Outra variável"), ("D1N", "Primavera do Leste (GO)")):
            row = {**SIDRA_ROW, key: value}
            with self.subTest(key=key), self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(fixture_transport=lambda url: fixture(url, [ibge.SIDRA_HEADER, row])).population_2022(CODE)

    def test_sidra_header_and_cardinality(self):
        for rows in ([], [ibge.SIDRA_HEADER], [ibge.SIDRA_HEADER, SIDRA_ROW, SIDRA_ROW],
                     [{**ibge.SIDRA_HEADER, "V": "unexpected"}, SIDRA_ROW],
                     [ibge.SIDRA_HEADER, {**SIDRA_ROW, "D4C": "1"}]):
            with self.subTest(rows=rows), self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(fixture_transport=lambda url: fixture(url, rows)).population_2022(CODE)

    def test_sidra_special_symbols_and_zero_semantics(self):
        meanings = (
            ("-", 0, "zero_exact"),
            ("0", 0, "zero_calculated_or_rounded"),
            ("-0", 0, "zero_rounded_negative"),
            ("..", None, "not_applicable"),
            ("...", None, "unavailable"),
            ("X", None, "suppressed"),
            ("x", None, "suppressed"),
        )
        for symbol, count, status in meanings:
            row = {**SIDRA_ROW, "V": symbol}
            with self.subTest(symbol=symbol):
                result = ibge.IbgeLab(fixture_transport=lambda url: fixture(url, [ibge.SIDRA_HEADER, row])).population_2022(CODE)
                self.assertEqual((result.value.count, result.value.status, result.value.source_symbol),
                                 (count, status, symbol))

    def test_invalid_value_does_not_become_zero(self):
        for bad in ("85.146", "85146.0", "-1", "NaN", "1e5", "", "9999999999999", True, None, 85146, "？"):
            row = {**SIDRA_ROW, "V": bad}
            with self.subTest(bad=bad), self.assertRaises(ibge.ConnectorError):
                ibge.IbgeLab(fixture_transport=lambda url: fixture(url, [ibge.SIDRA_HEADER, row])).population_2022(CODE)

    def test_population_limit_from_national_census(self):
        for bad in ("203080757", "999999999999"):
            row = {**SIDRA_ROW, "V": bad}
            with self.subTest(bad=bad), self.assertRaisesRegex(ibge.ConnectorError, "population_exceeds_national_2022_limit"):
                ibge.IbgeLab(fixture_transport=lambda url: fixture(url, [ibge.SIDRA_HEADER, row])).population_2022(CODE)

    def test_optional_localidades_label_match_is_explicit(self):
        calls = []
        def transport(url):
            calls.append(url)
            return fixture(url, LOCAL if url == LOCAL_URL else [ibge.SIDRA_HEADER, SIDRA_ROW])
        client = ibge.IbgeLab(fixture_transport=transport)
        geography = client.municipality(CODE)
        value = client.population_2022(CODE, expected=geography.value)
        self.assertEqual(calls, [LOCAL_URL, SIDRA_URL])
        self.assertEqual(value.value.label_status, "matched_supplied_reference")
        one = client.population_2022(CODE)
        self.assertNotEqual(one.evidence.request_sha256, value.evidence.request_sha256)
        self.assertNotEqual(one.evidence.normalized_sha256, value.evidence.normalized_sha256)
        with self.assertRaisesRegex(ibge.ConnectorError, "sidra_municipality_label_mismatch"):
            client.population_2022(CODE, expected=replace(geography.value, name="Outra cidade"))
        count = len(calls)
        with self.assertRaisesRegex(ibge.ConnectorError, "invalid_expected_municipality"):
            client.population_2022(CODE, expected=replace(geography.value, code=CODE+1))
        self.assertEqual(len(calls), count)

    def test_idempotency_digest_not_a_transport_dedup_claim(self):
        sent = []
        client = ibge.IbgeLab(fixture_transport=lambda url: sent.append(url) or fixture(url, LOCAL))
        one, two = client.municipality(CODE), client.municipality(CODE)
        self.assertEqual(one.evidence.request_sha256, two.evidence.request_sha256)
        self.assertEqual(one.evidence.normalized_sha256, two.evidence.normalized_sha256)
        self.assertEqual(sent, [LOCAL_URL, LOCAL_URL])  # external journal must own deduplication
