import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from general_executor.local_mailbox import Mailbox
from general_executor.shared_request import validate
from general_executor.windows_worker import MODEL_OPERATION, WorkerBusy, model_once


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.box = Mailbox(Path(self.temp.name) / "mailbox.sqlite3")
        self.request = {"id": "GENERAL-LOCAL-L4-701", "operation": MODEL_OPERATION,
                        "origin": "general", "scope": "LAB"}
        self.digest = validate(self.request)
        self.box.submit(self.request)

    def approve(self):
        self.box.approve(self.request["id"], self.digest)

    def status(self):
        return self.box.status(self.request["id"])

    def test_unapproved_and_replayed_request_do_not_dispatch(self):
        dispatches = []
        def fake(ident, dig):
            dispatches.append((ident, dig))
            return {"result": "FIXTURE_ONLY"}
        self.assertIsNone(model_once(self.box, fake))
        self.assertIsNone(self.box.step())
        self.approve()
        self.assertIsNone(self.box.step())
        self.assertEqual(model_once(self.box, fake)["result"], "FIXTURE_ONLY")
        self.assertEqual(self.box.submit(self.request), "COMPLETED")
        self.assertIsNone(model_once(Mailbox(self.box.path), fake))
        self.assertEqual(dispatches, [(self.request["id"], self.digest)])

    def test_uncertain_call_never_retries(self):
        self.approve()
        def fail(*_):
            raise TimeoutError("not safe to print")
        result = model_once(self.box, fail)
        self.assertTrue(result["no_automatic_retry"])
        self.assertEqual(self.status()["state"], "NEEDS_RECONCILIATION")
        self.assertIsNone(model_once(self.box, self.fail))
        self.assertNotIn("not safe to print", json.dumps(result))

    def test_persisted_approval_cannot_be_retargeted(self):
        self.approve()
        another = dict(self.request, operation="synthetic_roundtrip")
        with self.assertRaises(ValueError):
            self.box.submit(another)
        self.assertIsNone(self.box.step())

    def test_worker_process_death_recovers_checkpoint_without_duplicate(self):
        self.approve()
        cp = Path(self.temp.name) / "provider-fixture.json"
        marker = Path(self.temp.name) / "worker-ready"
        code = """import json, sys, time
from pathlib import Path
from general_executor.local_mailbox import Mailbox
from general_executor.windows_worker import model_once
box, cp, marker = (Path(p) for p in sys.argv[1:])
def fake(ident, digest):
    cp.write_text(json.dumps({'id': ident, 'digest': digest, 'calls': 1}))
    marker.touch()
    time.sleep(60)
model_once(Mailbox(box), fake)
"""
        worker = subprocess.Popen([sys.executable, "-c", code, str(self.box.path), str(cp), str(marker)])
        try:
            deadline = time.monotonic() + 8
            while not marker.exists() and worker.poll() is None and time.monotonic() < deadline:
                time.sleep(0.03)
            self.assertTrue(marker.exists(), "worker did not reach committed checkpoint")
            self.assertEqual(self.status()["state"], "RUNNING")
            with self.assertRaises(WorkerBusy):
                model_once(self.box, self.fail)
        finally:
            worker.kill()
            worker.wait(timeout=5)
        def resume(ident, digest):
            v = json.loads(cp.read_text())
            self.assertEqual(v, {"id":ident,"digest":digest,"calls":1})
            return {"result":"FIXTURE_CHECKPOINT_REUSED"}
        result = model_once(Mailbox(self.box.path), resume)
        self.assertEqual(result["result"], "FIXTURE_CHECKPOINT_REUSED")
        self.assertEqual(self.status()["state"], "COMPLETED")
        self.assertIsNone(model_once(self.box, self.fail))
        self.assertEqual(json.loads(cp.read_text())["calls"], 1)


if __name__ == "__main__":
    unittest.main()
