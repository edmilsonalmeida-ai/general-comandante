import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from resource_gateway import choose,dispatch,clean_codex_env
class GatewayTests(unittest.TestCase):
 def task(self,**kw):
  t=dict(domain='GENERAL',objective='Criar conversor',expected_delivery='Conversor testado');t.update(kw);return t
 def test_normal_first(self):self.assertEqual(choose(self.task())['resource'],'normal')
 def test_codex_gate(self):self.assertEqual(choose(self.task(resource='codex'))['resource'],'none')
 def test_auto_codex_after_difficulty(self):self.assertEqual(choose(self.task(task_type='build',normal_agent_attempted=True,difficulty_evidence=['Parser não suporta formato']))['resource'],'codex')
 def test_deepseek_requires_benefit(self):self.assertEqual(choose(self.task(resource='deepseek'))['resource'],'none')
 def test_deepseek_targeted(self):self.assertEqual(choose(self.task(resource='deepseek',deepseek_benefit='Revisar hipótese específica'))['resource'],'deepseek')
 def test_domain_rejected(self):self.assertEqual(choose(self.task(domain='OTHER'))['resource'],'none')
 def test_plan_makes_no_calls(self):
  with tempfile.TemporaryDirectory() as d,patch('subprocess.run') as run:
   self.assertFalse(dispatch(self.task(resource='codex',normal_agent_failed=True,failure_evidence=['erro']),Path(d))['executed']);run.assert_not_called()
 def test_api_environment_removed(self):
  with patch.dict('os.environ',{'OPENAI_API_KEY':'dummy','GENERAL_DEEPSEEK_API_KEY':'dummy','CODEX_ACCESS_TOKEN':'dummy'}):
   env=clean_codex_env();self.assertNotIn('OPENAI_API_KEY',env);self.assertNotIn('GENERAL_DEEPSEEK_API_KEY',env);self.assertNotIn('CODEX_ACCESS_TOKEN',env)
if __name__=='__main__':unittest.main()
