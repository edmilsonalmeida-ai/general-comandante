import json
import subprocess
import unittest
from unittest.mock import Mock
from general_executor.postgres_actions_preflight import EXPECTED, probe

SRC = {"GENERAL_NEON_PREFLIGHT_ALLOWED":"yes","GENERAL_PGHOST":"ep-demo.eu-central-1.aws.neon.tech",
       "GENERAL_PGPASSWORD":"fixture-only","PGSERVICE":"ignored","PGHOSTADDR":"127.0.0.1",
       "DEEPSEEK_API_KEY":"not passed"}

class PreflightTests(unittest.TestCase):
    def test_transport_contract(self):
        run = Mock(return_value=subprocess.CompletedProcess([],0,json.dumps(EXPECTED),""))
        self.assertEqual(probe(SRC,run)["event"],"GENERAL_ACTIONS_NEON_READONLY")
        env = run.call_args.kwargs["env"]
        self.assertEqual((env["PGSSLMODE"],env["PGUSER"],env["PGDATABASE"]),
                         ("verify-full","general_ci_probe","general_lab"))
        self.assertNotIn("PGSERVICE",env)
        self.assertNotIn("PGHOSTADDR",env)
        self.assertNotIn("DEEPSEEK_API_KEY",env)
        self.assertNotIn("fixture-only"," ".join(run.call_args.args[0]))

    def test_no_approval_no_call(self):
        run = Mock()
        with self.assertRaisesRegex(ValueError,"APPROVAL_MISSING"):
            probe({**SRC,"GENERAL_NEON_PREFLIGHT_ALLOWED":"no"},run)
        run.assert_not_called()

    def test_host_or_missing_configuration_rejected(self):
        for host in ("127.0.0.1","ep-x.neon.tech.fake.test","neon.tech","postgresql://ep-x.us.neon.tech",""):
            run = Mock()
            with self.assertRaisesRegex(ValueError,"CONFIGURATION_MISSING_OR_INVALID"):
                probe({**SRC,"GENERAL_PGHOST":host},run)
            run.assert_not_called()

    def test_supplier_error_is_redacted(self):
        run = Mock(return_value=subprocess.CompletedProcess([],2,"","fixture-only raw detail"))
        with self.assertRaisesRegex(ValueError,"^GENERAL_LAB_CONNECTION_OR_QUERY_FAILED$"):
            probe(SRC,run)

    def test_result_types_and_database_exact(self):
        for payload in ({**EXPECTED,"database":"other"},{**EXPECTED,"provider_calls":False},
                        {**EXPECTED,"cost_microusd":0.0},{**EXPECTED,"read_only":1}):
            run = Mock(return_value=subprocess.CompletedProcess([],0,json.dumps(payload),""))
            with self.assertRaisesRegex(ValueError,"UNEXPECTED_RECEIPT"):
                probe(SRC,run)

if __name__ == "__main__":
    unittest.main()
