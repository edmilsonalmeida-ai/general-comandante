#!/usr/bin/env python3
"""Portoes anti-falso PASS: verifica pergunta central e impedimentos."""
import json, unittest
from agent_question_gates import evaluate
META={"project":"PRJNA643853","experiment_count":9,"run_count":9,"fastq_file_count":18}
class GateTests(unittest.TestCase):
 def test_empty_never_passes(self):
  a=evaluate({}, {})
  self.assertEqual(a["questions"][0]["status"],"BLOCKED")
  self.assertFalse(a["all_data_read"])
  self.assertFalse(a["ancestral_causal_event_identified"])
 def test_metadata_only_not_fully_read(self):
  a=evaluate(META,{})
  self.assertEqual(a["questions"][0]["status"],"MANIFEST_COMPLETE_RAW_PENDING")
  self.assertFalse(a["all_data_read"])
 def test_partial_17_never_passes(self):
  f={str(i):{"verified":True,"bytes":1,"reads":1} for i in range(17)}
  audit={"project":"PRJNA643853","run_count":9,"expected_files":18,"completed":True,"files":f}
  self.assertFalse(evaluate(META,audit)["all_data_read"])
 def test_eighteen_valid_only_p1(self):
  f={str(i):{"verified":True,"bytes":1,"reads":1} for i in range(18)}
  audit={"project":"PRJNA643853","run_count":9,"expected_files":18,"completed":True,"files":f}
  a=evaluate(META,audit)
  self.assertTrue(a["all_data_read"])
  self.assertEqual(a["questions"][0]["status"],"PASS")
  self.assertTrue(all(q["status"]!="PASS" for q in a["questions"][1:]))
  self.assertFalse(a["ancestral_causal_event_identified"])
 def test_false_verified_blocked(self):
  f={str(i):{"verified":True,"bytes":1,"reads":1} for i in range(18)}
  f["4"]["verified"]=False
  audit={"project":"PRJNA643853","run_count":9,"expected_files":18,"completed":True,"files":f}
  self.assertFalse(evaluate(META,audit)["all_data_read"])
 def test_no_sampling_and_question_trace(self):
  a=evaluate(META,{})
  self.assertFalse(a["public_fastq_sampled"])
  self.assertEqual([q["test_question"] for q in a["questions"]],["P1","P2","P3","P4","P5","P6"])
  self.assertIn("dentes caninos",a["question_central"])
if __name__=="__main__":unittest.main(verbosity=2)
