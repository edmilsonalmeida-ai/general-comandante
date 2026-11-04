"""Testes de robustez adicionais para o SUPERLAB.
Cobrem casos de schema inválido, conteúdo sensível e limites.
"""
import unittest
from superlab_privacy import check_outbound, sanitize_document

class RobustnessTests(unittest.TestCase):
    def test_sensitive_embedded_blocked(self):
        payload = {"messages": [{"content": "estudo normal com cpf: 123 no meio"}]}
        with self.assertRaisesRegex(ValueError, "PERSONAL_DATA"):
            check_outbound(payload)

    def test_oversized_blocked(self):
        big = {"data": "x" * 20000}
        with self.assertRaisesRegex(ValueError, "INPUT_LIMIT"):
            check_outbound(big, max_bytes=1000)

    def test_clean_payload_passes(self):
        clean = {"status": "REVISE", "claims": ["hipótese"], "objections": ["obj"]}
        result = sanitize_document(clean)
        self.assertIsInstance(result, bytes)
        self.assertGreater(len(result), 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
