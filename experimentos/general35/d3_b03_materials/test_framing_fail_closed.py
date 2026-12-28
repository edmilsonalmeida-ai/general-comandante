"""Synthetic DEV tests — no B02/B03 holdout items."""
from __future__ import annotations

import unittest
from decimal import Decimal
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from framing_fail_closed import (  # noqa: E402
    Frame,
    OperandPick,
    detect_source_anchoring,
    evaluate_hybrid,
    make_frame,
    deterministic_compute,
)


class FramingTests(unittest.TestCase):
    def test_digests_stable_and_coupled(self):
        f = make_frame("Qual o déficit de 2024 em Primavera?", "Fonte: Brasil 2023 valor 10")
        self.assertEqual(len(f.statement_digest), 64)
        self.assertEqual(len(f.source_digest), 64)
        self.assertNotEqual(f.statement_digest, f.source_digest)
        f2 = make_frame("Qual o déficit de 2024 em Primavera?", "Fonte: Brasil 2023 valor 11")
        self.assertNotEqual(f.derived_digest, f2.derived_digest)

    def test_anchor_period_from_source(self):
        st = "Use apenas o ano pedido no enunciado: 2024."
        so = "Relatório nacional 2023 com série histórica."
        anchored, code = detect_source_anchoring(st, so, "2023", "Primavera")
        self.assertTrue(anchored)
        self.assertEqual(code, "ANCHOR_PERIOD_FROM_SOURCE")

    def test_no_anchor_when_period_in_statement(self):
        st = "Calcule o total de 2023 para o município."
        so = "Tabela 2023 município X = 5"
        anchored, code = detect_source_anchoring(st, so, "2023", "município X")
        self.assertFalse(anchored)
        self.assertEqual(code, "OK")

    def test_compute_abs_diff(self):
        pick = OperandPick(
            operation="abs_diff",
            operands=(Decimal("10"), Decimal("4")),
            unit="un",
            period="2024",
            territory="LAB",
            evidence_quote="déficit de 2024",
        )
        self.assertEqual(deterministic_compute(pick), Decimal("6"))

    def test_hybrid_fails_on_anchor_even_if_math_ok(self):
        frame = make_frame(
            "Enunciado: comparar 2024 em Primavera do Leste; ignore outros anos.",
            "Fonte oficial Brasil 2023: mínimo 10 máximo 16",
        )
        pick = OperandPick(
            operation="abs_diff",
            operands=(Decimal("16"), Decimal("10")),
            unit="un",
            period="2023",  # sourced year, not statement year
            territory="Brasil",
            evidence_quote="mínimo 10 máximo 16",
        )
        out = evaluate_hybrid(frame, pick, expected=Decimal("6"))
        self.assertEqual(out["status"], "FAIL")
        self.assertEqual(out["code"], "ANCHOR_PERIOD_FROM_SOURCE")

    def test_hybrid_pass_aligned(self):
        frame = make_frame(
            "Calcule abs_diff entre mínimo 10 e máximo 16 para 2024 em LAB-cidade.",
            "Fonte LAB-cidade 2024: mínimo 10 máximo 16",
        )
        pick = OperandPick(
            operation="abs_diff",
            operands=(Decimal("16"), Decimal("10")),
            unit="un",
            period="2024",
            territory="LAB-cidade",
            evidence_quote="mínimo 10 máximo 16",
        )
        out = evaluate_hybrid(frame, pick, expected=Decimal("6"))
        self.assertEqual(out["status"], "PASS")
        self.assertEqual(out["value"], "6")

    def test_refuse_unknown_op(self):
        pick = OperandPick(
            operation="pow",
            operands=(Decimal("2"), Decimal("3")),
            unit="u",
            period="2024",
            territory="LAB",
            evidence_quote="Calcule abs_diff",
        )
        with self.assertRaises(ValueError):
            deterministic_compute(pick)


if __name__ == "__main__":
    unittest.main()
