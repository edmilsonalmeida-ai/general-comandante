import tempfile
import unittest
from pathlib import Path

from core.colony_registry import ColonyRegistry
from general_executor.research44 import CAPABILITY, SOURCE, Firecrawl, ResearchJournal

INVENTORY = Path(__file__).resolve().parents[1] / "docs/missoes/role_inventory35.json"


class Research44Tests(unittest.TestCase):
    def setUp(self):
        import json
        role = json.loads(INVENTORY.read_text(encoding="utf-8"))["roles"][0]["role"]
        self.registry = ColonyRegistry({"version": "lab-44", "agents": [
            {"agent_id": "agent-a", "role": role, "status": "BOUND",
             "runtime_binding": "runtime-a", "memory_ref": "private-a",
             "capabilities": [CAPABILITY]}]}, inventory_path=INVENTORY)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "lab.sqlite"
        self.calls = []
        self.request = dict(task="task-1", actor="agent-a", executor="runtime-a",
                            source=SOURCE, operation="public_scrape", credit_limit=1)

    def adapter(self, source):
        self.calls.append(source)
        return {"success": True, "data": {"markdown": "synthetic public result",
            "metadata": {"statusCode": 200, "sourceURL": source,
                         "creditsUsed": 1, "scrapeId": "fixture-1"}}}

    def journal(self, adapter=None, budget=1):
        return ResearchJournal(self.path, registry=self.registry,
                               manifest_digest=self.registry.digest,
                               authorize=lambda session, **kw: session == "fixture-authorized",
                               adapter=self.adapter if adapter is None else adapter,
                               credit_budget=budget)

    def execute(self, request=None, journal=None):
        return (journal or self.journal()).execute("fixture-authorized", request or self.request)

    def test_persisted_replay_no_second_call(self):
        first = self.execute()
        self.assertEqual(first, self.execute())
        self.assertEqual(self.calls, [SOURCE])
        self.assertEqual(first["credits"], 1)

    def test_unauthorized_session(self):
        with self.assertRaises(PermissionError):
            self.journal().execute("invalid", self.request)
        self.assertFalse(self.calls)

    def test_wrong_executor(self):
        with self.assertRaises(PermissionError):
            self.execute({**self.request, "executor": "other"})
        self.assertFalse(self.calls)

    def test_unapproved_source(self):
        with self.assertRaises(PermissionError):
            self.execute({**self.request, "source": "https://example.com"})
        self.assertFalse(self.calls)

    def test_budget_exhausted(self):
        self.execute()
        with self.assertRaises(PermissionError):
            self.execute({**self.request, "task": "task-2"})
        self.assertEqual(len(self.calls), 1)

    def test_uncertain_outcome_never_retried(self):
        def failed(source):
            self.calls.append(source)
            raise TimeoutError()
        with self.assertRaises(RuntimeError):
            self.execute(journal=self.journal(failed))
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_unknown_cost_never_retried(self):
        def unknown(source):
            result = self.adapter(source)
            del result["data"]["metadata"]["creditsUsed"]
            return result
        with self.assertRaises(RuntimeError):
            self.execute(journal=self.journal(unknown))
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_budget_cannot_silently_change(self):
        self.journal()
        with self.assertRaises(PermissionError):
            self.journal(budget=2)

    def test_live_gate(self):
        with self.assertRaises(PermissionError):
            Firecrawl({})
        with self.assertRaises(PermissionError):
            Firecrawl({"GENERAL44_FIRECRAWL_API_KEY": "fixture"})
        adapter = Firecrawl({"GENERAL44_FIRECRAWL_API_KEY": "fixture",
                             "GENERAL44_LIVE_ALLOWED": "yes"})
        with self.assertRaises(PermissionError):
            adapter("https://example.com")


if __name__ == "__main__":
    unittest.main()
