from contextlib import closing, redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from general_executor.__main__ import main
from general_executor.audit import AuditError, audit
from general_executor.budget import Budget
from general_executor.executor import CAP_MICRO_USD, Reply, run
from general_executor.providers import ChatAdapter, PRICES


class Stub:
    # Injected only in tests. Never calls either provider.
    label = "provider"

    def __init__(self, provider):
        self.price = PRICES[provider]
        self.model = self.price.model
        self.n = 0

    def reserve_ceiling(self, lim):
        return self.price.cost(self.price.max_input, lim)

    def call(self, system, prompt, lim):
        self.n += 1
        return Reply(f"local-test-id-{self.n}", self.model, "Caso Ipê Azul.", 45, 12)

    def charge(self, reply, lim):
        return self.price.cost(reply.input_tokens, reply.output_tokens)


class ReceiptAuditTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.db"
        with closing(Budget(self.path).db):
            self.adapters = {p: Stub(p) for p in PRICES}

    def report(self):
        return run(self.path, self.adapters, mode="live")

    def test_structure_and_global_ledger_pass_but_never_homologate(self):
        report = self.report()
        with closing(Budget(self.path).db) as db:
            db.execute("INSERT INTO calls VALUES(?,?,?,?)",
                       ("prior-verified-bill", 10, 9, "prior-provider-record"))
        v = audit(report, self.path)
        self.assertEqual(v["turns"], 5)
        self.assertEqual(v["total_accounted_upper_bound_micro_usd"],
                         v["run_upper_bound_micro_usd"] + 9)
        self.assertTrue(v["provider_provenance_and_content_review_required"])
        self.assertFalse(v["homologated"])

    def test_offline_and_homologated_claims_are_rejected(self):
        report = self.report()
        for key, value in (("mode", "offline"), ("homologated", True), ("complete", False)):
            changed = deepcopy(report)
            changed[key] = value
            with self.subTest(key=key), self.assertRaises(AuditError):
                audit(changed, self.path)

    def test_duplicate_receipt_and_explicit_fixture_rejected(self):
        report = self.report()
        for ident in ("fixture-gpt", report["receipts"][0]["reply"]["identifier"]):
            changed = deepcopy(report)
            changed["receipts"][2]["reply"]["identifier"] = ident
            with self.subTest(ident=ident), self.assertRaisesRegex(AuditError, "reutilizado"):
                audit(changed, self.path)

    def test_tampered_context_and_charge_are_rejected(self):
        report = self.report()
        for field, value in (("accepted_context", []), ("cost_micro_usd", 0), ("request_sha256", "x")):
            changed = deepcopy(report)
            changed["receipts"][1][field] = value
            with self.subTest(field=field), self.assertRaises(AuditError):
                audit(changed, self.path)

    def test_report_does_not_substitute_for_a_missing_ledger_row(self):
        report = self.report()
        with closing(Budget(self.path).db) as db:
            db.execute("DELETE FROM calls WHERE id LIKE ?", ("%:sintese",))
        with self.assertRaisesRegex(AuditError, "divergente ou ausente"):
            audit(report, self.path)

    def test_outstanding_reservation_blocks_homologation(self):
        report = self.report()
        b = Budget(self.path)
        with closing(b.db):
            b.reserve("pending-provider-reconciliation", 25)
        with self.assertRaisesRegex(AuditError, "reserva aberta"):
            audit(report, self.path)

    def test_does_not_create_a_new_ledger_and_never_reads_network(self):
        report = self.report()
        missing = self.path.with_name("missing.db")
        with self.assertRaises(AuditError):
            audit(report, missing)
        self.assertFalse(missing.exists())

    def test_no_go_is_an_error_in_preflight_but_no_io_with_providers(self):
        b = Budget(self.path)
        with closing(b.db):
            b.reserve("older-charge", CAP_MICRO_USD - 1)
            b.settle("older-charge", CAP_MICRO_USD - 1, "older-reconciled-receipt")
        env = {"GENERAL_LEDGER_RECONCILED": "1", "GENERAL_SHARED_LEDGER": str(self.path),
               "OPENAI_API_KEY": "stub-not-a-key", "DEEPSEEK_API_KEY": "stub-not-a-key"}
        def build(provider, key):
            return ChatAdapter(provider, key, checked_on=date(2026, 12, 9))
        with patch.dict(os.environ, env), patch("sys.argv", ["general_executor", "--preflight"]), \
             patch("general_executor.__main__.ChatAdapter", side_effect=build), \
             patch.object(ChatAdapter, "call", side_effect=AssertionError("no I/O allowed")), \
             redirect_stdout(StringIO()) as output:
            self.assertEqual(main(), 2)
        result = json.loads(output.getvalue())
        self.assertEqual(result["network_calls"], 0)
        self.assertFalse(result["fresh_run_ceiling_fits"])
