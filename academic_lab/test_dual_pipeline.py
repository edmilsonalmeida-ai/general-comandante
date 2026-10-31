import os
import unittest
from providers.dual_pipeline import classify_task, parse_reviewer_verdict, run_dual_mission
from providers.deepseek_client import gate_allows_call


class DualOfflineTests(unittest.TestCase):
    def setUp(self):
        for k in list(os.environ):
            if k.startswith(("GENERAL_MODEL", "SUPERLAB_", "OMEGA_MODEL", "DEEPSEEK_")):
                os.environ.pop(k, None)

    def test_simple_query_no_model(self):
        r = run_dual_mission({"title": "x"}, intent="consulta_status", domain="GENERAL")
        self.assertEqual(r["task_class"], "simple_query")
        self.assertEqual(r["model_calls"], 0)

    def test_flag_off_refuse(self):
        r = run_dual_mission({"title": "Parecer", "points": ["a"]}, intent="parecer", domain="GENERAL")
        self.assertEqual(r["model_calls"], 0)
        self.assertEqual(r["review"]["verdict"], "REFUSE")

    def test_gate_key_absent(self):
        os.environ["GENERAL_MODEL_ENABLED"] = "true"
        ok, reason = gate_allows_call(domain="GENERAL")
        self.assertFalse(ok)
        self.assertEqual(reason, "KEY_ABSENT")

    def test_parse_accept(self):
        p = parse_reviewer_verdict('{"verdict":"ACCEPT","reasons":[],"must_fix":[],"evidence_gaps":[]}')
        self.assertEqual(p["verdict"], "ACCEPT")
        self.assertFalse(p["academic_approval"])

    def test_parse_garbage_refuse(self):
        self.assertEqual(parse_reviewer_verdict("not json")["verdict"], "REFUSE")

    def test_classify(self):
        self.assertEqual(classify_task("parecer"), "document_production")
        self.assertEqual(classify_task("lista"), "simple_query")

    def test_never_promotes_without_human(self):
        r = run_dual_mission({"title": "R"}, intent="relatorio", domain="GENERAL")
        self.assertFalse(r.get("promoted"))
        self.assertFalse(r["l4_homologation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
