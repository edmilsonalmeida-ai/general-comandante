"""HÓRUS: testes de isolamento de papéis, custo e dados públicos, sem API paga."""
import importlib.util
from pathlib import Path
import unittest

P = Path(__file__).with_name("deepseek_dual_lab.py")
spec=importlib.util.spec_from_file_location("horus_ds_multi", P)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class TestResearchMultiAgents(unittest.TestCase):
    def test_a_independent_of_gpt(self):
        x=m.payload("A")
        self.assertNotIn("parecer_GPT",str(x))
        self.assertNotIn(m.GPT_VIEW,str(x))
    def test_b_includes_gpt(self):
        self.assertIn(m.GPT_VIEW,str(m.payload("B")))
    def test_c_receives_only_formal_previous(self):
        self.assertIn("REVISE",str(m.payload("C",[{"role":"A","status":"REVISE"}])))
    def test_unknown_role_refused(self):
        with self.assertRaises(ValueError): m.payload("OTHER")
    def test_risk_of_personal_data_rejected(self):
        p=m.payload("A")
        p["messages"][1]["content"]="cpf: 000"
        with self.assertRaisesRegex(ValueError,"PRIVACY"): m.check_outbound(p)
    def test_no_genomic_patient_file(self):
        p=m.payload("A")
        p["messages"][1]["content"]="dados_brutos20260914.csv.gz"
        with self.assertRaisesRegex(ValueError,"PRIVACY"): m.check_outbound(p)
    def test_cost_bound_three_calls(self):
        estimated=sum(m.worst_case_cost(m.check_outbound(m.payload(r,{} if r=="C" else None))) for r in "ABC")
        self.assertLess(estimated,m.BUDGET_USD)
    def test_bounded_calls_and_tokens(self):
        self.assertEqual(m.MAX_OUTPUT,1800)
        self.assertLessEqual(m.MAX_INPUT_BYTES,15000)
    def test_public_sources(self):
        self.assertGreaterEqual(len(m.SOURCES),6)
        self.assertTrue(all("title" in row and ("doi" in row or "url" in row) for row in m.SOURCES))
if __name__=="__main__":
    unittest.main(verbosity=2)
