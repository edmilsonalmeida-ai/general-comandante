import unittest
from general_executor.shared_request import prepare,validate

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.req={"id":"GENERAL-LOCAL-L4-001","origin":"general","operation":"synthetic_roundtrip","scope":"LAB"}
    def test_pending(self):
        self.assertEqual(prepare(self.req)["status"],"PENDING_APPROVAL")
        self.assertEqual(prepare(self.req)["provider_calls"],0)
    def test_digest(self):
        self.assertEqual(validate(self.req),validate(dict(reversed(list(self.req.items())))))
    def test_reject(self):
        for change in ({"command":"whoami"},{"scope":"REAL"},{"operation":"deepseek"},{"origin":"coordia"},{"id":"../x"}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate(dict(self.req,**change))
