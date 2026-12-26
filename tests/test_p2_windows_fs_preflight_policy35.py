"""Offline policy tests for protected P2 Windows preflight; no native call."""
import ast,hashlib,json,unittest
from pathlib import Path
from unittest.mock import patch
REPO=Path(__file__).resolve().parents[1]
EXAMPLE=REPO/".github/workflows/general35-p2-windows-fs-preflight.yml"
HEADER="""name: GENERAL P2 Windows filesystem preflight LAB
on:
  workflow_dispatch:
permissions: {}
concurrency:
  group: general35-local-readiness
  cancel-in-progress: false

jobs:
  filesystem_preflight:
    if: >-
      github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'
      && github.repository == 'edmilsonalmeida-ai/general-comandante'
      && github.repository_id == '1389293938' && github.actor_id == '334182461'
      && github.actor == github.repository_owner && github.run_attempt == '1'
    environment: lab
    runs-on: [self-hosted, Windows, X64, general-lab]
    timeout-minutes: 3
    steps:
      - name: Read only native ACL and SQLite metadata
        shell: python.exe -I -B -S {0}
        run: |
"""
def literal(tree,name):
    matches=[n.value for n in tree.body if isinstance(n,ast.Assign) and
             len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name]
    if len(matches)!=1:raise ValueError("not fixed literal")
    return ast.literal_eval(matches[0])

class PreflightPolicy(unittest.TestCase):
    def setUp(self):
        self.raw=EXAMPLE.read_text(encoding="utf-8")
        self.assertTrue(self.raw.startswith(HEADER))
        lines=self.raw[len(HEADER):].splitlines()
        self.assertTrue(all(x.startswith("          ") for x in lines))
        self.outer="\n".join(x[10:] for x in lines)+"\n"
        self.tree=ast.parse(self.outer)
        self.child=literal(self.tree,"CHILD")
        self.child_tree=ast.parse(self.child)
    def test_exact_sources_pinned(self):
        expected={
          "RUNNER_NAME":"GENERAL-LAB-WINDOWS","GITHUB_ACTOR":"edmilsonalmeida-ai",
          "GITHUB_ACTOR_ID":"334182461","GITHUB_REF":"refs/heads/main",
          "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
          "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_RUN_ATTEMPT":"1"}
        self.assertEqual(literal(self.tree,"EXPECTED"),expected)
        sources=literal(self.tree,"SOURCES")
        self.assertEqual({name:rel for name,(rel,pin) in sources.items()},
                         {"core.p2_windows_acl35":"core/p2_windows_acl35.py",
                          "core.p2_windows_filesystem35":"core/p2_windows_filesystem35.py",
                          "core.p2_windows_explicit_diag35":"core/p2_windows_explicit_diag35.py"})
        self.assertEqual(literal(self.child_tree,"PINS"),{n:p for n,(r,p) in sources.items()})
        for name,(relative,pin) in sources.items():
            self.assertEqual(hashlib.sha256((REPO/relative).read_bytes()).hexdigest(),pin)
    def test_no_unapproved_trigger_data_or_disk_db(self):
        self.assertNotIn("secrets.",self.raw)
        self.assertNotIn("PGHOST",self.raw)
        self.assertNotIn("PGPASSWORD",self.raw)
        self.assertNotIn("actions/checkout",self.raw)
        self.assertNotIn("schedule:",self.raw)
        self.assertNotIn("push:",self.raw)
        self.assertNotIn("pull_request:",self.raw)
        self.assertNotIn("workflow_call:",self.raw)
        self.assertIn('https://raw.githubusercontent.com/edmilsonalmeida-ai/general-comandante/',self.outer)
        self.assertIn("ProxyHandler({})",self.outer)
        self.assertIn('response.read(131072)',self.outer)
        self.assertIn('timeout=55',self.outer)
        self.assertIn('proc.stderr',self.outer)
        self.assertIn('native_diagnostic()',self.child)
        source=(REPO/"core/p2_windows_explicit_diag35.py").read_text()
        self.assertIn('sqlite3.connect(":memory:")',source)
        self.assertIn('SELECT sqlite_version(), sqlite_source_id()',source)
        self.assertIn('PRAGMA database_list',source)
        self.assertNotIn("CREATE TABLE",source)
        self.assertNotIn("ATTACH",source)
        self.assertIn('"sqlite_vfs":"UNVERIFIED_DEFAULT"',source)
    def test_child_sanitizes_and_denies_extra_fields(self):
        from core import p2_windows_explicit_diag35 as diag
        child={"__name__":"fixture_only"};outer={"__name__":"fixture_only"}
        exec(compile(self.child,"<fixture>","exec"),child)
        exec(compile(self.outer,"<fixture>","exec"),outer)
        result={**diag.result_base(),**diag.sqlite_metadata(),
                "diagnostic_native_completed":True,"identity_observed":True,
                "default_dacl_reason":"FS_TOKEN_UNTRUSTED_ALLOW","path_reason":"ACL_ANCESTOR_MUTABLE_ALLOW"}
        for ns in (child,outer):
            self.assertEqual(ns["validate"](result),result)
            prefix="2020-01-01 01:02:03 "
            for source in (prefix+"a"*60+"alt1",prefix+"a"*64,prefix+"a"*60+"alt3",None):
                form=diag.source_id_evidence(source)
                candidate=dict(result,**form)
                self.assertEqual(ns["validate"](candidate),candidate)
            hidden=dict(result,**diag.source_id_evidence("PRIVATE_PATH_OR_SID"))
            for altered in (dict(hidden,sqlite_source_id="PRIVATE_PATH_OR_SID"),
                            dict(hidden,sqlite_source_id_format="CANONICAL_SHAPE"),
                            dict(hidden,sqlite_source_id_sha256=None),
                            dict(dict(result,**diag.source_id_evidence(prefix+"a"*64)),sqlite_source_id_sha256="0"*64)):
                with self.assertRaises(PermissionError):ns["validate"](altered)
            match=dict(result,path_reason="NONE",path_observation_matches_policy=True,
                       directory_count=5,targets_absent=True)
            self.assertEqual(ns["validate"](match),match)
            for altered in [dict(result,journal_write_authorized=True),dict(result,writes=False),
                            dict(result,directory_count=999),dict(result,raw_sid="private"),
                            dict(result,native_execution_proven=True),dict(result,default_dacl_reason="private"),
                            dict(result,default_dacl_matches_policy=True),dict(result,identity_observed=False),
                            dict(result,path_reason="NONE"),dict(result,targets_absent=True),
                            dict(result,sqlite_compile_options_sha256="private")]:
                with self.assertRaises(PermissionError):ns["validate"](altered)
    def test_exact_diagnostic_enum_and_stop_marker(self):
        from core import p2_windows_filesystem35 as fs
        outer={"__name__":"fixture_only"};child={"__name__":"fixture_only"}
        exec(compile(self.outer,"<fixture>","exec"),outer)
        exec(compile(self.child,"<fixture>","exec"),child)
        self.assertEqual(set(outer["DIAG_CODES"]),fs.REASONS)
        self.assertEqual(outer["DIAG_CODES"],child["DIAG_CODES"])
        parser=outer["parse_stop"]
        for code in outer["DIAG_CODES"]:
            marker=("P2_FS_PREFLIGHT_STOP_READ_ONLY stage=NATIVE_ACL reason="+code+" native_execution_proven=false").encode("ascii")
            self.assertEqual(parser(marker+b"\n"),("NATIVE_ACL",code))
            self.assertEqual(parser(marker+b"\r\n"),("NATIVE_ACL",code))
            self.assertEqual(parser(marker+b"\nraw private data"),("CHILD_PREFLIGHT",None))
        for raw in (b"private SID",b"P2_FS_PREFLIGHT_STOP_READ_ONLY stage=NATIVE_ACL reason=RAW_SECRET native_execution_proven=false\n",b""):
            self.assertEqual(parser(raw),("CHILD_PREFLIGHT",None))
        self.assertEqual(parser(b"P2_FS_PREFLIGHT_STOP_READ_ONLY stage=SOURCE_PIN native_execution_proven=false\n"),("SOURCE_PIN",None))
    def test_outer_gate_denies_non_owner_before_network(self):
        ns={"__name__":"fixture_only"}
        exec(compile(self.outer,"<fixture>","exec"),ns)
        env=dict(ns["EXPECTED"],GITHUB_SHA="a"*40,LOCALAPPDATA="C:\\Users\\fixture\\AppData\\Local",SYSTEMROOT="C:\\Windows")
        # All failures are pre-network; no native Windows probe or subprocess.
        with patch.object(ns["sys"],"platform","win32"),patch.object(ns["sys"],"flags",
                    type("F",(),{"isolated":True,"dont_write_bytecode":True,"no_site":True})()),patch.dict(ns["os"].environ,env,clear=True),patch.object(ns["urllib"].request,"build_opener",side_effect=AssertionError("network forbidden")):
            for key,value in [("GITHUB_ACTOR","other"),("GITHUB_ACTOR_ID","0"),("GITHUB_REF","refs/heads/lab"),
                              ("GITHUB_RUN_ATTEMPT","2"),("GITHUB_EVENT_NAME","push"),("RUNNER_NAME","other"),("GITHUB_REPOSITORY_ID","0"),("RUNNER_DEBUG","1")]:
                with self.subTest(key=key),patch.dict(ns["os"].environ,{key:value}),self.assertRaises(PermissionError):
                    ns["run"]()
if __name__=="__main__":unittest.main()
