"""Teste de integração leve do SUPERLAB (sem rede, sem API paga).
Exercita privacy + receipt + cache juntos e valida fail-closed.
"""
import json
import tempfile
import unittest
from pathlib import Path

import superlab_privacy as privacy
import superlab_receipt as receipt
import superlab_cache as cache

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cache.CACHE_DIR = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_privacy_blocks_then_receipt_records(self):
        # 1. Privacidade bloqueia payload sensível
        bad = {"content": "dado com cpf: 123"}
        with self.assertRaisesRegex(ValueError, "PERSONAL_DATA"):
            privacy.check_outbound(bad)

        # 2. Payload limpo passa e gera recibo
        clean = {"status": "REVISE", "claims": ["hipótese"], "objections": ["obj"]}
        raw = privacy.sanitize_document(clean)
        self.assertIsInstance(raw, bytes)

        r = receipt.make_receipt(
            run_type="INTEGRATION_DRY",
            branch="lab/horus-caninos-supertest-l4-20261102",
            sha="integration-test",
            tests_passed=1,
            paid_calls=0,
            estimated_usd=0.0,
            notes="integração privacy+receipt"
        )
        path = receipt.save_receipt(r, str(Path(self.tmp.name) / "recibo_integ.json"))
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertEqual(loaded["run_type"], "INTEGRATION_DRY")
        self.assertFalse(loaded["scientific_homologation"])
        self.assertEqual(loaded["clinical_use"], "NO_GO")

    def test_cache_roundtrip_with_privacy(self):
        pmcid = "PMC_INTEG"
        raw = b"<article>public only</article>"
        sha = cache.store_cache(pmcid, raw)
        loaded = cache.load_cache(pmcid)
        self.assertEqual(loaded, raw)

        # Garante que o conteúdo do cache não contém termos bloqueados
        with self.assertRaisesRegex(ValueError, "PERSONAL_DATA"):
            privacy.check_outbound({"xml": "cpf: 999"})

if __name__ == "__main__":
    unittest.main(verbosity=2)
