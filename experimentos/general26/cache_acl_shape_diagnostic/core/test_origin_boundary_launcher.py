"""Offline tests for the inactive launcher, never call main() or the host."""
import copy,hashlib,json,os,pathlib,unittest
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[3]
FILE=HERE/"general26-rastro-boundary-readonly-lab.yml"
TEXT=FILE.read_text()
BODY=TEXT.split("        run: |\n",1)[1]
CODE="\n".join(line[10:] if line.startswith("          ") else line for line in BODY.splitlines())
NS={"__name__":"inactive_launcher_test"}
exec(compile(CODE,str(FILE),"exec"),NS)
Halt=NS["Halt"]
validate=NS["validate_observation"]
def sample():
    return dict(status="DACL_SHAPE_OBSERVED_ONLY", category="UNPROTECTED",
      root_native_verified=True, runner_token_verified=True,
      root_fileid_digest="e5642a1476e7953e69f7fa54b66f9c02fe76941fa6f0fcaf264e3f0279b78cce",
      writes=0, provider_calls=0, credential_accessed=False, ledger_read=False,
      scheduled_task_verified=False, repair_authorized=False, protected=False,
      auto_inherited=True, auto_inherit_requested=False, defaulted=False,
      self_relative=True, other_control_bits_present=False, control_fixture_match=False,
      entry_count=6, allow_count=6, deny_count=0, inherited_count=5,
      child_inherit_count=5, inherit_only_count=1, no_propagate_count=0,
      unknown_flags_count=0, nonzero_flags_count=6,
      runner_access=dict(groups_checked=True,enabled_group_excess=True,root_read_traverse=True,
                         root_create_both=True,root_write_dac=False),
      task_observation="PRINCIPAL_UNVERIFIED",
      eligibility=dict(status="NO_UNIQUE_EXCESS",repair_authorized=False,
                       target_identity_verified=False,effective_access_verified=False,
                       scheduled_task_verified=False,writes=0,excess_count=3,
                       origins=dict(explicit_leaf=0,explicit_propagating=1,explicit_inherit_only=0,
                                    inherited_leaf=1,inherited_propagating=0,inherited_inherit_only=1)),
      origin_boundary=dict(status="VOLUME_ORIGIN_OUTSIDE_REPAIR_SCOPE",
                           repair_authorized=False,race_exclusion_proven=False,writes=0,
                           excess_origins=dict(explicit=1,inherited_volume=2,unknown=0)))
class Tests(unittest.TestCase):
    def test_exact_pins(self):
        pins=NS["PINS"];self.assertEqual(len(pins),9)
        for path,sha in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),sha)
        self.assertFalse((ROOT/".github/workflows"/FILE.name).exists())
    def test_sanitized(self):
        r=sample();before=copy.deepcopy(r);out=validate(r)
        self.assertEqual(r,before)
        self.assertEqual(out["status"],"VOLUME_ORIGIN_OUTSIDE_REPAIR_SCOPE")
        self.assertEqual(out["inherited_volume_excess"],2)
        for field in ("repair_authorized","race_exclusion_proven","scheduled_task_verified",
                      "operator_identity_verified","services_verified","credential_accessed","ledger_read"):
            self.assertIs(out[field],False)
        self.assertEqual(out["writes"],0)
        self.assertEqual(out["provider_calls"],0)
        self.assertNotIn("root_fileid_digest",out)
        self.assertNotIn("origin_boundary",out)
    def test_privacy_and_type_rejections(self):
        for key,value in [("raw_sid","S-1-5-18"),("writes",False),("repair_authorized",True),
                          ("root_native_verified",1),("ledger_read",True),("provider_calls",1)]:
            r=sample();r[key]=value
            with self.assertRaises(Halt):validate(r)
        for key,value in [("raw_path","C:\\"),("race_exclusion_proven",True),("writes",True),
                          ("status","ORIGIN_UNPROVEN"),("repair_authorized",True)]:
            r=sample();r["origin_boundary"][key]=value
            with self.assertRaises(Halt):validate(r)
    def test_changed_origin_rejected(self):
        for key,value in [("inherited_volume",1),("unknown",1),("explicit",True),("raw",1)]:
            r=sample();r["origin_boundary"]["excess_origins"][key]=value
            with self.assertRaises(Halt):validate(r)
        r=sample();r["eligibility"]["origins"]["explicit_propagating"]=0
        r["eligibility"]["origins"]["inherited_propagating"]=1
        with self.assertRaises(Halt):validate(r)
    def test_missing_result(self):
        for key in sample():
            r=sample();del r[key]
            with self.assertRaises(Halt):validate(r)
    def test_workflow_gates(self):
        for s in ("github.run_attempt == '1'","github.run_number == '1'",
                  "inputs.reviewed_main == github.sha","github.ref == 'refs/heads/main'",
                  "github.actor_id == '334182461'","environment: lab","permissions: {}",
                  "cancel-in-progress: false","E26_REVIEWED_MAIN","RUNNER_ENVIRONMENT",
                  "ssl.CERT_REQUIRED","python.exe -I -B -S","E26_RASTRO_BOUNDARY_STOP"):
            self.assertIn(s,TEXT)
    def test_non_windows_main_denied(self):
        if os.name!="nt":
            with self.assertRaises(Halt):NS["main"]()
if __name__=="__main__":unittest.main()
