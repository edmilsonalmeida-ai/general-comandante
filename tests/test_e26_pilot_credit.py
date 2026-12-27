"""Offline tests only. No actual credential or provider access."""
import importlib.util
import json
from pathlib import Path
import stat
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SCOPE=ROOT/"experimentos"/"general26"/"pilot_credit_candidate"
if not SCOPE.is_dir(): SCOPE=ROOT
CANDIDATE=SCOPE/"core"/"e26_pilot_credit.py"
EXAMPLE=SCOPE/"general26-deepseek-pilot-credit-readonly-lab.yml.example"
spec=importlib.util.spec_from_file_location("e26_pilot_credit",CANDIDATE)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
def balance(amount="0.315773",available=True):
    return json.dumps(dict(is_available=available,balance_infos=[dict(currency="USD",total_balance=amount)])).encode()
class TestCredit(unittest.TestCase):
    def setUp(self):
        self.env={**m.FIXED,"USERPROFILE":r"C:\Users\Fixture","LOCALAPPDATA":r"C:\Users\Fixture\AppData\Local",
                  "GITHUB_RUN_ID":"123","GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40}
        self.paths=m.components(self.env); self.calls=[]; self.changed=False
    def meta(self,p):
        i=self.paths.index(p); file=i==len(self.paths)-1
        return SimpleNamespace(st_mode=stat.S_IFREG if file else stat.S_IFDIR,st_file_attributes=0,st_nlink=1,
            st_birthtime_ns=100,st_ctime_ns=100,st_mtime_ns=101+int(self.changed),st_ino=i+1,st_dev=1)
    def unlock(self,p,expected):
        self.calls.append("unlock")
        self.assertEqual(expected[3],len(self.paths))
        return "sk-fixtureONLY"
    def transport(self,key):
        self.calls.append("get");self.assertEqual(key,"sk-fixtureONLY");return balance()
    def probe(self,**kwargs):
        return m.probe(kwargs.get("env",self.env),"win32",(3,12),kwargs.get("lstat",self.meta),
            kwargs.get("native",lambda:(self.env["USERPROFILE"],self.env["LOCALAPPDATA"])),
            kwargs.get("unlock",self.unlock),kwargs.get("transport",self.transport))
    def test_equal_threshold(self):
        r=self.probe();self.assertTrue(r["sufficient_usd_0315773"])
        self.assertEqual(self.calls,["unlock","get"]);self.assertEqual(r["balance_request_attempted"],1);self.assertTrue(r["balance_request_verified"])
        self.assertEqual((r["inference_calls"],r["purchase_calls"],r["paid_usd"]),(0,0,0))
        self.assertFalse(r["identity_attributed"]);self.assertNotIn("fixture",str(r).lower())
    def test_lower_or_unavailable(self):
        for b in (balance("0.315772999"),balance("100",False)):
            r=self.probe(transport=lambda _:b);self.assertFalse(r["sufficient_usd_0315773"])
            self.assertEqual(r["status"],"E26_PILOT_CREDIT_VERIFIED")
    def test_context_and_profile_no_unlock(self):
        for key,v in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_REF","refs/heads/lab"),("GITHUB_WORKFLOW_SHA","b"*40),("RUNNER_DEBUG","1")):
            self.assertEqual(self.probe(env={**self.env,key:v})["balance_request_attempted"],0)
        self.assertEqual(self.probe(native=lambda:("wrong","wrong"))["reason"],"NATIVE_PROFILE_MISMATCH")
        self.assertFalse(self.calls)
    def test_reparse_stops(self):
        def bad(p):
            s=self.meta(p);s.st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT;return s
        self.assertEqual(self.probe(lstat=bad)["reason"],"REPARSE_REFUSED");self.assertFalse(self.calls)
    def test_changed_after_unlock_before_get(self):
        def u(*_): self.changed=True;return "sk-fixtureONLY"
        self.assertEqual(self.probe(unlock=u)["reason"],"METADATA_CHANGED")
        self.assertFalse(self.calls)
    def test_duplicate_contract_invalid(self):
        for raw in (b'{"is_available":true,"is_available":false,"balance_infos":[]}',b"{}",b"x"*32769,
                    b'{"is_available":true,"balance_infos":[{"currency":"CNY","total_balance":"9"}]}',
                    balance("1e4"),balance("-1")):
            r=self.probe(transport=lambda _:raw);self.assertEqual(r["status"],"E26_PILOT_CREDIT_STOP")
            self.assertFalse(r["sufficient_usd_0315773"])
    def test_transport_error_never_prints_key(self):
        def fail(_): raise RuntimeError("sk-privateMessage")
        r=self.probe(transport=fail)
        self.assertEqual(r["reason"],"UNVERIFIED");self.assertNotIn("privateMessage",str(r))
        self.assertEqual(r["balance_request_attempted"],1)
    def test_opened_file_wrong_identity_refuses_before_read(self):
        class F:
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def fileno(self):return 9
            def read(self,*_):raise AssertionError("must not read unexpected file")
        class P:
            def open(self,mode):return F()
        with patch.object(m.os,"fstat",return_value=SimpleNamespace(st_dev=2,st_ino=99,st_nlink=1,st_mode=stat.S_IFREG)):
            with self.assertRaisesRegex(m.Stop,"FILE_ID_CHANGED"):
                m.protected_key(P(),(0,0,1,1))
    def test_workflow_exact(self):
        header,code=EXAMPLE.read_text().split("        run: |\n",1)
        # Empty lines deliberately have no spaces in workflow.
        self.assertEqual(textwrap.dedent(code),CANDIDATE.read_text())
        for x in ("workflow_dispatch:","permissions: {}","environment: lab","general35-local-readiness","cancel-in-progress: false","shell: python.exe -I -B -S {0}"):
            self.assertIn(x,header)
        for x in ("secrets.","uses:","pull_request:","schedule:","push:"):
            self.assertNotIn(x,header)
        active=ROOT/".github/workflows/general26-deepseek-pilot-credit-readonly-lab.yml"
        if active.exists():self.assertEqual(active.read_bytes(),EXAMPLE.read_bytes())
if __name__=="__main__":unittest.main()
