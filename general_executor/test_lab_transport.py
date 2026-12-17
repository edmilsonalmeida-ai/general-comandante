import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from general_executor.lab_transport import canonical, sign, make_server
from general_executor.local_mailbox import Mailbox

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.box = Mailbox(Path(self.tmp.name) / "lab.db")
        self.key = b"x" * 32
        self.server = make_server(self.box, self.key)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.request = {"id":"GENERAL-LOCAL-L4-001","origin":"general","operation":"synthetic_roundtrip","scope":"LAB"}
    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def call(self, action, payload, key=None, expires=None):
        envelope = {"version":1,"action":action,"expires":int(time.time())+30 if expires is None else expires,"payload":payload}
        req = Request("http://127.0.0.1:%d/v1/mission" % self.server.server_port,
                      data=canonical(envelope), headers={"X-General-Signature":sign(self.key if key is None else key,envelope)})
        with urlopen(req, timeout=5) as response:
            return json.load(response)
    def rejects(self, code, *args, **kwargs):
        with self.assertRaises(HTTPError) as error:
            self.call(*args, **kwargs)
        self.assertEqual(error.exception.code, code)
    def test_real_http_roundtrip(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        result = self.call("submit", self.request)
        self.assertEqual(result["state"], "PENDING_APPROVAL")
        self.assertIsNone(self.box.step())
        self.box.approve(self.request["id"], result["request_sha256"])
        restored = Mailbox(self.box.path)
        receipt = restored.step()
        self.assertEqual(self.call("status",self.request["id"])["status"]["receipt"],receipt)
        self.assertEqual(receipt["provider_calls"],0)
        self.assertEqual(self.call("submit", self.request)["state"],"COMPLETED")
        self.assertIsNone(restored.step())
    def test_wrong_key_and_expiry(self):
        self.rejects(403,"submit",self.request,key=b"y"*32)
        self.rejects(403,"submit",self.request,expires=int(time.time())-1)
        self.rejects(403,"submit",self.request,expires=int(time.time())+600)
        self.assertIsNone(self.box.status(self.request["id"]))
    def test_remote_approval_and_scope_denied(self):
        self.rejects(400,"approve",self.request)
        self.rejects(400,"submit",dict(self.request,origin="coordia"))
        self.rejects(400,"submit",dict(self.request,command="whoami"))
        self.rejects(400,"status","other")
        self.assertIsNone(self.box.step())
    def test_status_requires_auth(self):
        self.call("submit",self.request)
        self.rejects(403,"status",self.request["id"],key=b"y"*32)

if __name__ == "__main__":
    unittest.main()
