import unittest
from contract import request, check_receipt, _digest


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.job = request("g26-canary-1", "d3_canary")
        self.receipt = {"id": self.job["id"], "request_digest": self.job["request_digest"],
                        "fence": 1, "result": "synthetic_readback_ok"}
        self.status = {"state": "complete", "fence": 1, "receipt_digest": _digest(self.receipt)}

    def test_content_match(self):
        self.assertEqual(check_receipt(self.job, self.receipt, self.status), "CONTENT_MATCH_ONLY")

    def test_second_case(self):
        other = request("g26-canary-2", "independent_canary")
        self.assertNotEqual(other["request_digest"], self.job["request_digest"])
        receipt = dict(self.receipt, id=other["id"], request_digest=other["request_digest"])
        self.assertEqual(check_receipt(other, receipt, dict(self.status, receipt_digest=_digest(receipt))),
                         "CONTENT_MATCH_ONLY")

    def test_stable_digest(self):
        self.assertEqual(request(self.job["id"], self.job["case"]), self.job)

    def test_invalid_id(self):
        for bad in (None, "g26-a\n", "../file", "g26-" + "x" * 81):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                request(bad, "d3_canary")

    def test_invalid_case(self):
        for bad in (None, [], "shell", "arbitrary"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                request("g26-a", bad)

    def test_forged_request(self):
        with self.assertRaisesRegex(ValueError, "INVALID_REQUEST"):
            check_receipt(dict(self.job, operation="shell"), self.receipt, self.status)

    def test_cross_case_receipt(self):
        with self.assertRaisesRegex(ValueError, "REQUEST_MISMATCH"):
            check_receipt(request(self.job["id"], "independent_canary"), self.receipt, self.status)

    def test_stale_or_boolean_fence(self):
        for bad in (0, 2, True, "1", -1, 2**63):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "FENCE_MISMATCH"):
                check_receipt(self.job, dict(self.receipt, fence=bad), self.status)

    def test_incomplete_queue(self):
        for state in ("queued", "leased", "dispatched", "uncertain"):
            with self.subTest(state=state), self.assertRaisesRegex(ValueError, "NOT_COMPLETE"):
                check_receipt(self.job, self.receipt, dict(self.status, state=state))

    def test_bad_digest(self):
        with self.assertRaisesRegex(ValueError, "RECEIPT_MISMATCH"):
            check_receipt(self.job, self.receipt, dict(self.status, receipt_digest="0" * 64))

    def test_extra_payload(self):
        with self.assertRaisesRegex(ValueError, "INVALID_RECEIPT"):
            check_receipt(self.job, dict(self.receipt, command="anything"), self.status)


if __name__ == "__main__":
    unittest.main()
