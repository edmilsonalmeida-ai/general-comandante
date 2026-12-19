import hashlib
import json
import subprocess
import unittest
from unittest.mock import Mock,patch
from general_executor import postgres_queue_drill as d

JOB="g26-drill-12345-1"
SOURCE={"GENERAL_NEON_DRILL_ALLOWED":"yes","GENERAL_PGHOST":"ep-example.us-east-1.aws.neon.tech",
        "GENERAL_DRILL_PGPASSWORD":"test-secret","DEEPSEEK_API_KEY":"not forwarded",
        "PGSERVICE":"not forwarded"}
GOOD={"outcome":"completed_b","state":"complete","worker":"lab-drill-b","fence":2,"effects":1,
      "receipt":hashlib.sha256((JOB+":synthetic-effect:v1").encode()).hexdigest(),
      "receipt_matches_effect":True,"provider_calls":0,"cost_microusd":0,"job":JOB}

class DrillTest(unittest.TestCase):
    def test_only_lab_approved_tls_minimum_environment(self):
        env=d.make_env(SOURCE)
        self.assertEqual((env["PGUSER"],env["PGSSLMODE"]),("general_ci_drill","verify-full"))
        self.assertNotIn("DEEPSEEK_API_KEY",env)
        self.assertNotIn("PGSERVICE",env)
        for changed in ({"GENERAL_PGHOST":"127.0.0.1"},{"GENERAL_NEON_DRILL_ALLOWED":"no"}):
            with self.assertRaises(ValueError): d.make_env({**SOURCE,**changed})

    def test_transport_does_not_leak_supplier_error_or_secret(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],1,"","test-secret raw"))
        with self.assertRaisesRegex(ValueError,"^GENERAL_DRILL_TRANSPORT_FAILED$"):
            d.perform(JOB,"inspect",d.make_env(SOURCE),runner)
        self.assertNotIn("test-secret"," ".join(runner.call_args.args[0]))

    def test_sql_input_is_bounded_before_transport(self):
        runner=Mock()
        for j,s in [("g26-other","inspect"),(JOB,"delete"),(JOB+"'","inspect")]:
            with self.assertRaisesRegex(ValueError,"INPUT_INVALID"):
                d.perform(j,s,d.make_env(SOURCE),runner)
        runner.assert_not_called()

    def test_prohibit_nonzero_or_nonint_cost_and_calls(self):
        for bad in ({**GOOD,"provider_calls":1},{**GOOD,"cost_microusd":False}):
            r=Mock(return_value=subprocess.CompletedProcess([],0,json.dumps(bad),""))
            with self.assertRaisesRegex(ValueError,"CONTRACT_INVALID"):
                d.perform(JOB,"inspect",d.make_env(SOURCE),r)

    def test_restart_completes_then_proves_repeat_no_effect(self):
        rs=[{"outcome":"reclaimed_b"},GOOD,{**GOOD,"outcome":"replayed"},{**GOOD,"outcome":"inspected"}]
        with patch.object(d,"perform",side_effect=rs) as f,patch.object(d,"evidence") as e:
            d.follow(JOB,d.make_env(SOURCE))
            self.assertEqual([x.args[1] for x in f.call_args_list],["claim_b","complete_b","complete_b","inspect"])
            self.assertEqual(e.call_args.args[0],"GENERAL_DRILL_RECOVERED")

    def test_check_refuses_duplicate_or_changed_receipt(self):
        for bad in ({**GOOD,"effects":2},{**GOOD,"receipt":"0"*64},{**GOOD,"fence":1}):
            with self.assertRaisesRegex(ValueError,"EFFECT_INVARIANT"):
                d.check_complete(JOB,bad,("completed_b",))

if __name__=="__main__":
    unittest.main()
