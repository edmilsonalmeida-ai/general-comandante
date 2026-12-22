"""Real OS process restart drills with a synthetic external effect (no provider calls)."""
import json
import multiprocessing as mp
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.colony_registry import ColonyRegistry
from general_executor.research44 import CAPABILITY, SOURCE, ResearchJournal

INVENTORY = Path(__file__).resolve().parents[1] / "docs/missoes/role_inventory35.json"
REQUEST = dict(task="restart-1", actor="agent-a", executor="runtime-a",
               source=SOURCE, operation="public_scrape", credit_limit=1)


def journal(root, *, crash=False):
    role = json.loads(INVENTORY.read_text(encoding="utf-8"))["roles"][0]["role"]
    registry = ColonyRegistry({"version": "lab-restart-44", "agents": [
        {"agent_id": "agent-a", "role": role, "status": "BOUND",
         "runtime_binding": "runtime-a", "memory_ref": "private-a",
         "capabilities": [CAPABILITY]}]}, inventory_path=INVENTORY)

    def adapter(source):
        # Durable stand-in for an external effect; deliberately not a live provider.
        with open(Path(root) / "effects", "a", encoding="ascii") as stream:
            stream.write("one effect\n")
            stream.flush()
            os.fsync(stream.fileno())
        if crash:
            os._exit(23)
        return {"success": True, "data": {"markdown": "synthetic public result",
            "metadata": {"statusCode": 200, "sourceURL": source,
                         "creditsUsed": 1, "scrapeId": "fixture-1"}}}

    return ResearchJournal(Path(root) / "journal.sqlite", registry=registry,
                           manifest_digest=registry.digest,
                           authorize=lambda session, **kw: session == "fixture-authorized",
                           adapter=adapter, credit_budget=1)


def child(root, crash):
    journal(root, crash=crash).execute("fixture-authorized", REQUEST)


class RestartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name

    def run_child(self, crash):
        proc = mp.get_context("spawn").Process(target=child, args=(self.root, crash))
        proc.start()
        try:
            proc.join(15)
            self.assertEqual(proc.exitcode, 23 if crash else 0)
        finally:
            if proc.is_alive():
                proc.terminate()
                proc.join(5)
            proc.close()

    def assert_one_effect(self):
        self.assertEqual((Path(self.root) / "effects").read_text(), "one effect\n")

    def test_new_process_recovers_completed_result(self):
        self.run_child(False)
        j = journal(self.root)
        recovered = j.recover("fixture-authorized", REQUEST)
        self.assertEqual(recovered["result"]["markdown"], "synthetic public result")
        self.assertEqual(recovered["receipt"], j.execute("fixture-authorized", REQUEST))
        self.assert_one_effect()

    def test_crash_after_external_effect_never_retries(self):
        self.run_child(True)
        j = journal(self.root)
        with self.assertRaises(RuntimeError):
            j.execute("fixture-authorized", REQUEST)
        with self.assertRaises(RuntimeError):
            j.recover("fixture-authorized", REQUEST)
        with self.assertRaises(PermissionError):
            j.execute("fixture-authorized", {**REQUEST, "task": "other"})
        self.assert_one_effect()

    def test_recover_denies_wrong_session_or_actor(self):
        self.run_child(False)
        j = journal(self.root)
        with self.assertRaises(PermissionError):
            j.recover("invalid", REQUEST)
        with self.assertRaises(PermissionError):
            j.recover("fixture-authorized", {**REQUEST, "executor": "other"})
        self.assert_one_effect()

    def test_corruption_is_detected_without_external_effect(self):
        self.run_child(False)
        with sqlite3.connect(Path(self.root) / "journal.sqlite") as db:
            db.execute("UPDATE research44_jobs SET result=?", (json.dumps(
                {"source": SOURCE, "markdown": "tampered"}),))
        j = journal(self.root)
        with self.assertRaises(RuntimeError):
            j.recover("fixture-authorized", REQUEST)
        with self.assertRaises(RuntimeError):
            j.execute("fixture-authorized", REQUEST)
        self.assert_one_effect()
