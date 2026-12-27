"""Pure fixture metadata tests; never open a protected file."""
import datetime as dt
import importlib.util
from pathlib import Path
import stat
import textwrap
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCOPE=ROOT/"experimentos"/"general26"/"e_metadata_candidate"
CANDIDATE=SCOPE/"core"/"e26_windows_metadata.py"
EXAMPLE=SCOPE/"general26-deepseek-metadata-readonly-lab.yml.example"
spec=importlib.util.spec_from_file_location("e26_windows_metadata",CANDIDATE)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def ns(s):
    return int(dt.datetime.fromisoformat(s).timestamp()*1_000_000_000)

class TestMetadata(unittest.TestCase):
    def setUp(self):
        self.env={**m.FIXED,"USERPROFILE":r"C:\Users\Fixture","LOCALAPPDATA":r"C:\Users\Fixture\AppData\Local",
                  "GITHUB_RUN_ID":"123","GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40}
        self.calls=[]
        self.paths=m.components(self.env)

    def make(self,p,delta=0,reparse=False,hardlink=False,late=False,dev=1):
        i=self.paths.index(p);file=i==len(self.paths)-1
        born=ns("2026-12-10T00:00:00+00:00" if late else "2026-12-08T00:00:00+00:00")
        return SimpleNamespace(st_mode=(stat.S_IFREG if file else stat.S_IFDIR),
                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT if reparse else 0,
                st_nlink=2 if hardlink else 1, st_birthtime_ns=born,st_ctime_ns=born,
                st_mtime_ns=born+delta,st_ino=i+1,st_dev=dev)

    def probe(self,env=None,**kw):
        fn=kw.pop("lstat",None)
        native=kw.pop("native",lambda:(self.env["USERPROFILE"],self.env["LOCALAPPDATA"]))
        def get(p):
            self.calls.append(p)
            return self.make(p)
        return m.probe(env or self.env,kw.pop("platform","win32"),kw.pop("version",(3,12)),fn or get,native)

    def test_metadata_only_and_no_identity_claim(self):
        r=self.probe()
        self.assertEqual(r["status"],"E26_METADATA_ONLY")
        self.assertEqual(self.calls,self.paths*2)
        self.assertTrue(r["creation_by_first_known"])
        self.assertTrue(r["native_profile_matched"])
        self.assertTrue(r["modified_by_balance_verified"])
        for k in ("content_read","decrypted","key_copied","identity_attributed","billing_reconciled","operational_go"):
            self.assertIs(r[k],False)
        self.assertEqual(r["provider_calls"],0)
        self.assertNotIn("Fixture",str(r)); self.assertNotIn("dpapi",str(r))

    def test_windows_311_and_late_not_identity(self):
        r=self.probe(version=(3,11),lstat=lambda p:self.make(p,late=True))
        self.assertEqual(r["status"],"E26_METADATA_ONLY")
        self.assertFalse(r["creation_by_first_known"])
        self.assertTrue(r["creation_by_balance_verified"])
        self.assertFalse(r["identity_attributed"])

    def test_wrong_context_or_sha_refused_without_metadata(self):
        for k,v in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_ACTOR_ID","0"),("GITHUB_REF","refs/heads/lab"),
                    ("GITHUB_WORKFLOW_SHA","b"*40),("RUNNER_DEBUG","1")):
            self.assertEqual(self.probe({**self.env,k:v})["status"],"E26_METADATA_STOP")
        self.assertEqual(self.probe(platform="linux")["status"],"E26_METADATA_STOP")
        self.assertFalse(self.calls)

    def test_bad_profile_paths(self):
        for p in (r"\\host\share\AppData\Local",r"C:\Users\Fixture\AppData\Other",
                  r"C:\Users\Fixture\AppData\Local\..",r"D:\Users\Fixture\AppData\Local"):
            self.assertEqual(self.probe({**self.env,"LOCALAPPDATA":p})["status"],"E26_METADATA_STOP")
        self.assertFalse(self.calls)

    def test_reparse_hardlink_device_or_alias_refused(self):
        for fn in (lambda p:self.make(p,reparse=(p==self.paths[1])),
                   lambda p:self.make(p,hardlink=(p==self.paths[-1])),
                   lambda p:self.make(p,dev=2 if p==self.paths[-1] else 1)):
            self.assertEqual(self.probe(lstat=fn)["status"],"E26_METADATA_STOP")

    def test_changed_metadata_or_missing_refused(self):
        count=0
        def flip(p):
            nonlocal count
            count+=1
            return self.make(p,delta=1 if count>len(self.paths) else 0)
        self.assertEqual(self.probe(lstat=flip)["reason"],"METADATA_CHANGED")
        def missing(_):raise FileNotFoundError("private path")
        self.assertEqual(self.probe(lstat=missing)["reason"],"METADATA_UNAVAILABLE")
    def test_native_profile_mismatch_never_reads_file_metadata(self):
        forged={**self.env,"USERPROFILE":r"C:\Windows\System32","LOCALAPPDATA":r"C:\Windows\System32\AppData\Local"}
        r=self.probe(forged)
        self.assertEqual(r["reason"],"NATIVE_PROFILE_MISMATCH");self.assertFalse(self.calls)
    def test_nanosecond_threshold_is_not_rounded(self):
        def later(p):
            s=self.make(p)
            s.st_birthtime_ns=m.epoch_ns(m.FIRST)+1
            s.st_mtime_ns=m.epoch_ns(m.BALANCE)+1
            return s
        r=self.probe(lstat=later)
        self.assertFalse(r["creation_by_first_known"])
        self.assertFalse(r["modified_by_balance_verified"])
        self.assertTrue(r["creation_utc"].endswith(".000000001Z"))
    def test_workflow_inline_exact_no_checkout_or_secrets(self):
        example=EXAMPLE.read_text()
        header,code=example.split("        run: |\n",1)
        self.assertEqual(textwrap.dedent(code),CANDIDATE.read_text())
        for required in ("workflow_dispatch:", "permissions: {}", "environment: lab", "general35-local-readiness", "cancel-in-progress: false", "shell: python.exe -I -B -S {0}"):
            self.assertIn(required,header)
        for prohibited in ("secrets.","uses:","pull_request:","schedule:","push:"):
            self.assertNotIn(prohibited,header)
        if (ROOT/".github/workflows/general26-deepseek-metadata-readonly-lab.yml").is_file():
            self.assertEqual((ROOT/".github/workflows/general26-deepseek-metadata-readonly-lab.yml").read_bytes(), EXAMPLE.read_bytes())
if __name__=="__main__":unittest.main()
