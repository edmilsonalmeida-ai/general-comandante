"""Compare the adapter with main #54, never reaching an upstream provider."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_br_science_catalog44 as science
import test_connectors_ambiental44 as env
import test_connectors_biblio44 as biblio
import test_connectors_educacao44 as edu
import test_connectors_ibge44 as ibge
import test_connectors_legal44 as legal

from general_executor.fontes44 import deepseek
from general_executor.fontes44 import servidor as srv
from general_executor.public_get44 import Capability, PublicGet
from general_executor.tools_registry44 import manifest

ROOT = Path(__file__).resolve().parents[1]


class Plugins(unittest.TestCase):
    def test_package(self):
        items = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())[
            "plugins"
        ]
        self.assertEqual(
            {v["name"] for v in items}, {"general-" + g for g in srv.GROUPS}
        )
        self.assertEqual(len(srv.catalog()), 16)
        self.assertEqual(srv.catalog("territorio"), manifest()["tools"])
        for entry in items:
            name = entry["name"]
            settings = json.loads((ROOT / "plugins" / name / "mcp.json").read_text())
            self.assertEqual(
                settings["mcpServers"][name],
                {
                    "type": "stdio",
                    "command": "general-fontes44",
                    "args": ["mcp", "--grupo", name[8:]],
                },
            )
        self.assertFalse(hasattr(deepseek, "dispatch"))

    def test_default_deny(self):
        with patch.object(PublicGet, "fetch") as fetch:
            for name in srv.GROUPS["territorio"]:
                self.assertEqual(
                    srv.safe_call(name, {"municipality": ibge.CODE}),
                    {"ok": False, "error": "live_disabled"},
                )
            for name in (
                "datajud_tjmt",
                "deepseek_dispatch",
                "inep_escolas",
                "unknown",
                "openalex_obras",
            ):
                self.assertFalse(srv.safe_call(name, {})["ok"])
            self.assertFalse(
                srv.safe_call("deepseek_preparar", {}, group="juridico")["ok"]
            )
            fetch.assert_not_called()

    def test_invalid_args_no_escalation(self):
        with patch.object(PublicGet, "fetch") as fetch:
            for arg in (True, 5107040.0, "5107040", 9000000, None, []):
                self.assertFalse(
                    srv.safe_call(
                        "ibge_municipality_get",
                        {"municipality": arg},
                        approved=frozenset(Capability),
                    )["ok"]
                )
            for additional in (
                "enable",
                "url",
                "headers",
                "approved",
                "agent_id",
                "token",
            ):
                self.assertFalse(
                    srv.safe_call(
                        "ibge_municipality_get",
                        {"municipality": ibge.CODE, additional: True},
                    )["ok"]
                )
            self.assertFalse(
                srv.safe_call(
                    "ibge_municipality_get",
                    {"municipality": ibge.CODE},
                    approved=frozenset([Capability.POPULATION]),
                )["ok"]
            )
            fetch.assert_not_called()

    def test_main_ibge_fixture(self):
        for name, cap, url, obj, expected in (
            (
                "ibge_municipality_get",
                Capability.MUNICIPALITY,
                ibge.LOCAL_URL,
                ibge.LOCAL,
                "MT",
            ),
            (
                "sidra_population_2022_get",
                Capability.POPULATION,
                ibge.SIDRA_URL,
                [dict(ibge.ibge.SIDRA_HEADER), ibge.SIDRA_ROW],
                85146,
            ),
        ):
            with patch.object(
                PublicGet, "fetch", return_value=ibge.fixture(url, obj)
            ) as fetch:
                r = srv.call(
                    name, {"municipality": ibge.CODE}, approved=frozenset([cap])
                )
                self.assertEqual(
                    r["value"].get("count", r["value"].get("uf")), expected
                )
                self.assertEqual(fetch.call_args.args[0].url, url)

    def test_12_local_operations(self):
        def js(x):
            return {"json": json.dumps(x)}

        samples = {
            "inep_tdi_2025": {"html": edu.INEP},
            "fnde_catalogo": {"html": edu.FNDE},
            "mapbiomas_catalogo": {"html": env.MAP},
            "inpe_prodes": {"html": env.PRODES},
            "inpe_deter": {"html": env.DETER},
            "capes_catalogo": js(science.PACKAGE),
            "scielo_identificadores": js(science.SCIELO),
            "iomat_diarios": js(legal.DIARIES),
            "iomat_edicoes": {
                "diario": 1,
                "dia": legal.DAY.isoformat(),
                **js(legal.EDITIONS),
            },
            "crossref_doi": {"doi": biblio.DOI, **js(biblio.CROSS)},
            "openalex_doi": {"doi": biblio.DOI, **js(biblio.ALEX)},
            "comparar_doi": {
                "doi": biblio.DOI,
                "crossref": json.dumps(biblio.CROSS),
                "openalex": json.dumps(biblio.ALEX),
            },
        }
        self.assertEqual(len(samples), 12)
        with patch.object(PublicGet, "fetch") as fetch:
            for name, args in samples.items():
                with self.subTest(name=name):
                    local = srv.call(name, args)
                    self.assertEqual(local["modo"], "copia_local_sem_origem_verificada")
                    self.assertFalse(local["rede"])
                    plan = srv.call(
                        name,
                        {
                            k: v
                            for k, v in args.items()
                            if k in ("dia", "diario", "doi")
                        },
                    )
                    self.assertEqual(plan["modo"], "plano")
                    self.assertTrue(
                        all(
                            url.startswith("https://")
                            for url in plan["dados"]["enderecos"]
                        )
                    )
            fetch.assert_not_called()

    def test_bad_input(self):
        for item in ('{"a":0,"a":0}', "NaN", "1e1000", "["):
            with self.assertRaises(ValueError):
                srv.load_json(item)
        for name, args in [
            ("iomat_edicoes", {"dia": "2026-02-30", "diario": 1}),
            ("iomat_edicoes", {"dia": "2026-02-01", "diario": True}),
            ("iomat_edicoes", {"dia": "2026-02-01", "diario": 2}),
            ("comparar_doi", {"doi": biblio.DOI, "crossref": "{}"}),
            ("openalex_doi", {"doi": "10.1000/../bad"}),
            ("capes_catalogo", {"json": '{"k":1,"k":1}'}),
            ("inep_tdi_2025", {"html": "z" * 524289}),
            ("deepseek_preparar", {"prompt": "do not echo"}),
            ("deepseek_conferir", {"resposta": '{"itens":{}}'}),
        ]:
            self.assertEqual(
                srv.safe_call(name, args),
                {"ok": False, "error": "invalid_input_or_snapshot"},
            )

    def test_text_regression_only(self):
        self.assertFalse(srv.call("deepseek_preparar", {})["dados"]["enviado"])
        doc = {
            "itens": {
                k: [v, "Justificativa sintética."] for k, v in deepseek.EXPECTED.items()
            }
        }
        score = srv.call("deepseek_conferir", {"resposta": json.dumps(doc)})["dados"]
        self.assertEqual(score["acertos"], 14)
        self.assertFalse(score["homologado"])
        doc["itens"]["K2"][0] = "NAO"
        self.assertEqual(
            srv.call("deepseek_conferir", {"resposta": json.dumps(doc)})["dados"][
                "divergencias"
            ],
            ["K2"],
        )
        self.assertFalse(
            srv.safe_call(
                "deepseek_conferir", {"resposta": json.dumps(doc), "desafio": "ciencia"}
            )["ok"]
        )
