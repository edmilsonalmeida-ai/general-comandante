import importlib.util,os,unittest
P=os.path.join(os.path.dirname(__file__),"..","scripts","general_horus_deepseek.py")
S=importlib.util.spec_from_file_location("horus_dsk",P)
m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
class TestHorusDeepSeek(unittest.TestCase):
 def test_synthetic_class(self):self.assertEqual(m.FIXTURE["classification"],"SYNTHETIC")
 def test_three_roles(self):self.assertEqual(set(m.ROLES),{"CIENCIA","ENGENHARIA","AUDITORIA"})
 def test_fixed_budgets(self):self.assertEqual(m.MAX_CALLS,3);self.assertLessEqual(m.MAX_TOKENS,1400)
 def test_privacy_gate(self):
  for item in ("CPF","/mnt/data/A.pdf","COORDIA","dados_brutos2026"):
   with self.subTest(item=item),self.assertRaises(ValueError):m.privacy_gate(item)
 def test_reject_role(self):
  with self.assertRaises(ValueError):m.invoke("COORDIA",[],"no-key")
 def test_no_key_no_api(self):
  old=os.environ.pop("GENERAL_DEEPSEEK_API_KEY",None)
  try:self.assertEqual(m.main(),4)
  finally:
   if old:os.environ["GENERAL_DEEPSEEK_API_KEY"]=old
