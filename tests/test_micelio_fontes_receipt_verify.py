import unittest
from pathlib import Path
from core.micelio_fontes_receipt_verify import verify_all, verify_receipt, PREFIX

ROOT = Path(__file__).resolve().parents[1] / "docs" / "missoes" / "receipts"

class FontesReceiptTests(unittest.TestCase):
    def test_four_pinned_receipts(self):
        rows = verify_all(ROOT)
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row["observations"] for row in rows), 19)
        for row in rows:
            self.assertTrue(row["content_integrity"])
            for key in ("historical_identity_bound", "delivery_verified", "learning_verified", "independent_review"):
                self.assertIs(row[key], False)

    def test_alteration_rejected_for_each_cycle(self):
        for cycle in range(2, 6):
            raw = (ROOT / (PREFIX + str(cycle) + ".json")).read_bytes()
            with self.subTest(cycle=cycle), self.assertRaises(ValueError):
                verify_receipt(cycle, raw + b" ")

    def test_wrong_cycle_and_type_rejected(self):
        raw = (ROOT / (PREFIX + "2.json")).read_bytes()
        for cycle, value in ((3, raw), (True, raw), (6, raw), (2, raw.decode()), (2, b"")):
            with self.subTest(cycle=cycle), self.assertRaises(ValueError):
                verify_receipt(cycle, value)

if __name__ == "__main__":
    unittest.main()
