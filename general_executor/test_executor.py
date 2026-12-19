import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest

from general_executor.budget import Budget
from general_executor.executor import Blocked, Reply, run
from general_executor.status import status


class Fixture:
    label = "fixture"

    def __init__(self, model, *, fail=False, started=None, release=None):
        self.model, self.fail = model, fail
        self.calls = []
        self.started, self.release = started, release

    def reserve_ceiling(self, output_cap):
        return 50

    def call(self, system, prompt, output_cap):
        context = json.loads(prompt)
        role = system.split("Seu papel é ")[1].split(".")[0]
        self.calls.append(role)
        if self.started:
            self.started.set()
            self.release.wait(2)
        if self.fail:
            raise TimeoutError("offline fixture failure")
        seen = ",".join(item["papel"] for item in context["historico"])
        return Reply(f"fixture-{role}", self.model, f"{role} viu: {seen}", 0, 0)

    def charge(self, reply, output_cap):
        return 0


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "shared.db"
        Budget(self.path).db.close()
        self.models = {"openai": Fixture("fixture-gpt"), "deepseek": Fixture("fixture-ds")}

    def test_five_reciprocal_stages_with_readback_and_no_duplicate_dispatch(self):
        result = run(self.path, self.models, mode="offline")
        sequence = ["norma", "jurisprudencia", "calculo", "contestacao", "sintese"]
        transcript = result["receipts"]
        self.assertEqual([x["role"] for x in transcript], sequence)
        for i, entry in enumerate(transcript):
            self.assertEqual(entry["accepted_context"], sequence[:i])
            self.assertEqual(entry["reply"]["text"], f"{sequence[i]} viu: " + ",".join(sequence[:i]))
        self.assertFalse(result["homologated"])
        self.assertEqual(result, run(self.path, self.models, mode="offline"))
        self.assertEqual(self.models["openai"].calls, sequence[::2])
        self.assertEqual(self.models["deepseek"].calls, sequence[1::2])
        self.assertEqual(status(self.path)["spent_micro_usd"], 0)

    def test_does_not_create_new_ledger(self):
        missing = self.path.with_name("not_provisioned.db")
        with self.assertRaises(sqlite3.OperationalError):
            run(missing, self.models, mode="offline")
        self.assertFalse(missing.exists())

    def test_timeout_keeps_reservation_and_blocks_blind_retry(self):
        self.models["deepseek"].fail = True
        with self.assertRaises(TimeoutError):
            run(self.path, self.models, mode="offline")
        self.assertEqual(status(self.path)["reserved_micro_usd"], 50)
        with self.assertRaisesRegex(Blocked, "[Nn]ão será repetida"):
            run(self.path, self.models, mode="offline")
        self.assertEqual(self.models["openai"].calls, ["norma"])
        self.assertEqual(self.models["deepseek"].calls, ["jurisprudencia"])

    def test_concurrent_run_does_not_dispatch_same_stage(self):
        started, release = Event(), Event()
        self.models["openai"].started, self.models["openai"].release = started, release
        outcomes = []
        t = Thread(target=lambda: outcomes.append(run(self.path, self.models, mode="offline")))
        t.start()
        try:
            self.assertTrue(started.wait(2))
            with self.assertRaisesRegex(Blocked, "[Nn]ão será repetida"):
                run(self.path, self.models, mode="offline")
        finally:
            release.set()
            t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(len(self.models["openai"].calls), 3)

    def test_aggregate_cap_is_read_before_request(self):
        budget = Budget(self.path)
        budget.reserve("previous", 1_999_975)
        budget.settle("previous", 1_999_975, "offline-test-receipt")
        budget.db.close()
        with self.assertRaisesRegex(Blocked, "Saldo insuficiente"):
            run(self.path, self.models, mode="offline")
        self.assertEqual(self.models["openai"].calls, [])

    def test_uncertain_reservation_from_other_work_blocks_dispatch(self):
        budget = Budget(self.path)
        budget.reserve("another-mission-pending", 500)
        budget.db.close()
        with self.assertRaisesRegex(Blocked, "não conciliadas"):
            run(self.path, self.models, mode="offline")
        self.assertEqual(self.models["openai"].calls, [])

    def test_changed_model_cannot_reuse_transcript(self):
        run(self.path, self.models, mode="offline")
        self.models["openai"].model = "different-model"
        with self.assertRaisesRegex(Blocked, "diverge"):
            run(self.path, self.models, mode="offline")

    def test_fixtures_cannot_run_in_live_mode(self):
        with self.assertRaisesRegex(Blocked, "Não misture"):
            run(self.path, self.models, mode="live")


if __name__ == "__main__":
    unittest.main()
