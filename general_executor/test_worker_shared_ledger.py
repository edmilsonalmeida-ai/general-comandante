"""Cross-process restart gate for real mailbox + real SQLite ledger.

Only in-process fixtures stand in for model endpoints; no network or credentials.
Never point this suite at a real ledger.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from general_executor.budget import Budget
from general_executor.executor import Reply, run
from general_executor.local_mailbox import Mailbox
from general_executor.shared_request import validate
from general_executor.status import status
from general_executor.windows_worker import MODEL_OPERATION, model_once


class MeteredFixture:
    label = "fixture"

    def __init__(self, model, calls, stop, marker):
        self.model, self.calls, self.stop, self.marker = model, calls, stop, marker

    def reserve_ceiling(self, output_cap):
        return 50

    def call(self, system, prompt, output_cap):
        role = system.split("Seu papel é ")[1].split(".")[0]
        with self.calls.open("a", encoding="utf-8") as log:
            log.write(role + "\n")
        if self.stop == "reserved" and role == "jurisprudencia":
            self.marker.touch()
            time.sleep(60)
        return Reply("fixture-" + role, self.model, "Resposta sintética: " + role, 0, 0)

    def charge(self, reply, output_cap):
        return 10


def advance(state, stop):
    ledger = state / "shared.sqlite3"
    marker = state / "checkpoint.ready"
    models = {
        name: MeteredFixture("fixture-" + name, state / "dispatch.log", stop, marker)
        for name in ("openai", "deepseek")
    }

    def adapter(ident, digest):
        result = run(ledger, models, mode="offline")
        if stop == "settled":
            marker.touch()
            time.sleep(60)
        return {"result": "FIXTURE_ONLY", "stages": len(result["receipts"])}

    return model_once(Mailbox(state / "mailbox.sqlite3"), adapter)


class SharedLedgerRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.ledger = self.state / "shared.sqlite3"
        self.box = Mailbox(self.state / "mailbox.sqlite3")
        self.req = {"id": "GENERAL-LOCAL-L4-709", "operation": MODEL_OPERATION,
                    "origin": "general", "scope": "LAB"}
        self.digest = validate(self.req)
        self.box.submit(self.req)
        self.box.approve(self.req["id"], self.digest)
        Budget(self.ledger).db.close()

    def worker(self, stage):
        return subprocess.Popen([sys.executable, "-B", "-m",
                                 "general_executor.test_worker_shared_ledger",
                                 "--worker", stage, str(self.state)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def kill_at(self, stage):
        p = self.worker(stage)
        try:
            ready = self.state / "checkpoint.ready"
            end = time.monotonic() + 10
            while not ready.exists() and p.poll() is None and time.monotonic() < end:
                time.sleep(0.03)
            self.assertTrue(ready.exists(), "worker did not reach the committed checkpoint")
            self.assertEqual(self.box.status(self.req["id"])["state"], "RUNNING")
        finally:
            p.kill()
            p.communicate(timeout=5)

    def resume_fresh_process(self):
        p = self.worker("resume")
        try:
            output, errors = p.communicate(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate(timeout=5)
        self.assertEqual(p.returncode, 0, errors)
        return json.loads(output)

    def dispatches(self):
        return (self.state / "dispatch.log").read_text(encoding="utf-8").splitlines()

    def test_completed_model_receipts_survive_death_until_mailbox_commit(self):
        self.kill_at("settled")
        expected = ["norma", "jurisprudencia", "calculo", "contestacao", "sintese"]
        self.assertEqual(self.dispatches(), expected)
        self.assertEqual(status(self.ledger)["spent_micro_usd"], 50)
        self.assertEqual(status(self.ledger)["reserved_micro_usd"], 0)
        result = self.resume_fresh_process()
        self.assertEqual(result["stages"], 5)
        self.assertEqual(result["request_sha256"], self.digest)
        self.assertEqual(self.box.status(self.req["id"])["receipt"], result)
        self.assertEqual(self.box.submit(self.req), "COMPLETED")
        self.assertIsNone(self.resume_fresh_process())
        self.assertEqual(self.dispatches(), expected)
        self.assertEqual(status(self.ledger)["spent_micro_usd"], 50)

    def test_uncertain_dispatch_survives_death_fail_closed_without_retry(self):
        self.kill_at("reserved")
        expected = ["norma", "jurisprudencia"]
        self.assertEqual(self.dispatches(), expected)
        self.assertEqual(status(self.ledger)["spent_micro_usd"], 10)
        self.assertEqual(status(self.ledger)["reserved_micro_usd"], 50)
        result = self.resume_fresh_process()
        self.assertTrue(result["no_automatic_retry"])
        self.assertEqual(self.box.status(self.req["id"])["state"], "NEEDS_RECONCILIATION")
        self.assertIsNone(self.resume_fresh_process())
        self.assertEqual(self.dispatches(), expected)
        self.assertEqual(status(self.ledger)["reserved_micro_usd"], 50)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        print(json.dumps(advance(Path(sys.argv[3]), sys.argv[2]), sort_keys=True), flush=True)
    else:
        unittest.main()
