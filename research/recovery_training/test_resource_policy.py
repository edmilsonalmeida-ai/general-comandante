import unittest
from resource_policy import codex_allowed,deepseek_decision
class ResourcePolicyTests(unittest.TestCase):
 def args(self,**kw):
  p=dict(objective='Diagnosticar divergência',expected_delivery='Correção verificável',balance_usd='9.90',estimated_next_usd='.001',mission_spent_usd='0',month_spent_usd='.05');p.update(kw);return p
 def test_codex_not_first_choice(self):self.assertFalse(codex_allowed(normal_agent_failed=False,failure_evidence=['log']))
 def test_codex_requires_evidence(self):self.assertFalse(codex_allowed(normal_agent_failed=True,failure_evidence=[]))
 def test_codex_after_verified_failure(self):self.assertTrue(codex_allowed(normal_agent_failed=True,failure_evidence=['teste reprovado no artefato']))
 def test_codex_for_concrete_difficulty(self):self.assertTrue(codex_allowed(normal_agent_attempted=True,difficulty_evidence=['Formato não suportado após testar o leitor disponível'],expected_delivery='Construir e testar conversor'))
 def test_construction_alone_does_not_escalate(self):self.assertFalse(codex_allowed(normal_agent_attempted=True,expected_delivery='Criar um script'))
 def test_difficulty_requires_initial_attempt(self):self.assertFalse(codex_allowed(difficulty_evidence=['difícil'],expected_delivery='Criar conversor'))
 def test_deepseek_existing_credit_allowed(self):self.assertTrue(deepseek_decision(**self.args())['allowed'])
 def test_no_objective_no_call(self):self.assertFalse(deepseek_decision(**self.args(objective=''))['allowed'])
 def test_no_duplicate_charge(self):self.assertEqual(deepseek_decision(**self.args(duplicate_valid_result=True))['reason'],'REUSE_VERIFIED_RESULT')
 def test_insufficient_credit_no_topup(self):self.assertFalse(deepseek_decision(**self.args(balance_usd='0'))['allowed'])
 def test_mission_budget(self):self.assertFalse(deepseek_decision(**self.args(mission_spent_usd='.05'))['allowed'])
 def test_month_budget(self):self.assertFalse(deepseek_decision(**self.args(month_spent_usd='5'))['allowed'])
 def test_unknown_balance(self):self.assertFalse(deepseek_decision(**self.args(balance_usd=None))['allowed'])
 def test_nonfinite_estimate(self):self.assertFalse(deepseek_decision(**self.args(estimated_next_usd='NaN'))['allowed'])
if __name__=='__main__':unittest.main()
