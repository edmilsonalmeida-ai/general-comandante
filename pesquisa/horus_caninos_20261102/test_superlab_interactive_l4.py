"""Testes do SUPERLAB L4: agente A e agente B interagem de verdade via 4 turnos, cliente fake offline."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
P = Path(__file__).with_name("superlab_interactive_l4.py")
S = importlib.util.spec_from_file_location("horus_superlab_l4",P)
m = importlib.util.module_from_spec(S)
S.loader.exec_module(m)

class FakeAPI:
    def __init__(self):
        self.calls=[]
    def __call__(self,body):
        self.calls.append(copy.deepcopy(body))
        index=len(self.calls)
        answer={
            "status":"REVISE",
            "claims":[f"conclusao_{index}"],
            "objections":[f"objection_{index}"],
            "unknowns":[f"unknown_{index}"],
            "sources":["10.1073/pnas.2116630118"],
            "paper_disputes":[],
        }
        return {"model":"mock-deepseek-no-api","choices":[{"message":{"content":json.dumps(answer)}}],
                "usage":{"total_tokens":index*10}}

class TestSuperLABInteractive(unittest.TestCase):
    def test_a1_blind(self):
        p=m.task("A",1)
        self.assertNotIn("gpt_baseline",p)
    def test_b1_gets_gpt(self):
        p=m.task("B",1)
        self.assertEqual(p["gpt_baseline"],m.GPT_BASIS)
    def test_a2_receives_b1(self):
        previous={"A1":{"status":"REVISE","claims":["A"],"objections":["A"],"unknowns":["A"],"sources":[]},
                  "B1":{"status":"REFUSE","claims":["B"],"objections":["B"],"unknowns":["B"],"sources":[]}}
        self.assertEqual(m.task("A",2,previous)["counterparty"]["claims"],["B"])
    def test_b2_receives_a2(self):
        previous={"B1":{"status":"REVISE","claims":["B"],"objections":["B"],"unknowns":["B"],"sources":[]},
                  "A2":{"status":"ACCEPT","claims":["A2"],"objections":["A"],"unknowns":["A"],"sources":[]}}
        self.assertEqual(m.task("B",2,previous)["counterparty"]["claims"],["A2"])
    def test_one_run_makes_four_real_interactions_in_mock(self):
        api=FakeAPI();result=m.run(client=api)
        self.assertEqual(result["deepseek_paid_calls"],4)
        self.assertEqual(len(api.calls),4)
        texts=[json.loads(x["messages"][1]["content"]) for x in api.calls]
        self.assertNotIn("gpt_baseline",texts[0])
        self.assertIn("gpt_baseline",texts[1])
        self.assertEqual(texts[2]["counterparty"]["claims"],["conclusao_2"])
        self.assertEqual(texts[3]["counterparty"]["claims"],["conclusao_3"])
        self.assertFalse(result["scientific_homologation"])
    def test_third_adversarial_receives_both(self):
        api=FakeAPI(); result=m.run(third=True,client=api)
        self.assertEqual(result["deepseek_paid_calls"],5)
        body=json.loads(api.calls[4]["messages"][1]["content"])
        self.assertEqual(body["A_final"]["claims"],["conclusao_3"])
        self.assertEqual(body["B_final"]["claims"],["conclusao_4"])
    def test_invalid_status_rejected(self):
        v={"status":"GO_PROD","claims":[],"objections":["x"],"unknowns":["y"],"sources":[]}
        with self.assertRaisesRegex(ValueError,"SCHEMA"):m.validate_reply(v)
    def test_missing_objection_rejected(self):
        v={"status":"REVISE","claims":[],"objections":[],"unknowns":["y"],"sources":[]}
        with self.assertRaisesRegex(ValueError,"MISSING_CRITIQUE"):m.validate_reply(v)
    def test_missing_paper_disputes_rejected(self):
        v={"status":"REVISE","claims":[],"objections":["x"],"unknowns":["y"],"sources":[]}
        with self.assertRaisesRegex(ValueError,"BAD_PAPER_DISPUTES"):
            m.validate_reply(v)
    def test_sensitive_content_rejected(self):
        with self.assertRaisesRegex(ValueError,"PERSONAL_DATA"):
            m.sanitize_document({"a":"dados_brutos20260914.csv.gz"})
    def test_invalid_role_refused(self):
        with self.assertRaisesRegex(ValueError,"UNEXPECTED_TURN"):
            m.task("Z",1)
    def test_budget_max_five_calls(self):
        stages,cost=m.plan(True)
        self.assertEqual(len(stages),5)
        self.assertLess(cost,m.MAX_BUDGET_USD)
    def test_no_openai_api_claim(self):
        self.assertIn("NO_NEW_OPENAI_API_CALL",m.run(client=FakeAPI())["gpt_participation"])
    def test_empty_or_nonsense_reply_fail_closed(self):
        with self.assertRaises(ValueError):
            m.invoke(m.payload("A",1),"not-real",lambda p:{"choices":[{"message":{"content":"  "}}]})
    def test_no_personal_dna_sent(self):
        api=FakeAPI();m.run(client=api)
        for x in api.calls:
            raw=json.dumps(x).lower()
            self.assertNotIn("dados_brutos",raw)
            self.assertNotIn("cpf:",raw)
if __name__=="__main__":
    unittest.main(verbosity=2)
