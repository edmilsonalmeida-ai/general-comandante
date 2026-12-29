"""Prospective hold fixture; no provider, native store, legacy data or network."""
import copy,hashlib,importlib.util,sys,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"experimentos/general26/prospective_hold_candidate/policy.py"
spec=importlib.util.spec_from_file_location("hold_candidate",P);m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
class Policy(unittest.TestCase):
    def record(self,rows=None,unknown=False):
        return m.build(store_identity_sha256="a"*64,inventory_sha256="b"*64,commitments=rows or [],unresolved_inventory=unknown)
    def test_fixed_hold_no_double_count(self):
        r=self.record()
        self.assertEqual((r["aggregate_cap_micro"],r["legacy_hold_micro"],r["residual_upper_bound_micro"]),(2_000_000,210_000,1_790_000))
        self.assertFalse(r["legacy_billing_reconciled"]);self.assertFalse(r["live_authorized"])
        a=m.project_canary(r,upper_cost_micro=10_000)
        self.assertEqual(a["status"],"ARITHMETIC_BOUND_ONLY");self.assertFalse(a["reservation_committed"])
        self.assertFalse(a["live_authorized"]);self.assertFalse(a["credential_binding_proven"])
    def test_uncertain_and_other_commitments_counted_full(self):
        rows=[dict(commitment_sha256="d"*64,scope="prospective",state="uncertain",exposure_micro=200_000),
              dict(commitment_sha256="c"*64,scope="separate_other",state="reserved",exposure_micro=1_585_000)]
        r=self.record(rows);self.assertEqual(r["bounded_projection_micro"],5_000)
        self.assertEqual(m.project_canary(r,upper_cost_micro=5001)["status"],"BOUND_REFUSED")
        self.assertEqual(m.project_canary(r,upper_cost_micro=5000)["status"],"ARITHMETIC_BOUND_ONLY")
    def test_unknown_or_over_cap_refused(self):
        r=self.record(unknown=True);self.assertEqual(r["residual_upper_bound_micro"],1_790_000);self.assertEqual(r["bounded_projection_micro"],0)
        self.assertEqual(m.project_canary(r,upper_cost_micro=1)["status"],"BOUND_REFUSED")
        r=self.record([dict(commitment_sha256="c"*64,scope="prospective",state="settled",exposure_micro=2_000_000)])
        self.assertEqual(r["bounded_projection_micro"],0)
        self.assertEqual(m.project_canary(self.record(),upper_cost_micro=10_001)["status"],"BOUND_REFUSED")
    def test_duplicates_and_legacy_reclassification_denied(self):
        row=dict(commitment_sha256="c"*64,scope="prospective",state="reserved",exposure_micro=1)
        with self.assertRaises(PermissionError):self.record([row,row])
        for bad in (dict(row,scope="legacy"),dict(row,state="released"),dict(row,exposure_micro=True),dict(row,exposure_micro=-1)):
            with self.subTest(bad=bad),self.assertRaises(PermissionError):self.record([bad])
    def test_exact_readback_and_external_pins(self):
        row=self.record();raw=m.canonical(row);h=hashlib.sha256(raw).hexdigest()
        self.assertEqual(m.verify_readback(raw,expected_sha256=h,expected_store_identity_sha256="a"*64,expected_inventory_sha256="b"*64),row)
        for k,v in (("legacy_hold_micro",0),("live_authorized",True),("legacy_billing_reconciled",True),("residual_upper_bound_micro",2_000_000)):
            bad=copy.deepcopy(row);bad[k]=v;raw2=m.canonical(bad)
            with self.assertRaises(PermissionError):m.verify_readback(raw2,expected_sha256=hashlib.sha256(raw2).hexdigest(),expected_store_identity_sha256="a"*64,expected_inventory_sha256="b"*64)
        with self.assertRaises(PermissionError):m.verify_readback(raw,expected_sha256=h,expected_store_identity_sha256="d"*64,expected_inventory_sha256="b"*64)
        with self.assertRaises(PermissionError):m.verify_readback(raw,expected_sha256=h,expected_store_identity_sha256="a"*64,expected_inventory_sha256="d"*64)
        with self.assertRaises(PermissionError):m.verify_readback(raw+b" ",expected_sha256=hashlib.sha256(raw+b" ").hexdigest(),expected_store_identity_sha256="a"*64,expected_inventory_sha256="b"*64)
if __name__=="__main__":unittest.main()
