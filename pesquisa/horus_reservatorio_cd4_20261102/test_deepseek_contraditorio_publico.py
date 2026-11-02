"""HÓRUS L4: adversarial tests of a public-only DeepSeek debate."""
import importlib.util, json, os, pathlib, unittest
P=pathlib.Path(__file__).with_name("deepseek_contraditorio_publico.py")
S=importlib.util.spec_from_file_location("horus_ds_public",P);m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
class TestPublicDebate(unittest.TestCase):
    def test_three_roles(self):
        self.assertEqual(m.MAX_CALLS,3)
        self.assertEqual(m.budget_check()<=m.BUDGET_USD,True)
    def test_public_only_sources(self):
        src=json.dumps(m.SOURCES).lower()
        for forbidden in ("cpf","patient_id","senha","dados_brutos","clinical_history","coordia","payload_viral"):
            self.assertNotIn(forbidden,src)
    def test_causal_link_not_preassumed(self):
        self.assertIn("causal ancestral variants unmeasured",m.SOURCES[0]["finding"])
        self.assertIn("not causal identity",m.GPT_BASIS)
    def test_agent_a_blind(self):
        p=m.body_for("A")
        self.assertNotIn("gpt_basis",p["messages"][1]["content"])
    def test_agent_b_considers_a_and_gpt(self):
        p=m.body_for("B",{"A":{"claims":["critique"]}})
        q=json.loads(p["messages"][1]["content"])
        self.assertEqual(q["A_short"]["claims"],["critique"])
        self.assertIn("gpt_basis",q)
    def test_agent_c_receives_both(self):
        p=m.body_for("C",{"A":{"claims":["A"]},"B":{"claims":["B"]}})
        q=json.loads(p["messages"][1]["content"])
        self.assertEqual(q["B_short"]["claims"],["B"])
    def test_no_procedural_molecular_design(self):
        self.assertIn("NO genetic sequences",m.SYSTEM)
        self.assertIn("NOT full-text access",m.SYSTEM)
    def test_unknown_role_fails(self):
        with self.assertRaisesRegex(ValueError,"UNKNOWN_ROLE"):m.body_for("D")
    def test_reject_personal_context(self):
        with self.assertRaisesRegex(ValueError,"NO_GO_PERSONAL_DATA"):
            m.base.sanitize_document({"history":"paciente:123"})
    def test_fake_response_requires_evidence(self):
        v={"status":"REVISE","claims":["a"],"objections":["b"],"unknowns":["c"],"sources":[],"paper_disputes":[]}
        self.assertEqual(m.base.validate_reply(v),v)
    def test_reject_unsupported_refute(self):
        v={"status":"REVISE","claims":["a"],"objections":["b"],"unknowns":["c"],"sources":[]}
        with self.assertRaisesRegex(ValueError,"BAD_PAPER_DISPUTES"):m.base.validate_reply(v)
    def test_cost_reservation_cap(self):
        self.assertLess(m.budget_check(),0.65)
if __name__=="__main__":unittest.main(verbosity=2)
