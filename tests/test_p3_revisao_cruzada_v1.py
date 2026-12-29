"""Testes offline da revisão cruzada P3 / GEN-23 em general.recibo.v1."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import p3_revisao_cruzada_v1 as x  # noqa: E402
from core import p3_public_review35 as p3  # noqa: E402


class P3CrossReviewV1(unittest.TestCase):
    def test_eight_review_receipts_valid_v1(self):
        out = x.build()
        self.assertEqual(out["technical_checks"], "PASS")
        self.assertIs(out["authenticated_cross_review"], False)
        self.assertEqual(len(out["source_receipts_v1"]), 5)
        reviews = out["review_receipts_v1"]
        self.assertEqual(len(reviews), 8)
        pairs = {(r["member"], r["review_ref"].split("subject:")[1].split(";")[0])
                 for r in (dict(rv, review_ref=rv["reviewer"]["review_ref"]) for rv in reviews)}
        self.assertEqual(pairs, {(a, b) for a in x.REVIEWERS for b in x.TARGETS})
        for r in reviews:
            x.v1.assert_valid("recibo", r)
            self.assertEqual(r["schema_version"], "general.recibo.v1")
            self.assertEqual(r["verdict"], "OBSERVATION_ONLY")
            self.assertIs(r["reviewer"]["independent"], False)
            self.assertEqual(r["reviewer"]["reviewer_id"], "offline-deterministico-nao-autenticado")
            self.assertIs(r["gates"]["OPERATIONAL_GO"], False)
            self.assertEqual(r["gates"]["WRITE_ESCOLAR"], "NO_GO")
            self.assertIs(r["gates"]["semantic_learning_proven"], False)
            self.assertEqual(r["budget"]["paid_usd"], 0)
            self.assertEqual(r["budget"]["provider_calls"], 0)
        for s in out["source_receipts_v1"]:
            x.v1.assert_valid("recibo", s)
            self.assertEqual(s["verdict"], "PASS")
        self.assertEqual([s["member"] for s in out["source_receipts_v1"]],
                         ["forrageiras", "engenharia", "ciencias", "operacoes", "governanca"])

    def test_deterministic(self):
        self.assertEqual(json.dumps(x.build(), sort_keys=True), json.dumps(x.build(), sort_keys=True))

    def test_no_opinion_attributed_to_identity(self):
        for r in x.build()["review_receipts_v1"]:
            self.assertIn("NAO comprovada", r["summary"])
            self.assertIn("signed_opinion:false", r["reviewer"]["review_ref"])

    def test_counterproof_tampered_marker(self):
        m = p3.public_manifest()
        m["records"][1]["paid_usd"] = 1
        with self.assertRaises(PermissionError):
            x.build(manifest=m)
        m = p3.public_manifest()
        m["records"][2]["role"] = "vigia"
        with self.assertRaises(PermissionError):
            x.build(manifest=m)
        m = p3.public_manifest()
        m["records"].reverse()
        with self.assertRaises(PermissionError):
            x.build(manifest=m)

    def test_counterproof_pilot2_anchor(self):
        p = copy.deepcopy(x.PILOT2_MARKER)
        p["final_snapshot_sha256"] = "0" * 64
        with self.assertRaises(PermissionError):
            x.build(pilot2=p)
        p = copy.deepcopy(x.PILOT2_MARKER)
        p["paid_usd"] = 0.5
        with self.assertRaises(PermissionError):
            x.build(pilot2=p)

    def test_counterproof_batch(self):
        b = copy.deepcopy(x.BATCH_MARKER)
        b["lease_released"] = False
        with self.assertRaises(PermissionError):
            x.build(batch=b)

    def test_counterproof_scope_and_self_review(self):
        out = x.build()
        src = {s["member"]: s for s in out["source_receipts_v1"]}
        finding = {"role": "engenharia", "evidence_sha256": "a" * 64}
        for reviewer, target in (("engenharia", "ciencias"), ("vigia", "vigia"), ("conselho", "forrageiras"),
                                 ("vigia", "conselho")):
            with self.assertRaises(PermissionError):
                x.review_receipt(reviewer, target, finding, src["engenharia"], "b" * 64, "c" * 64)
        with self.assertRaises(PermissionError):
            x.review_receipt("vigia", "ciencias", finding, src["ciencias"], "b" * 64, "c" * 64)

    def test_validator_rejects_forged_independent_gate(self):
        r = copy.deepcopy(x.build()["review_receipts_v1"][0])
        r["gates"]["OPERATIONAL_GO"] = True
        with self.assertRaises(x.v1.ValidationError):
            x.v1.assert_valid("recibo", r)

    def test_cli_summary(self):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "p3_revisao_cruzada_v1.py"), "--summary"],
                              capture_output=True, text=True, cwd=ROOT, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["review_receipts_v1"], 8)
        self.assertEqual(data["db_writes"], 0)


if __name__ == "__main__":
    unittest.main()
