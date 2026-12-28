import ast,pathlib,types,unittest,sys,os,io,zipfile,hashlib,warnings
from unittest.mock import patch
from contextlib import contextmanager
HERE=pathlib.Path(__file__).resolve().parent
FILE=HERE.parents[3]/".github"/"workflows"/"general26-cache-acl-shape-fixture.yml"
wf=FILE.read_text("utf-8")
raw=wf.split("        run: |\n",1)[1]
src="\n".join(l[10:] for l in raw.splitlines())
ns={"__name__":"offline_bootstrap"}
exec(compile(src,str(FILE),"exec"),ns)
class Tests(unittest.TestCase):
    def test_policy(self):
        self.assertIn("on:\n  pull_request:\n    branches: [main]\n    paths:",wf)
        self.assertIn("runs-on: windows-2025",wf)
        self.assertNotIn("actions/checkout",wf)
        self.assertIn("permissions: {}",wf)
        self.assertIn("refs/pull/141/merge",wf)
        self.assertIn("ProxyHandler({})",src)
        self.assertIn("ssl.CERT_REQUIRED",src)
        self.assertIn("python.exe -I -B -S {0}",wf)
        self.assertIn("github.event.repository.private == false",wf)
        self.assertIn("head.repo.full_name == github.repository",wf)
        self.assertIn("lab/e26-coherent-root-ro-20261228",wf)
        for absent in ("workflow_dispatch:","schedule:","self-hosted","environment: lab","secrets.","pull_request_target:"):
            self.assertNotIn(absent,wf)
        self.assertEqual(len(ns["PINS"]),7)
        self.assertIn('experimentos/general26/cache_acl_shape_diagnostic/core/native_fixture.py',ns['PINS'])
        self.assertTrue(all(len(p)==64 for p in ns["PINS"].values()))
        self.assertIn('fixture=sys.modules["native_fixture"]',src)
        self.assertIn("try:fixture.main()",src)
        self.assertNotIn('sys.modules["e26_diag"].run()',src)
        self.assertNotIn("SetSecurity",src)
    def test_non_windows_refused(self):
        with self.assertRaises(ns["Halt"]) as ctx:ns["main"]()
        self.assertEqual(ctx.exception.args,("BOOTSTRAP_ENVIRONMENT",))
    def test_fixture_staged_refusals(self):
        raw=(HERE/"native_fixture.py").read_text("utf-8")
        def need(ok):
            if not ok:raise PermissionError("PRIVATE")
        diag=types.SimpleNamespace(req=need)
        old=types.ModuleType("core.p2_windows_store35")
        fs=types.ModuleType("core.p2_windows_filesystem35")
        pkg=types.ModuleType("core")
        def failure(*a,**k):raise RuntimeError("PRIVATE PATH")
        old.Native=failure
        fs.acl=types.SimpleNamespace(strict_path=lambda p:p)
        with patch.dict(sys.modules,{"e26_diag":diag,"core":pkg,
                    "core.p2_windows_store35":old,"core.p2_windows_filesystem35":fs}):
            fixture={"__name__":"offline_fixture"}
            exec(compile(raw,"native_fixture.py","exec"),fixture)
        with self.assertRaises(fixture["FixtureStop"]) as ctx:fixture["main"]()
        self.assertEqual(ctx.exception.args,("FIXTURE_ENVIRONMENT",))
        fixture["sys"]=types.SimpleNamespace(platform="win32",flags=types.SimpleNamespace(
            isolated=True,dont_write_bytecode=True,no_site=True))
        fixture["os"]=types.SimpleNamespace(environ={"GITHUB_ACTIONS":"true",
             "GITHUB_EVENT_NAME":"pull_request","GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
             "RUNNER_ENVIRONMENT":"github-hosted","RUNNER_OS":"Windows","RUNNER_ARCH":"X64","RUNNER_TEMP":"/fake"})
        with self.assertRaises(fixture["FixtureStop"]) as ctx:fixture["main"]()
        self.assertEqual(ctx.exception.args,("NATIVE_INIT",))
        @contextmanager
        def hold(*a):yield 1
        old.Native=lambda:types.SimpleNamespace(hold=hold,metadata=lambda h:(1,2))
        fs.metadata=lambda row,**kw:row
        fixture["tempfile"]=types.SimpleNamespace(mkdtemp=lambda **kw:"/fake/created")
        diag.binder=lambda api:None
        diag.coherent_acl=failure
        with self.assertRaises(fixture["FixtureStop"]) as ctx:fixture["main"]()
        self.assertEqual(ctx.exception.args,("ACL_FIRST",))
    def test_archive_pins_and_refusals(self):
        sha="b"*40;prefix="general-comandante-"+sha+"/";payload=b"public\\n"
        pin=hashlib.sha256(payload).hexdigest()
        def archive(rows):
            out=io.BytesIO()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",UserWarning)
                with zipfile.ZipFile(out,"w") as z:
                    for name,data,mode in rows:
                        entry=zipfile.ZipInfo(name);entry.create_system=3
                        entry.external_attr=mode<<16
                        z.writestr(entry,data)
            return out.getvalue()
        reg=0o100644;good=(prefix+"a.py",payload,reg)
        fn=ns["read_pinned_archive"]
        with patch.dict(ns,{"PINS":{"a.py":pin}}):
            self.assertEqual(fn(archive([good]),sha),{"a.py":payload})
            self.assertIsNone(ns["Direct"]().redirect_request(None))
            for rows,stage in [
                    ([good,good],"ARCHIVE_STRUCTURE"),
                    ([(prefix+"../a.py",payload,reg)],"ARCHIVE_STRUCTURE"),
                    ([(prefix+"bad\\\\a.py",payload,reg)],"ARCHIVE_STRUCTURE"),
                    ([(prefix+"a.py",payload,0o120777)],"ARCHIVE_STRUCTURE"),
                    ([(prefix+"a.py",payload,0)],"ARCHIVE_STRUCTURE"),
                    ([(prefix+"x.py",payload,reg)],"SOURCE_PIN"),
                    ([(prefix+"a.py",payload+b"\\r\\n",reg)],"SOURCE_PIN"),
                    ([(prefix+"a.py",b"",reg)],"SOURCE_PIN"),
                    ([(prefix+"a.py",b"x"*131073,reg)],"SOURCE_PIN"),
                    ([("wrong/a.py",payload,reg)],"ARCHIVE_STRUCTURE")]:
                with self.subTest(stage=stage,ordinal=len(rows)):
                    with self.assertRaises(ns["Halt"]) as ctx:fn(archive(rows),sha)
                    self.assertEqual(ctx.exception.args,(stage,))
            for raw,pinned in [(b"not a zip",sha),(b"x"*33554433,sha),(archive([good]),"moving")]:
                with self.assertRaises(ns["Halt"]) as ctx:fn(raw,pinned)
                self.assertEqual(ctx.exception.args,("ARCHIVE_STRUCTURE",))
if __name__=="__main__":unittest.main()
