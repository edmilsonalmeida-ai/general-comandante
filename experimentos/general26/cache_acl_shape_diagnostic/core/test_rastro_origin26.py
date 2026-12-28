"""Incremental regression. Run as an isolated file with -I -B -S."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
WF = ROOT / ".github/workflows/general26-rastro-origin-readonly-lab.yml"
LAUNCH = WF.read_text("utf-8")
SCRIPT = textwrap.dedent(LAUNCH.split("        run: |\n", 1)[1])
NS = {"__name__": "review_only"}
exec(compile(SCRIPT, "launcher", "exec"), NS)
def pin_input(p):
    if sys.platform == "win32" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted":
        # Windows checkout may normalize LF to CRLF. Use the exact Git object.
        return subprocess.run(["git","cat-file","blob","HEAD:"+p],cwd=ROOT,
                              capture_output=True,timeout=10,check=True).stdout
    return (ROOT / p).read_bytes()


PINNED = {p: pin_input(p) for p in NS["PINS"]}
probe = NS["execute_pinned"](PINNED)
from eligibility26 import observe, SYSTEM, ADMIN
import runner_evidence26 as evidence

USER = "S-1-5-21-1-2-3-1001"
OTHER = "S-1-5-21-1-2-3-1002"
TRUSTED = {SYSTEM, ADMIN, USER}
A = (3,16,19,19,19,25)
B = (11,16,19,19,19,19)


def fixture(flags=A, offenders=(0,)):
    aces = [dict(kind="allow", sid=OTHER, flags=f,
                 mask=0x12019f if i in offenders else 0x1200a9)
            for i,f in enumerate(flags)]
    return 1,0x8404,False,USER,ADMIN,aces


def row(snapshot):
    trial = probe.classify(1,0x8404,True,True,False,True,
            [dict(kind=a["kind"], flags=a["flags"]) for a in snapshot[-1]])
    rights = dict(groups_checked=True, enabled_group_excess=False,
                  root_read_traverse=True, root_create_both=False, root_write_dac=False)
    return dict(probe.unproven(), **trial, runner_access=rights, task_observation="UNVERIFIED",
                root_native_verified=True, runner_token_verified=True,
                root_fileid_digest=probe.ROOT_ID, eligibility=observe(snapshot,TRUSTED))


class Origin(unittest.TestCase):
    def test_same_counts_but_different_origin(self):
        for flags,idx,origin,n in (
            (A,0,"explicit_propagating",1),(B,0,"explicit_inherit_only",0),
            (A,1,"inherited_leaf",1),(B,2,"inherited_propagating",1),
            (A,5,"inherited_inherit_only",0)):
            r = row(fixture(flags,(idx,)))
            self.assertEqual(r["nonzero_flags_count"],6)
            result = NS["validate_observation"](r)
            self.assertEqual(result["origins"][origin],1)
            self.assertEqual(result["root_applicable_excess"],n)
            self.assertNotIn("S-1-",json.dumps(result))
            self.assertNotIn("mask",json.dumps(result))
            for k in ("fixture_143_eligible","repair_authorized","scheduled_task_verified",
                      "services_verified","operator_identity_verified"):
                self.assertIs(result[k],False)

    def test_disjoint_excess_bins(self):
        for flags in (A,B):
            for bits in range(64):
                indexes = [i for i in range(6) if bits & 1 << i]
                out = NS["validate_observation"](row(fixture(flags,indexes)))
                self.assertEqual(sum(out["origins"].values()),len(indexes))
                self.assertEqual(out["root_applicable_excess"],sum(not flags[i] & 8 for i in indexes))

    def test_drift_and_unsupported_flags(self):
        for f in ((0,19,19,19,19,25),(7,*A[1:]),(16,3,*A[2:]),(8,*A[1:])):
            with self.assertRaises(NS["Halt"]):
                NS["validate_observation"](row(fixture(f)))
        for sid in ("S-1-5-4294967296","S-1-05-1","S-1-5-01"):
            snap=fixture()
            snap[-1][0]["sid"]=sid
            self.assertEqual(observe(snap,TRUSTED)["status"],"ACE_UNPROVEN")

    def test_no_coercion_or_extra_data(self):
        for path,val in [
            ("runner_access.root_create_both",0),("task_observation","PRIVATE"),
            ("eligibility.excess_count",True),("eligibility.origins.inherited_leaf",False),
            ("eligibility.origins.explicit_leaf",1),("eligibility.origins.raw","PRIVATE"),
            ("eligibility.origins.explicit_inherit_only",1),("runner_access.mask",0),
            ("eligibility.target_identity_verified",1),("eligibility.writes",False),
            ("eligibility.status","EXPLICIT_LEAF_SHAPE_MATCH_ONLY"),
            ("nonzero_flags_count",5),("root_fileid_digest","wrong"),("scheduled_task_verified",True),
            ("credential_accessed",0),("repair_authorized",True),("ledger_read",True)]:
            r=row(fixture())
            d=r
            for p in path.split(".")[:-1]:
                d=d[p]
            d[path.split(".")[-1]]=val
            with self.subTest(field=path), self.assertRaises(NS["Halt"]):
                NS["validate_observation"](r)
        with self.assertRaises(NS["Halt"]):
            NS["validate_observation"](probe.unproven())

    def test_pins_and_one_dispatch(self):
        self.assertEqual(len(PINNED),8)
        for key in PINNED:
            self.assertEqual(hashlib.sha256(PINNED[key]).hexdigest(),NS["PINS"][key])
            with self.assertRaises(NS["Halt"]):
                NS["execute_pinned"]({**PINNED,key:b"\n"+PINNED[key]})
        for s in ("permissions: {}", "environment: lab", "group: general35-local-readiness",
                  "cancel-in-progress: false","github.run_number == '1'","github.run_attempt == '1'",
                  'inputs.reviewed_main == github.sha','"GITHUB_RUN_NUMBER":"1"',
                  'GITHUB_WORKFLOW_SHA','E26_REVIEWED_MAIN','"RUNNER_ENVIRONMENT":"self-hosted"',
                  "python.exe -I -B -S {0}",'ssl.CERT_REQUIRED','ProxyHandler({})'):
            self.assertIn(s, LAUNCH)
        for forbidden in ("pull_request:", "secrets.", "push:", "actions/checkout", "schedule:"):
            self.assertNotIn(forbidden,LAUNCH)
        with patch.dict(os.environ,{},clear=True), self.assertRaises(NS["Halt"]):
            NS["main"]()
        self.assertFalse(probe.cache_pin({**probe.EXPECTED,"RUNNER_NAME":"different"}))
        self.assertTrue(probe.cache_pin(probe.EXPECTED))


def hosted_fixture():
    # No real runner path, no Task Scheduler access. PowerShell parsing only.
    expected={"GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
              "GITHUB_EVENT_NAME":"pull_request", "RUNNER_ENVIRONMENT":"github-hosted",
              "GITHUB_RUN_ATTEMPT":"1","GITHUB_HEAD_REF":"lab/e26-real-shape-eligibility-ro-20261228"}
    probe.req(sys.platform=="win32" and sys.flags.isolated and sys.flags.no_site
              and sys.flags.dont_write_bytecode and all(os.getenv(k)==v for k,v in expected.items()))
    api=probe.old.Native()
    ps=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    proc=subprocess.run([str(ps),"-NoLogo","-NoProfile","-NonInteractive","-Command",
        "$a=$null;$b=$null;[void][Management.Automation.Language.Parser]::ParseInput("
        "[Console]::In.ReadToEnd(),[ref]$a,[ref]$b);if($b.Count){exit 1}"],
        input=evidence.TASK_QUERY.encode("ascii"),capture_output=True,timeout=15)
    probe.req(proc.returncode==0 and not proc.stdout and not proc.stderr)
    print("E26_TASK_PARSER_ONLY_OK",flush=True)
    temp=Path(probe.fs.acl.strict_path(os.environ["RUNNER_TEMP"]))
    fresh=Path(tempfile.mkdtemp(dir=temp,prefix="e26-token-ro-"))
    probe.req(fresh.parent==temp)
    with api.hold(fresh,"PATH") as h:
        binds=probe.binder(api)
        first=probe.coherent_acl(api,h,binds)
        with api.hold(fresh,"PATH") as reopened:
            probe.req(probe.coherent_acl(api,reopened,binds)==first)
        probe.req(probe.coherent_acl(api,h,binds)==first)
        groups,rights,summary=first[1]
        probe.req(bool(groups) and rights>0 and summary["groups_checked"] is True
                  and summary["root_read_traverse"] is True)
    print("E26_ORIGIN_NATIVE_DISPOSABLE_OK accesscheck=true token_groups=true task_live=false",flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["--hosted"]:
        hosted_fixture()
    else:
        unittest.main()
