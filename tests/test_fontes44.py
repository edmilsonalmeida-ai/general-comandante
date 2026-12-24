"""Testes sem consultas externas ou serviços permanentes."""

import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from general_executor.fontes44 import (
    ambiente,
    base,
    bibliometria,
    ciencia,
    educacao,
    juridico,
    territorio,
)
from general_executor.fontes44.lote import canon, sha
from general_executor.fontes44.servidor import GROUPS, TOOLS, checkpoint

ROOT = Path(__file__).resolve().parents[1]
CODE = "5107040"


class Contract(unittest.TestCase):
    def test_capabilities(self):
        self.assertEqual((len(GROUPS), len(TOOLS)), (7, 16))
        self.assertEqual(
            {k for k in TOOLS if k.startswith("deepseek")},
            {"deepseek_conferir", "deepseek_preparar"},
        )
        self.assertNotIn("dispatch", TOOLS)

    def test_recorded_digests(self):
        obj = json.loads(
            (ROOT / "docs/missoes/RECIBOS-FONTES44.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(obj["consultas"]), 14)
        for name, item in obj["consultas"].items():
            receipt = item["recibo"]
            self.assertIn(name, TOOLS)
            self.assertEqual(name, receipt["operacao"])
            self.assertEqual(receipt["entrada_sha256"], sha(item["argumentos"]))
            self.assertEqual(receipt.pop("recibo_sha256"), sha(receipt))
            self.assertEqual(receipt["status"], "OK")
            self.assertIn(receipt["fontes"][-1]["http"], [200, 206])

    def test_bad_host(self):
        for url in (
            "http://www.gov.br/a",
            "https://www.gov.br.example/a",
            "https://www.gov.br@invalid.test/test",
        ):
            with self.assertRaises(base.Failure):
                base.get(url)
        self.assertIsNone(base._NoRedirect().redirect_request())

    @patch.object(base, "_fetch")
    def test_invalid_inputs(self, fetch):
        for fn, args in [
            (territorio.municipio, ("../abc",)),
            (territorio.censo, (CODE, "19")),
            (bibliometria.openalex, ("x@y.test",)),
            (ciencia.teses, ("12345678",)),
            (ciencia.documento, ("bad",)),
            (ambiente.cenas, (-60, -10, -50, -9, 2020)),
            (educacao.escolas, ("0000000",)),
            (ambiente.ponto, (float("nan"), -54)),
            (juridico.datajud, (True, 2026, 1)),
        ]:
            with self.subTest(name=fn.__name__):
                self.assertEqual(fn(*args)["status"], "INCONCLUSIVO")
        fetch.assert_not_called()

    @patch.object(base, "_fetch", side_effect=TimeoutError("texto confidencial"))
    def test_network_error(self, fetch):
        result = territorio.municipio(CODE)
        self.assertEqual(result["motivo"], "rede_ou_timeout")
        self.assertNotIn("confidencial", str(result))
        self.assertEqual(fetch.call_count, 1)

    @patch.object(base, "_fetch", return_value=(200, b'{"id":1,"id":2}', {}))
    def test_duplicate_json(self, fetch):
        self.assertEqual(territorio.municipio(CODE)["motivo"], "json_duplicado")

    @patch.object(base, "_fetch", return_value=(200, b"PK", {}))
    def test_range_ignored(self, fetch):
        self.assertEqual(educacao.escolas(CODE)["motivo"], "intervalo_invalido")
        fetch.assert_called_once()

    @patch.object(territorio, "api")
    def test_sidra_recorte(self, api):
        row = {
            "localidade": {"id": CODE, "nivel": {"id": "N6"}, "nome": "Teste"},
            "serie": {"2022": "123"},
        }
        api.return_value = [
            {
                "id": "93",
                "variavel": "População residente",
                "unidade": "Pessoas",
                "resultados": [{"classificacoes": [], "series": [row]}],
            }
        ]
        self.assertEqual(territorio.censo(CODE)["dados"]["valor"], "123")
        row["localidade"]["id"] = "5107065"
        self.assertEqual(territorio.censo(CODE)["motivo"], "municipio_divergente")
        row["localidade"]["id"] = CODE
        row["serie"]["2022"] = "..."
        self.assertEqual(territorio.censo(CODE)["motivo"], "dado_ausente_ou_suprimido")

    def test_inep_count(self):
        header = (
            "NU_ANO_CENSO;CO_MUNICIPIO;CO_ENTIDADE;TP_DEPENDENCIA;TP_SITUACAO_FUNCIONAMENTO;"
            + ";".join(educacao.INDICATORS)
        )
        line = "2025;5107040;123;3;1;1;0;;1;0;1;1"
        inactive = line.replace(";123;3;1;", ";124;3;2;")
        rows = io.StringIO(
            "\n".join([header, inactive, line, line.replace(CODE, "5107065")])
        )
        networks = educacao._count(rows, CODE)["redes"]
        self.assertEqual(networks["municipal"]["escolas"], 1)
        self.assertEqual(
            networks["municipal"]["IN_SALA_LEITURA"], {"sim": 0, "nao": 0, "ausente": 1}
        )
        with self.assertRaisesRegex(base.Failure, "duplicada"):
            educacao._count(io.StringIO(f"{header}\n{line}\n{line}"), CODE)

    def test_money(self):
        self.assertIsNone(educacao._brl(" - "))
        self.assertEqual(educacao._brl(" 15.000,12 "), "15000.12")
        with self.assertRaises(base.Failure):
            educacao._brl("55.4")

    @patch.object(educacao, "get", return_value=b"<html>Manutencao</html>")
    def test_fnde_html(self, _):
        self.assertEqual(educacao.fundeb(CODE)["motivo"], "edicao_fnde_divergente")

    @patch.object(ciencia, "api", return_value={"success": False})
    def test_capes_errors(self, _):
        self.assertEqual(ciencia.teses("educação")["status"], "INCONCLUSIVO")

    @patch.object(ciencia, "api", return_value={"code": "outro", "collection": "scl"})
    def test_scielo_wrong_pid(self, _):
        self.assertEqual(
            ciencia.documento("S1982-45132008000100002")["motivo"], "pid_divergente"
        )

    def test_doi(self):
        d = bibliometria.doi
        rows = [
            {"fonte": src, "doi": d(key), "id": str(i), "citacoes": i}
            for i, (src, key) in enumerate(
                [
                    ("A", "https://doi.org/10.1590/ABC"),
                    ("B", "doi:10.1590/abc"),
                    ("A", None),
                    ("B", None),
                ]
            )
        ]
        works = bibliometria._merge(rows)
        self.assertEqual(len(works), 3)
        self.assertEqual([i["citacoes"] for i in works[0]["registros"]], [0, 1])

    @patch.object(ambiente, "api", return_value={"collections": ["mapbiomas-v10"]})
    def test_old_collection(self, api):
        self.assertEqual(
            ambiente.ponto(-15.56, -54.3)["motivo"], "colecao_nao_disponivel"
        )
        api.assert_called_once()

    @patch.object(ambiente, "api")
    def test_point(self, api):
        col = ambiente.COLLECTION
        q = {
            "latitude": -15.56,
            "longitude": -54.3,
            "collections": [col],
            "start_date": "2020",
        }
        row = {"collection": col, "class": "A", "date": "2020"}
        api.side_effect = [
            {"collections": [col]},
            {"query": q, "result": {"trajectory": [row]}},
        ]
        answer = ambiente.ponto(-15.56, -54.3)["dados"]
        self.assertEqual(answer["classes"], {"2020": "A"})
        self.assertNotIn("hectares", answer)
        self.assertIn(2021, answer["anos_sem_registro"])

    @patch.object(juridico, "get", return_value=b"<!doctype html>")
    @patch.object(juridico.shutil, "which", return_value="pdftotext")
    def test_diary_wrong_content(self, *_):
        self.assertEqual(juridico.diario(1, "geografia")["motivo"], "pdf_invalido")

    @patch.dict(os.environ, {"DATAJUD_API_KEY": "fixture-123456789"})
    @patch.object(base, "_fetch")
    def test_cnj_range_partial_and_privacy(self, fetch):
        doc = {
            "timed_out": False,
            "_shards": {"total": 2, "failed": 0, "successful": 2},
            "hits": {"total": {"value": 7, "relation": "eq"}, "hits": []},
        }
        fetch.return_value = (200, canon(doc), {})
        ans = juridico.datajud(7, 2025, 12)
        self.assertNotIn("fixture", str(ans))
        self.assertEqual(ans["dados"]["registros_indexados"], 7)
        body = json.loads(fetch.call_args.args[0].data)
        self.assertEqual(body["size"], 0)
        limits = body["query"]["bool"]["filter"][1]["range"]["dataAjuizamento"]
        self.assertEqual(limits, {"gte": "20251201000000", "lt": "20260101000000"})
        doc["_shards"]["failed"] = 1
        fetch.return_value = (200, canon(doc), {})
        self.assertEqual(juridico.datajud(7, 2025, 12)["motivo"], "busca_parcial")

    def test_task_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "ledger.sqlite")
            cmd = [
                sys.executable,
                "-m",
                "general_executor.fontes44",
                "consultar",
                "deepseek_preparar",
                "{}",
                "--tarefa",
                "trial",
                "--registro",
                path,
            ]
            one, two = [
                json.loads(subprocess.check_output(cmd, cwd=ROOT)) for _ in range(2)
            ]
            self.assertFalse(one["recuperado"])
            self.assertTrue(two["recuperado"])
            self.assertEqual(one["recibo"], two["recibo"])
            with self.assertRaisesRegex(base.Failure, "reutilizado"):
                checkpoint(path, "trial", "deepseek_preparar", {"desafio": "doi"})
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE fontes44 SET content='{}'")
            with self.assertRaisesRegex(base.Failure, "alterado"):
                checkpoint(path, "trial", "deepseek_preparar", {})


class Review(unittest.TestCase):
    @patch.object(base, "_fetch")
    def test_formatted_identifiers(self, fetch):
        for q in (
            "000.000.000-00",
            "(00) 00000-0000",
            "１２３４５６７",
            "ghp_qualquer",
        ):
            self.assertEqual(ciencia.teses(q)["status"], "INCONCLUSIVO")
        fetch.assert_not_called()

    @patch.object(territorio, "api")
    def test_units(self, api):
        for var in ("614", "6318"):
            api.return_value = [
                {
                    "id": var,
                    "unidade": "Pessoas",
                    "resultados": [
                        {
                            "classificacoes": [],
                            "series": [
                                {
                                    "serie": {"2022": "5.9"},
                                    "localidade": {"nivel": {"id": "N6"}, "id": CODE},
                                }
                            ],
                        }
                    ],
                }
            ]
            self.assertEqual(territorio.censo(CODE, var)["motivo"], "unidade_invalida")

    @patch.object(ambiente, "api")
    def test_invalid_scene(self, api):
        for bbox, date, cloud in [
            ([-55, -16, -54, -15], "2020-bad", 20),
            ([-55, -16, -54, -15], "2020-02-02T12:00:00Z", 210),
            ([-54, -16, -55, -15], "2020-02-02T12:00:00Z", 40),
        ]:
            api.return_value = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "id": "a",
                        "collection": ambiente.CUBE,
                        "bbox": bbox,
                        "properties": {"datetime": date, "eo:cloud_cover": cloud},
                    }
                ],
                "links": [],
            }
            self.assertEqual(
                ambiente.cenas(-55, -16, -54, -15, 2020)["status"], "INCONCLUSIVO"
            )

    @patch.object(juridico, "get", return_value=b"%PDF-1.4%%EOF")
    @patch.object(juridico.shutil, "which", return_value="pdftotext")
    @patch.object(
        juridico.subprocess,
        "run",
        return_value=subprocess.CompletedProcess([], 0, b"geografia\f\f"),
    )
    def test_empty_last_page(self, *_):
        data = juridico.diario(1, "Geografia")["dados"]
        self.assertEqual(data["paginas_sem_texto"], [2])
        self.assertEqual(data["paginas_com_termo"], [1])

    @patch.object(bibliometria, "api")
    def test_malformed_work(self, api):
        for title, count in [("Título", 5), (["Título"], -1)]:
            api.return_value = {
                "status": "ok",
                "message-type": "work-list",
                "message": {
                    "items": [
                        {
                            "DOI": "10.1234/example",
                            "title": title,
                            "is-referenced-by-count": count,
                        }
                    ]
                },
            }
            self.assertEqual(bibliometria.crossref("clima")["status"], "INCONCLUSIVO")
        api.return_value = {
            "results": [
                {
                    "id": "https://openalex.org/W1",
                    "doi": None,
                    "title": "a",
                    "publication_year": 2001,
                    "cited_by_count": -2,
                    "is_retracted": False,
                }
            ],
            "meta": {"page": 1},
        }
        self.assertEqual(bibliometria.openalex("clima")["motivo"], "citacoes_invalidas")
