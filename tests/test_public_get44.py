"""No external traffic: transport edge mocks and registry fixture tests."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO, BytesIO
import json
import socket
import ssl
import unittest
from unittest.mock import patch
from urllib.error import URLError, HTTPError
from hashlib import sha256

from general_executor import public_get44 as net
from general_executor import tools_registry44 as tools
from general_executor import connectors_ibge44 as ibge

C = 5107040
CAP = net.Capability.MUNICIPALITY
SIDRA = net.Capability.POPULATION
SPEC = net.GetSpec(CAP, C)
OBJ = {"id": C, "nome": "Primavera do Leste",
       "microrregiao": {"mesorregiao": {"UF": {"id": 51, "sigla": "MT"}}}}
RAW = json.dumps(OBJ).encode()

class Reply(BytesIO):
    def __init__(self, body=RAW, url=SPEC.url, status=200, headers=None):
        super().__init__(body)
        self._url = url
        self.status = status
        self.headers = headers if headers is not None else {"Content-Type": "application/json"}
    def geturl(self):
        return self._url

class SharedTransportTests(unittest.TestCase):
    def test_default_deny_and_exact_capability(self):
        with patch.object(net, "build_opener") as opener:
            for client, spec in [
                (net.PublicGet(), SPEC),
                (net.PublicGet(allowed=frozenset({CAP})), net.GetSpec(SIDRA,C)),
                (net.PublicGet(allowed=frozenset({CAP})), net.GetSpec("other",C)),
                (net.PublicGet(allowed=frozenset({CAP})), net.GetSpec(CAP,True)),
                (net.PublicGet(allowed=frozenset({CAP})), {"url": SPEC.url}),
            ]:
                with self.assertRaises(net.ConnectorError):
                    client.fetch(spec)
            opener.assert_not_called()

    def test_allowlist_attack_matrix(self):
        for url in (SPEC.url + "?x=1", SPEC.url + "#x", SPEC.url + "/", SPEC.url + "%0a",
                    SPEC.url.replace("https:", "http:"), SPEC.url.replace("ibge.gov.br","ibge.gov.br.evil.org"),
                    SPEC.url.replace("://", "://evil.test@"), "https://127.0.0.1/", "file:///private",
                    net.SIDRA + str(C) + "/v/93/p/2023", net.SIDRA + str(C)):
            with self.subTest(url=url), self.assertRaises(net.ConnectorError):
                net.spec_for_url(url)

    def test_sanitized_transport_error_classification_once(self):
        cases = [(URLError(socket.gaierror(-2,"PRIVATE_DNS")), "transport_dns"),
                 (URLError(ssl.SSLError("PRIVATE_TLS")), "transport_tls"),
                 (TimeoutError("PRIVATE_TIME"), "transport_timeout"),
                 (URLError(ConnectionResetError("PRIVATE_TCP")), "transport_connection"),
                 (URLError("PRIVATE_UNKNOWN"), "transport_failed"),
                 (HTTPError(SPEC.url,403,"PRIVATE_HTTP",None,None),"http_error_403")]
        with patch.object(net, "build_opener") as factory:
            for error, label in cases:
                factory.reset_mock()
                factory.return_value.open.side_effect = error
                with self.assertRaisesRegex(net.ConnectorError, "^"+label+"$"):
                    net.PublicGet(allowed=frozenset({CAP})).fetch(SPEC)
                factory.return_value.open.assert_called_once()

    def test_request_proxy_redirect_headers_and_final_url(self):
        with patch.object(net, "build_opener") as factory:
            factory.return_value.open.return_value = Reply()
            raw = net.PublicGet(allowed=frozenset({CAP})).fetch(SPEC)
            proxy, redirect = factory.call_args.args
            self.assertEqual(proxy.proxies, {})
            self.assertIsNone(redirect.redirect_request(None,None,302,None,{},"https://example.org"))
            req = factory.return_value.open.call_args.args[0]
            self.assertEqual(req.get_method(), "GET")
            self.assertEqual(req.full_url, SPEC.url)
            self.assertFalse(req.has_header("Authorization"))
            self.assertFalse(req.has_header("Cookie"))
            self.assertEqual(raw.body, RAW)
            factory.return_value.open.return_value = Reply(url="https://example.org")
            with self.assertRaisesRegex(net.ConnectorError,"endpoint_mismatch"):
                net.PublicGet(allowed=frozenset({CAP})).fetch(SPEC)

    def test_cli_registry_fixture_receipt_and_deny(self):
        with patch.object(net, "build_opener") as factory:
            registry = tools.ToolRegistry(fixture_transport=lambda url: net.RawResponse(
                url, 200, "application/json; charset=utf-8", RAW))
            result = registry.call("ibge_municipality_get", {"municipality":C})
            self.assertEqual(result["value"]["code"], C)
            self.assertEqual(result["evidence"]["transport"], "fixture")
            self.assertEqual(result["evidence"]["raw_sha256"], sha256(RAW).hexdigest())
            for name, args in [("unknown", {"municipality":C}),
                               ("ibge_municipality_get", {"municipality":C,"url":"https://evil.test"}),
                               ("ibge_municipality_get", {"municipality":True}),
                               ("ibge_municipality_get", {"municipality":C, "live":True})]:
                with self.assertRaises(net.ConnectorError):
                    registry.call(name,args)
            with self.assertRaisesRegex(net.ConnectorError,"live_disabled"):
                tools.ToolRegistry().call("ibge_municipality_get", {"municipality":C})
            with self.assertRaises(net.ConnectorError):
                tools.ToolRegistry(approved=frozenset({CAP}), fixture_transport=lambda _: None)
            factory.assert_not_called()

    def test_manifest_and_cli_exact_host_opt_in(self):
        with patch.object(net, "build_opener") as factory:
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(tools.main(["manifest"]),0)
            manifest = json.loads(out.getvalue())["result"]
            self.assertEqual(len(manifest["tools"]), 2)
            self.assertEqual(manifest["state"], "LAB_DISABLED_DEFAULT")
            self.assertTrue(all(x["inputSchema"]["additionalProperties"] is False for x in manifest["tools"]))
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(tools.main(["call","ibge_municipality_get",json.dumps({"municipality":C})]),2)
            self.assertEqual(json.loads(out.getvalue())["error"],"live_disabled")
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(tools.main(["--enable-public-get", CAP.value, "call",
                                            "sidra_population_2022_get",json.dumps({"municipality":C})]),2)
            self.assertEqual(json.loads(out.getvalue())["error"],"live_disabled")
            factory.assert_not_called()
            factory.return_value.open.return_value = Reply()
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(tools.main(["--enable-public-get", CAP.value, "call",
                                            "ibge_municipality_get",json.dumps({"municipality":C})]),0)
            self.assertEqual(json.loads(out.getvalue())["result"]["evidence"]["transport"],"live_http")
            factory.return_value.open.assert_called_once()
            # mocked HTTP, not real provider evidence

    def test_cli_rejects_duplicate_oversize_and_unknown_without_echo(self):
        for raw in ('{"municipality":5107040,"municipality":5100000}', " " * 1025, "{"):
            with self.assertRaises(net.ConnectorError):
                tools.parse_args_json(raw)
        out = StringIO()
        with redirect_stderr(out), self.assertRaises(SystemExit):
            tools.main(["--enable-public-get","SECRET_INPUT","manifest"])
        self.assertNotIn("SECRET_INPUT",out.getvalue())
