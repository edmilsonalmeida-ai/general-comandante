import unittest
from experimentos.general35.d3_transfer_candidate.runtime import probe as m
class Test(unittest.TestCase):
 def test_oracle(self):
  a,b=m.SAMPLER_CONTROLS
  self.assertEqual(sum(x!=y for x,y in zip(a[2],b[2])),1)
  self.assertEqual(sum(x!=y for x,y in zip(a[3],b[3])),1)
  for case,n,d in ((a,11,47),(b,12,2)):
   raw=m.pack(dict(decisoes=case[3],justificativa="A fonte informa o dado municipal",minimo=n,deficit=d))
   self.assertEqual(m.grade(case,raw),dict(correct_concepts=4,minimum_correct=True,deficit_correct=True,justification_reviewed=False))
  for oldcase in m.EXAMPLES+m.HOLDOUT+m.TEMPLATE_CONTROLS:
   with self.assertRaises(ValueError):m.sampler_input(oldcase,"q3",m.SAMPLER_VARIANTS[0])
 def test_sampler(self):
  c=m.SAMPLER_CONTROLS[0];a,b=[m.sampler_input(c,"q3",v) for v in m.SAMPLER_VARIANTS]
  self.assertEqual(a[0],b[0]);self.assertTrue(a[0].endswith(m.NONTHINK))
  self.assertEqual([i for i,(x,y) in enumerate(zip(a[1],b[1])) if x!=y],[a[1].index("--seed")+1])
  for x,y in [("--temp","0.7"),("--top-p","0.8"),("--top-k","20"),("--min-p","0")]:self.assertEqual(a[1][a[1].index(x)+1],y)
  self.assertEqual(m.DIAGNOSTIC_ARGS[m.DIAGNOSTIC_ARGS.index("--temp")+1],"0")
  with self.assertRaises(ValueError):m.sampler_input(c,"q25",m.SAMPLER_VARIANTS[0])
 def test_gate(self):
  v=m.SAMPLER_VARIANTS[0]
  def row(i,c,num):
   return dict(case=i,variant=v,prompt_token_verified=True,prompt_token_sha256=str(i),stdout_sha256=str(i),valid_json_contract=True,correct_concepts=c,minimum_correct=num,deficit_correct=num)
  a,b=row(1,3,True),row(2,3,False)
  self.assertTrue(m.development_gate([a,b],v)["development_gate_pass"])
  self.assertFalse(m.development_gate([a,dict(b,valid_json_contract=False)],v)["development_gate_pass"])
  self.assertFalse(m.development_gate([a,dict(b,correct_concepts=2)],v)["development_gate_pass"])
  self.assertFalse(m.development_gate([a,dict(b,stdout_sha256=a["stdout_sha256"])],v)["development_gate_pass"])
  self.assertFalse(m.development_gate([dict(a,minimum_correct=False),b],v)["development_gate_pass"])
  self.assertFalse(m.development_gate([a,b],v)["holdout_evaluated"])

if __name__=='__main__':
 unittest.main()
