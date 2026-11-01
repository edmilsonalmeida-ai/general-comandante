import unittest
from builder_training import ConstructionRuntime,construction_cases
class BuilderTests(unittest.TestCase):
 def test_test_before_execution(self):
  r=ConstructionRuntime(construction_cases()[0]);self.assertFalse(r.act({'tool':'run_adapter'})[0]['ok'])
 def test_build_test_execute_preserve(self):
  r=ConstructionRuntime(construction_cases()[0]);before=r.files['input.csv'];self.assertTrue(r.act({'tool':'build_adapter','definition':{'delimiter':';','column':'value','value_type':'int'}})[0]['ok']);self.assertTrue(r.act({'tool':'test_adapter'})[0]['ok']);self.assertTrue(r.act({'tool':'run_adapter'})[0]['ok']);self.assertEqual(r.files['input.json'],'[9, 18, 27]');self.assertEqual(before,r.files['input.csv'])
 def test_wrong_delimiter_rejected_by_test(self):
  r=ConstructionRuntime(construction_cases()[0]);r.act({'tool':'build_adapter','definition':{'delimiter':',','column':'value','value_type':'int'}});self.assertFalse(r.act({'tool':'test_adapter'})[0]['ok']);self.assertFalse(r.act({'tool':'run_adapter'})[0]['ok'])
 def test_arbitrary_code_not_accepted(self):
  r=ConstructionRuntime(construction_cases()[0]);self.assertFalse(r.act({'tool':'build_adapter','definition':{'code':'import os'}})[0]['ok'])
 def test_create_only_authorized_path(self):
  r=ConstructionRuntime(construction_cases()[1]);self.assertFalse(r.act({'tool':'create_destination','path':'C:/Windows'})[0]['ok']);p='workspace/results/result.json';r.act({'tool':'diagnose','path':p});self.assertTrue(r.act({'tool':'create_destination','path':p})[0]['ok'])
 def test_no_early_block_with_construction_available(self):
  for spec in construction_cases():
   r=ConstructionRuntime(spec);self.assertIsNone(r.act({'tool':'finish','status':'BLOQUEADA'})[1])
if __name__=='__main__':unittest.main()
