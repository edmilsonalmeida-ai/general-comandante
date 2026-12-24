"""Synthetic test records only; never invoke a model, network, or ledger."""
import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from general_executor import connectors_l4 as l4


def build_records(mode=l4.FIXTURE):
    # Deliberate unit-test placeholders. Provider-mode tests exercise only
    # the shape of a future export; these are not provider or billing receipts.
    rows, evidence = [], []
    run_id = "unit-test-run-" + mode
    models = ({"openai": ["unit-test-gpt"], "deepseek": ["unit-test-deepseek"]}
              if mode == l4.EXPORT else None)
    for i, (stage, provider, transport, _) in enumerate(l4.STAGES):
        request = l4.make_request(run_id, i, rows, mode=mode)
        response = {
            "stage": stage,
            "addresses": rows[-1]["turn_id"] if rows else None,
            "claims": [{"claim_id": c.id, "decision": c.expected, "source_ids": list(c.sources)}
                       for c in l4.CLAIMS],
            "challenge": ({"claim_id": "gazette_dedup", "kind": "dedup",
                           "question": "Fixture: e se o número da edição se repetir?"}
                          if stage in ("questionamento", "contestacao") else None),
        }
        live_shape = mode == l4.EXPORT
        model = models[provider][0] if live_shape else ("fixture-gpt" if provider == "openai" else "fixture-deepseek")
        cost = 20 if live_shape and transport == l4.PAID else 0
        r = dict(schema=l4.SCHEMA, case=l4.CASE, run_id=run_id, mode=mode, stage=stage,
                 provider=provider, transport=transport, model=model, turn_id=f"unit-turn-{i}",
                 provider_id=f"{'unit-test-provider' if live_shape else 'fixture-provider'}-{i}",
                 request_id=request["request_id"], request=request, response=response,
                 request_sha256=l4.digest(request), response_sha256=l4.digest(response),
                 input_tokens=100 if live_shape else 0, output_tokens=10 if live_shape else 0,
                 cost_micro_usd=cost, reservation_id=f"unit-reserve-{i}",
                 wire_request_sha256=l4.digest(["unit-placeholder-wire-request", i]) if live_shape else l4.digest(request),
                 wire_response_sha256=l4.digest(["unit-placeholder-wire-response", i]) if live_shape else l4.digest(response))
        paid = live_shape and transport == l4.PAID
        e = {k: r[k] for k in l4.BIND_FIELDS}
        e.update(schema=l4.SCHEMA, run_id=run_id, state="settled",
                 approval_evidence_id=f"unit-approval-{i}", settlement_id=f"unit-settlement-{i}",
                 ledger_export_sha256=l4.digest(["unit-placeholder-evidence", i]),
                 reserved_micro_usd=100 if paid else 0,
                 cost_basis="conservative_token_tariff" if paid else "subscription_quota" if live_shape else "offline_fixture",
                 tariff_revision="unit-tariff" if paid else "quota-only" if live_shape else "fixture-only",
                 reserved_at_us=10*i+1, dispatched_at_us=10*i+2, settled_at_us=10*i+3)
        rows.append(r)
        evidence.append(e)
    return run_id, rows, evidence, models


class L4ContractTests(unittest.TestCase):
    def setUp(self):
        self.run_id, self.rows, self.evidence, self.models = build_records()

    def verify(self, mode=l4.FIXTURE):
        return l4.validate_transcript(self.run_id, self.rows, mode=mode,
                                      finance_evidence=self.evidence, accepted_models=self.models)

    def reject(self, mode=l4.FIXTURE):
        with self.assertRaises(l4.InvalidEvidence):
            self.verify(mode)

    def test_fixture_never_homologates(self):
        out = self.verify()
        self.assertEqual(out["evidence_class"], "FIXTURE_ONLY")
        self.assertEqual(out["observed_cost_micro_usd"], 0)
        self.assertEqual(out["turn_count"], 5)
        self.assertTrue(out["structure_validated"])
        for flag in ("live_authorized","homologated","provider_authenticity_verified",
                     "financial_reconciliation_verified"):
            self.assertFalse(out[flag])

    def test_provider_export_still_unverified(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        out = self.verify(l4.EXPORT)
        self.assertEqual(out["evidence_class"], "PROVIDER_EXPORT_UNVERIFIED")
        self.assertEqual(out["observed_cost_micro_usd"], 40)
        self.assertTrue(out["review_required"])
        self.assertFalse(out["live_authorized"])
        self.assertFalse(out["provider_authenticity_verified"])
        self.assertFalse(out["financial_reconciliation_verified"])
        self.assertFalse(out["homologated"])

    def test_rejects_missing_or_extra_turns(self):
        for n in (0,4,6):
            self.setUp()
            self.rows = self.rows[:n] if n != 6 else self.rows + [self.rows[0]]
            self.reject()

    def test_rejects_swapped_providers(self):
        self.rows[1]["provider"] = "openai"
        self.reject()

    def test_rejects_duplicate_ids(self):
        for key in ("turn_id","provider_id","request_id","reservation_id"):
            with self.subTest(key=key):
                self.setUp()
                self.rows[2][key] = self.rows[1][key]
                self.reject()
        for key in ("settlement_id","approval_evidence_id"):
            with self.subTest(key=key):
                self.setUp()
                self.evidence[2][key] = self.evidence[1][key]
                self.reject()

    def test_rejects_missing_evidence(self):
        self.evidence.pop()
        self.reject()

    def test_rejects_wrong_mode_and_model(self):
        self.rows[1]["mode"] = l4.EXPORT
        self.reject()
        self.setUp()
        self.rows[1]["model"] = "fixture-gpt"
        self.reject()

    def test_rejects_fixture_claiming_provider_mode(self):
        self.models = {"openai": ["unit-test-gpt"], "deepseek": ["unit-test-deepseek"]}
        self.reject(l4.EXPORT)

    def test_provider_model_pin_required(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.models = {"openai": ["unit-test-gpt"], "deepseek": ["another-model"]}
        self.reject(l4.EXPORT)
        self.models = None
        self.reject(l4.EXPORT)

    def test_rejects_fake_provider_id_prefix_even_if_model_pinned(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.rows[1]["provider_id"] = "fixture-fake"
        self.evidence[1]["provider_id"] = "fixture-fake"
        self.reject(l4.EXPORT)

    def test_rejects_history_tamper_with_rehashed_request(self):
        r = self.rows[2]
        r["request"]["history"].pop()
        r["request_sha256"] = l4.digest(r["request"])
        r["wire_request_sha256"] = r["request_sha256"]
        for k in ("request_sha256","wire_request_sha256"):
            self.evidence[2][k] = r[k]
        self.reject()

    def test_rejects_wrong_reply_target_even_when_rehashed(self):
        r = self.rows[2]
        r["response"]["addresses"] = self.rows[0]["turn_id"]
        self.rehash_response(2)
        self.reject()

    def rehash_response(self, idx):
        r = self.rows[idx]
        r["response_sha256"] = l4.digest(r["response"])
        r["wire_response_sha256"] = r["response_sha256"]
        for k in ("response_sha256","wire_response_sha256"):
            self.evidence[idx][k] = r[k]

    def test_rejects_response_digest_mismatch(self):
        self.rows[0]["response"]["claims"][0]["decision"] = "insufficient"
        self.reject()

    def test_rejects_claim_without_sources_or_forged_source(self):
        for refs in ([], ["made-up"], ["crossref"]):
            with self.subTest(refs=refs):
                self.setUp()
                self.rows[0]["response"]["claims"][0]["source_ids"] = refs
                self.rehash_response(0)
                self.reject()

    def test_rejects_duplicate_claim_and_unlisted_claim(self):
        self.rows[0]["response"]["claims"][0] = copy.deepcopy(self.rows[0]["response"]["claims"][1])
        self.rehash_response(0)
        self.reject()
        self.setUp()
        self.rows[0]["response"]["claims"][0]["claim_id"] = "fake"
        self.rehash_response(0)
        self.reject()

    def test_requires_challenge_at_both_deepseek_stages(self):
        for idx in (1,3):
            self.setUp()
            self.rows[idx]["response"]["challenge"] = None
            self.rehash_response(idx)
            self.reject()

    def test_rejects_wrong_final_synthesis_even_with_sources(self):
        r = self.rows[-1]
        r["response"]["claims"][1]["decision"] = "supported"
        self.rehash_response(4)
        self.reject()

    def test_rejects_negative_bool_and_float_tokens(self):
        for value in (-1, True, 2.5):
            self.setUp()
            self.rows[0]["input_tokens"] = value
            self.evidence[0]["input_tokens"] = value
            self.reject()

    def test_rejects_financial_binding_mismatch(self):
        self.evidence[1]["provider_id"] = "another-receipt"
        self.reject()

    def test_rejects_reservation_after_dispatch(self):
        self.evidence[1]["reserved_at_us"] = self.evidence[1]["dispatched_at_us"]
        self.reject()

    def test_rejects_overlap_of_turns(self):
        self.evidence[1].update(reserved_at_us=1, dispatched_at_us=2)
        self.reject()

    def test_rejects_unsettled_or_zero_paid_evidence(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.evidence[1]["state"] = "unknown"
        self.reject(l4.EXPORT)
        self.evidence[1]["state"] = "settled"
        self.rows[1]["cost_micro_usd"] = self.evidence[1]["cost_micro_usd"] = 0
        self.reject(l4.EXPORT)

    def test_rejects_cost_beyond_reserve_or_ceiling(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.rows[1]["cost_micro_usd"] = self.evidence[1]["cost_micro_usd"] = 101
        self.reject(l4.EXPORT)
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.evidence[3]["reserved_micro_usd"] = l4.CAP
        self.reject(l4.EXPORT)

    def test_rejects_paid_fixture_accounting(self):
        self.rows[1]["cost_micro_usd"] = self.evidence[1]["cost_micro_usd"] = 1
        self.evidence[1]["reserved_micro_usd"] = 2
        self.reject()

    def test_rejects_unknown_fields_and_invalid_digest(self):
        self.rows[0]["extra"] = "not accepted"
        self.reject()
        self.setUp()
        self.rows[0]["wire_request_sha256"] = "NOT-SHA"
        self.reject()

    def test_wire_digest_replay_across_directions_is_rejected(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.rows[1]["wire_response_sha256"] = self.rows[0]["wire_request_sha256"]
        self.evidence[1]["wire_response_sha256"] = self.rows[1]["wire_response_sha256"]
        self.reject(l4.EXPORT)

    def test_duplicate_or_shared_model_pins_rejected(self):
        self.run_id, self.rows, self.evidence, self.models = build_records(l4.EXPORT)
        self.models["deepseek"].append("unit-test-gpt")
        self.reject(l4.EXPORT)
        self.models = {"openai":["unit-test-gpt", "unit-test-gpt"],"deepseek":["unit-test-deepseek"]}
        self.reject(l4.EXPORT)

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(l4.InvalidEvidence):
            json.loads('{"mode":"fixture","mode":"provider_export"}', object_pairs_hook=l4._unique)

    def test_cli_agenda_excludes_oracle_and_models(self):
        with patch("sys.argv", ["connectors_l4", "--agenda"]), redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(l4.main(), 0)
        a = json.loads(buf.getvalue())
        self.assertEqual(len(a["stages"]), 5)
        self.assertTrue(all("expected" not in c for c in a["claims"]))

    def test_cli_shape_validation_uses_separate_evidence(self):
        argv = ["connectors_l4", "--mode","fixture","--run-id",self.run_id,
                "--transcript","r.json","--finance-evidence","e.json"]
        with patch("sys.argv",argv), patch.object(l4,"_load",side_effect=[self.rows,self.evidence]), redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(l4.main(),0)
        self.assertFalse(json.loads(buf.getvalue())["homologated"])


if __name__ == "__main__":
    unittest.main()
