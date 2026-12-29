import unittest
from contract import _digest, request
from mcp_candidate import PREPARE, VERIFY, call, catalog


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.job = request("g26-test", "independent_canary")
        self.receipt = {"id": self.job["id"], "request_digest": self.job["request_digest"],
                        "fence": 4, "result": "synthetic_readback_ok"}
        self.status = {"state": "complete", "fence": 4, "receipt_digest": _digest(self.receipt)}
        self.args = {"job": self.job, "receipt": self.receipt, "queue_status": self.status}

    def test_catalog_read_only(self):
        specs = catalog()
        self.assertEqual({s["name"] for s in specs}, {PREPARE, VERIFY})
        for s in specs:
            self.assertTrue(s["annotations"]["readOnlyHint"])
            self.assertFalse(s["inputSchema"]["additionalProperties"])

    def test_prepare_two_cases(self):
        for case in ("d3_canary", "independent_canary"):
            out = call(PREPARE, {"job_id": "g26-test", "case": case})
            self.assertTrue(out["ok"])
            self.assertEqual(out["data"], request("g26-test", case))
            self.assertFalse(out["dispatched"])

    def test_match_not_authenticated(self):
        out = call(VERIFY, self.args)
        self.assertEqual(out["data"], "CONTENT_MATCH_ONLY")
        for key in ("authenticated", "dispatched", "operational_go"):
            self.assertIs(out[key], False)

    def test_unknown_tool_denied(self):
        for name in ("submit", "powershell", "cancel", "status", None):
            self.assertFalse(call(name, {})["ok"])

    def test_extra_arguments_denied(self):
        self.assertFalse(call(PREPARE, {"job_id": "g26-test", "case": "d3_canary", "command": "x"})["ok"])

    def test_forged_receipt_denied(self):
        self.assertFalse(call(VERIFY, dict(self.args, receipt=dict(self.receipt, fence=5)))["ok"])

    def test_forged_digest_denied(self):
        self.assertFalse(call(VERIFY, dict(self.args, queue_status=dict(self.status, receipt_digest="0"*64)))["ok"])

    def test_invalid_input_and_limit(self):
        for args in (None, [], {"job_id": "x"*5000, "case": "d3_canary"}, {"x": float("nan")}):
            out = call(PREPARE, args)
            self.assertFalse(out["ok"])
            self.assertEqual(out["error"], "INVALID_REQUEST_OR_SNAPSHOT")

    def test_error_does_not_echo_input(self):
        out = call("bad", {"secret": "do-not-echo"})
        self.assertNotIn("do-not-echo", str(out))
        self.assertFalse(out["authenticated"])


if __name__ == "__main__":
    unittest.main()
