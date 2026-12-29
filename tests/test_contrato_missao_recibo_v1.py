"""Testes offline do Contrato Único de Missão e Recibo v1 (GEN-26)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_DIR = ROOT / "contracts" / "missao-recibo-v1"
SPEC = importlib.util.spec_from_file_location("validar_missao_recibo_v1", CONTRACT_DIR / "validar.py")
assert SPEC is not None and SPEC.loader is not None
v = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(v)

HEX_A = "a" * 64
HEX_B = "b" * 64


def _valid_missao() -> dict:
    return {
        "schema_version": "general.missao.v1",
        "mission_id": "GENERAL-G4-FORRAGEIRAS-20261229",
        "correlation_id": "GEN-26",
        "member": "forrageiras",
        "plugin_ref": "general-territorio",
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "allow_external_api": True,
            "allow_paid_calls": False,
        },
        "operation": "ibge_municipality_get",
        "inputs_sha256": HEX_A,
        "budget": {
            "currency": "USD",
            "max_paid_usd": 0.0,
            "max_provider_calls": 0,
        },
        "issued_at_utc": "2026-12-29T02:15:00Z",
        "expires_at_utc": "2026-12-29T02:40:00Z",
        "references": {
            "github_issue": "#35",
            "linear_issue": "GEN-26",
            "workflow_ref": ".github/workflows/general35-g4-forrageiras-pilot-v2-lab.yml",
            "source_commit_sha": "d9c2ad2013709e3dbea99f676776446d70a51057",
            "source_package_sha256": "7186b6970089c91e0ca51282dd5199b099a3be43f8d8c8ed7dbb483d49aabbec",
            "workflow_sha256": "6607ef6e38ef83e40a9f1d956639a5a8805331f074d39dda559a86df3b8e3d83",
        },
        "notes": "Consulta pública fixa IBGE sem chamadas pagas.",
    }


def _valid_recibo() -> dict:
    return {
        "schema_version": "general.recibo.v1",
        "receipt_id": "REC-G4-FORRAGEIRAS-52431580349",
        "mission_id": "GENERAL-G4-FORRAGEIRAS-20261229",
        "member": "forrageiras",
        "scope": "LAB_ONLY",
        "gates": {
            "OPERATIONAL_GO": False,
            "WRITE_ESCOLAR": "NO_GO",
            "actor_plugin_grant": False,
            "semantic_learning_proven": False,
        },
        "verdict": "PASS",
        "stop_reason": None,
        "inputs_sha256": HEX_A,
        "budget": {
            "currency": "USD",
            "paid_usd": 0.0,
            "provider_calls": 0,
            "cost_micro_usd": 0,
        },
        "timestamps": {
            "started_at_utc": "2026-12-29T02:16:56Z",
            "finished_at_utc": "2026-12-29T02:33:53Z",
            "recorded_at_utc": "2026-12-29T02:35:03Z",
        },
        "run": {
            "run_url": "https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52431580349/job/162192158646",
            "run_id": 52431580349,
            "job_id": 162192158646,
            "attempt": 1,
            "commit_sha": "d9c2ad2013709e3dbea99f676776446d70a51057",
            "runner": "GENERAL-LAB-WINDOWS",
        },
        "evidence_digests": {
            "raw_sha256": "0501fb0648ef4d802e66d3f94f16593f320fea04f455f48614c2a4da01d1be73",
            "normalized_sha256": "020b37d5be08e8161c89cfa49881fe99ff4ef0d8ed63add961a4747012e58d73",
            "final_snapshot_sha256": "364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691",
        },
        "reviewer": {
            "reviewed": True,
            "independent": True,
            "reviewer_id": "auditoria-independente-35",
            "review_ref": "https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8171903395",
            "review_sha256": None,
        },
        "source_format": "native_v1",
        "summary": "PILOT2 Forrageiras concluído em LAB sem chamadas pagas.",
    }


class TestSchemasAndCoreValidation(unittest.TestCase):
    def test_schema_files_exist_and_use_draft_2020_12(self) -> None:
        for name in ("missao.schema.json", "recibo.schema.json"):
            data = json.loads((CONTRACT_DIR / name).read_text(encoding="utf-8"))
            self.assertEqual(data["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertIs(data["additionalProperties"], False)

    def test_valid_missao_and_recibo(self) -> None:
        self.assertEqual(v.validate_missao(_valid_missao()), [])
        self.assertEqual(v.validate_recibo(_valid_recibo()), [])

    def test_rejects_operational_go_and_write_escolar(self) -> None:
        m = _valid_missao()
        m["gates"]["OPERATIONAL_GO"] = True
        m["gates"]["WRITE_ESCOLAR"] = "GO"
        m["scope"] = "PROD"
        errs = v.validate_missao(m)
        self.assertGreaterEqual(len(errs), 3)

    def test_stop_verdict_requires_stop_reason_and_pass_forbids_it(self) -> None:
        r = _valid_recibo()
        r["verdict"] = "STOP"
        r["stop_reason"] = None
        self.assertTrue(any("stop_reason" in e for e in v.validate_recibo(r)))
        r["stop_reason"] = "E26_T2_STOP_HISTORY_CONFIG"
        self.assertEqual(v.validate_recibo(r), [])

        r2 = _valid_recibo()
        r2["stop_reason"] = "NAO_DEVERIA_EXISTIR"
        self.assertTrue(any("stop_reason" in e for e in v.validate_recibo(r2)))

    def test_rejects_inverted_timestamps_and_bool_as_int(self) -> None:
        r = _valid_recibo()
        r["timestamps"]["finished_at_utc"] = "2026-12-29T02:00:00Z"
        r["budget"]["provider_calls"] = True
        errs = v.validate_recibo(r)
        self.assertTrue(any("finished_at_utc" in e for e in errs))
        self.assertTrue(any("provider_calls" in e for e in errs))

    def test_rejects_forbidden_keys_and_values(self) -> None:
        r = _valid_recibo()
        r["api_key"] = "dummy"
        self.assertTrue(any("chave proibida" in e for e in v.validate_recibo(r)))

        for bad_text in (
            "ghp_1234567890abcdef123456",
            "SQLite format 3 header",
            "C:\\Users\\fulano\\file.db",
            "CPF 123.456.789-00",
        ):
            r2 = _valid_recibo()
            r2["summary"] = bad_text
            self.assertTrue(any("valor proibido" in e for e in v.validate_recibo(r2)), bad_text)

    def test_strict_json_rejects_duplicate_keys_and_nan(self) -> None:
        with self.assertRaises(v.ValidationError):
            v.loads_strict('{"a": 1, "a": 2}')
        with self.assertRaises(v.ValidationError):
            v.loads_strict('{"a": NaN}')


class TestAdaptersWithPublicFixtures(unittest.TestCase):
    def test_adapt_g4_pilot2_run_52431580349(self) -> None:
        # Derivado do recibo público na #35#issuecomment-8171879592 (sintético, sem segredos)
        fixture = {
            "status": "G4_FORRAGEIRAS_PILOT2_NATIVE_MATCH",
            "role": "forrageiras",
            "operation": "ibge_municipality_get",
            "municipality": 5104203,
            "actual_public_get_calls": 1,
            "actor_plugin_grant": False,
            "broker_receipts_new": 4,
            "new_sessions": 1,
            "new_memory_refs": 2,
            "raw_sha256": "0501fb0648ef4d802e66d3f94f16593f320fea04f455f48614c2a4da01d1be73",
            "normalized_sha256": "020b37d5be08e8161c89cfa49881fe99ff4ef0d8ed63add961a4747012e58d73",
            "final_snapshot_sha256": "364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691",
            "journal_identity_sha256": "9e926b336cfb13acd22e6f9104de577725117e521669d24d959f08d687f99b24",
            "journal_chain_sha256": "ba87702b2d9d8500c64f04fe5dc2df577cf16e92159d6b506d4e09ab511454b7",
            "lease_released": True,
            "provider_calls": 0,
            "paid_usd": 0,
            "semantic_learning_proven": False,
            "operational_go": False,
        }
        out = v.adapt_g4_pilot_or_ring6(
            fixture,
            mission_id="GENERAL-35-G4-PILOT2-FORRAGEIRAS",
            receipt_id="G4-PILOT2-52431580349",
            started_at_utc="2026-12-29T02:16:56Z",
            finished_at_utc="2026-12-29T02:33:53Z",
            run_url="https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52431580349/job/162192158646",
            run_id=52431580349,
            job_id=162192158646,
            commit_sha="d9c2ad2013709e3dbea99f676776446d70a51057",
            independent_review=True,
            review_ref="https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8171903395",
        )
        self.assertEqual(out["verdict"], "PASS")
        self.assertEqual(out["member"], "forrageiras")
        self.assertEqual(out["source_format"], "g4_pilot2")
        self.assertEqual(v.validate_recibo(out), [])

    def test_adapt_g4_ring6_batch_run_52436555886(self) -> None:
        # Derivado do recibo público na #35#issuecomment-8174409715 e -8174885028
        fixture = {
            "status": "G4_RING6_BATCH_NATIVE_MATCH",
            "completed_roles": ["engenharia", "ciencias", "operacoes", "governanca", "vigia", "conselho"],
            "actual_public_get_calls": 6,
            "broker_receipts_new": 24,
            "new_sessions": 6,
            "new_memory_refs": 12,
            "final_snapshot_sha256": "beb33cac5cfe48fdd6b422c0f548cc78cfe7adb0cd5ea70183b1bad764cdb70e",
            "lease_released": True,
            "provider_calls": 0,
            "paid_usd": 0,
            "operational_go": False,
            "semantic_learning_proven": False,
        }
        out = v.adapt_g4_pilot_or_ring6(
            fixture,
            mission_id="GENERAL-35-G4-RING6",
            receipt_id="G4-RING6-52436555886",
            started_at_utc="2026-12-29T02:53:14Z",
            finished_at_utc="2026-12-29T04:31:03Z",
            run_url="https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52436555886/job/162208970704",
            run_id=52436555886,
            job_id=162208970704,
            commit_sha="f531b01309d30372dc64d84dcaa65019a792ae98",
            independent_review=True,
            review_ref="https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8174422197",
        )
        self.assertEqual(out["member"], "colonia_batch")
        self.assertEqual(len(out["members_completed"]), 6)
        self.assertEqual(v.validate_recibo(out), [])

    def test_adapt_micelio_fontes_observation_c9(self) -> None:
        # Derivado de docs/missoes/receipts/GENERAL-FONTES-MICELIO-20261225-C9.json
        fixture = {
            "schema": "general.fontes.observation.v1",
            "mission": "GENERAL-FONTES-MICELIO-20261225-C9",
            "scope": "GENERAL_LAB_ONLY",
            "executor": "CHATGPT_PLUGIN_TEMPORARIO",
            "classification": "OBSERVATION_UNVERIFIED_BY_HOST",
            "bound": False,
            "independent_review": False,
            "paid_model_calls": 0,
            "observations": [
                {
                    "tool": "crossref_doi",
                    "source": "https://api.crossref.org/works/10.1590%2Fes.288714",
                    "observed_at": "2026-12-25T16:34:10.058Z",
                    "http_status": 200,
                    "reported_sha256": "b616d96ad2142e6049617e4576f845b24f82818a03594dec98e96c5235d1a604",
                    "raw_http_sha256_recomputed": False,
                }
            ],
        }
        out = v.adapt_micelio_fontes_observation(fixture)
        self.assertEqual(out["verdict"], "OBSERVATION_ONLY")
        self.assertEqual(out["source_format"], "micelio_fontes_observation_v1")
        self.assertEqual(v.validate_recibo(out), [])

    def test_adapt_fontes44_local_ibge(self) -> None:
        # Derivado de docs/missoes/RECIBOS-FONTES44.json (ibge_municipio)
        fixture = {
            "recibo": {
                "missao": "GENERAL-DADOS-PESQUISA-001",
                "versao": "0.1.0",
                "operacao": "ibge_municipio",
                "utc": "2026-12-22T23:02:10.389193+00:00",
                "fim_utc": "2026-12-22T23:02:12.896035+00:00",
                "fontes": [
                    {
                        "origem": "https://servicodados.ibge.gov.br/api/v1/localidades/municipios/5107040",
                        "metodo": "GET",
                        "http": 200,
                        "bytes": 478,
                        "sha256": "20ac60bdf74600dc6a07f1f3f4e714f4fdae3bf0882423b4b2591d41d99eaf45",
                    }
                ],
                "custo_usd": None,
                "entrada_sha256": "d412e253c909a9c04c0d5a401da6d031299547eba8703c694349f837ebf8dae8",
                "resultado_sha256": "710a708ffd789e39943414fd1a6a4927b9fb0b794f68aa5641eddc78285c05a5",
                "status": "OK",
                "recibo_sha256": "de95d264eb588a8b8967946bb0484d6f6a133839a774539bf27745fde1253e1f",
            }
        }
        out = v.adapt_fontes44_local(fixture)
        self.assertEqual(out["verdict"], "PASS")
        self.assertEqual(out["budget"]["paid_usd"], 0.0)
        self.assertEqual(v.validate_recibo(out), [])

    def test_adapt_legacy_receipt26_manual_and_l4(self) -> None:
        # Derivado do formato de general_executor/legacy_receipts26.py (sintético)
        manual = {
            "mission": "GENERAL-ENG-001:manual-deepseek-codex25c1:v1",
            "request_sha256": HEX_A,
            "provider_id": "synthetic-id-001",
            "model": "deepseek-flash",
            "input_tokens": 100,
            "output_tokens": 20,
            "cost_micro_usd": 54,
            "synthetic_reply_verified": True,
            "followup_question": "ok",
        }
        out_m = v.adapt_legacy_receipt26(
            "GENERAL-ENG-001:manual-deepseek-codex25c1:v1",
            manual,
            started_at_utc="2026-12-25T10:00:00Z",
            finished_at_utc="2026-12-25T10:00:02Z",
        )
        self.assertEqual(out_m["source_format"], "legacy_receipts26_manual")
        self.assertEqual(out_m["budget"]["cost_micro_usd"], 54)
        self.assertEqual(v.validate_recibo(out_m), [])

        l4 = {
            "id": "synthetic-l4-001",
            "model": "DeepSeek-V4.1-Flash-1017",
            "answer": "synthetic-only",
            "input_tokens": 50,
            "output_tokens": 10,
            "cost_micro_usd": 27,
            "etapa": "L4",
            "transport": "https",
            "prompt_sha256": HEX_B,
        }
        out_l4 = v.adapt_legacy_receipt26(
            "GENERAL-ENG-001:l4-chatgpt-deepseek-v1",
            l4,
            started_at_utc="2026-12-25T11:00:00Z",
            finished_at_utc="2026-12-25T11:00:03Z",
        )
        self.assertEqual(out_l4["source_format"], "legacy_receipts26_l4")
        self.assertEqual(v.validate_recibo(out_l4), [])

    def test_cli_validate_and_adapt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_m = Path(tmp) / "m.json"
            p_m.write_text(json.dumps(_valid_missao()), encoding="utf-8")
            self.assertEqual(v.main(["--kind", "missao", str(p_m)]), 0)

            p_r = Path(tmp) / "r.json"
            p_r.write_text(json.dumps(_valid_recibo()), encoding="utf-8")
            self.assertEqual(v.main(["--kind", "recibo", str(p_r)]), 0)

            bad = _valid_recibo()
            bad["scope"] = "PROD"
            p_bad = Path(tmp) / "bad.json"
            p_bad.write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(v.main(["--kind", "recibo", str(p_bad)]), 1)


if __name__ == "__main__":
    unittest.main()
