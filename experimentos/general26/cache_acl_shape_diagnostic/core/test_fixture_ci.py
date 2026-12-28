import ast,pathlib,types,unittest,sys,os,base64,hashlib,json
from email.message import Message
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
    def test_blob_decode(self):
        data=b"public LF\n"*20
        blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
        pin=hashlib.sha256(data).hexdigest();url="https://api.github.com/repos/edmilsonalmeida-ai/general-comandante/git/blobs/"+blob
        encoded=base64.b64encode(data).decode()
        canonical=dict(content=encoded,encoding="base64",sha=blob,size=len(data),url=url,node_id="fixture-id")
        fn=ns["decode_blob"]
        def raw(x):return json.dumps(x).encode()
        self.assertEqual(fn(raw(canonical),url,blob,pin),data)
        wrapped="\n".join(encoded[i:i+60] for i in range(0,len(encoded),60))+"\n"
        self.assertEqual(fn(raw(dict(canonical,content=wrapped)),url,blob,pin),data)
        for changes,stage in [
                ({"encoding":"utf8"},"BLOB_JSON"),({"size":True},"BLOB_JSON"),
                ({"url":"https://other.invalid"},"BLOB_JSON"),({"content":encoded+"="},"BLOB_JSON"),
                ({"content":" "+encoded},"BLOB_JSON"),({"content":encoded[:4]+"\n"+encoded[4:]},"BLOB_JSON"),
                ({"size":len(data)+1},"BLOB_HASH"),({"content":"YQ=="},"BLOB_HASH"),
                ({"unknown":"PRIVATE"},"BLOB_JSON")]:
            with self.subTest(stage=stage):
                with self.assertRaises(ns["Halt"]) as ctx:fn(raw(dict(canonical,**changes)),url,blob,pin)
                self.assertEqual(ctx.exception.args,(stage,))
        for bad in (raw(canonical)[:-1]+b',"size":1}',b'junk',b'x'*262145):
            with self.assertRaises(ns["Halt"]) as ctx:fn(bad,url,blob,pin)
            self.assertEqual(ctx.exception.args,("BLOB_JSON",))
        fake="a"*40
        with self.assertRaises(ns["Halt"]) as ctx:fn(raw(dict(canonical,sha=fake)),url,fake,pin)
        self.assertEqual(ctx.exception.args,("BLOB_HASH",))
        with self.assertRaises(ns["Halt"]) as ctx:fn(raw(canonical),url,blob,"a"*64)
        self.assertEqual(ctx.exception.args,("BLOB_HASH",))
    def test_fixed_public_gets_rate_stop(self):
        data={f"public{i}.py":str(i).encode() for i in range(7)}
        blobs={p:hashlib.sha1(b"blob "+str(len(v)).encode()+b"\0"+v).hexdigest() for p,v in data.items()}
        pins={p:hashlib.sha256(v).hexdigest() for p,v in data.items()}
        byid={blobs[p]:v for p,v in data.items()}
        class Response:
            status=200
            def __init__(self,url,remaining,redirect=False):
                self.url=url;self.redirect=redirect
                self.headers=Message();self.headers["Content-Type"]="application/json"
                self.headers["X-RateLimit-Remaining"]=remaining
            def geturl(self):return "https://wrong.invalid" if self.redirect else self.url
            def __enter__(self):return self
            def __exit__(self,*exc):return False
            def read(self,size):
                assert size==262145
                b=self.url.rsplit("/",1)[-1];v=byid[b]
                return json.dumps(dict(content=base64.b64encode(v).decode(),sha=b,
                    encoding="base64",url=self.url,size=len(v),node_id="fixture")).encode()
        class Opener:
            def __init__(self,remaining="59",redirect=False):
                self.urls=[];self.remaining=remaining;self.redirect=redirect
            def open(self,r,timeout):
                assert timeout==20 and r.get_method()=="GET"
                assert not r.has_header("Authorization")
                assert r.full_url.startswith("https://api.github.com/repos/edmilsonalmeida-ai/general-comandante/git/blobs/")
                self.urls.append(r.full_url)
                return Response(r.full_url,self.remaining,self.redirect)
        with patch.dict(ns,{"PINS":pins,"BLOBS":blobs}):
            good=Opener();self.assertEqual(ns["fetch_sources"](good),data)
            self.assertEqual(len(set(good.urls)),7)
            for op,stage in [(Opener("0"),"BLOB_RATE"),(Opener("bogus"),"BLOB_RATE"),
                             (Opener(redirect=True),"BLOB_HTTP")]:
                with self.assertRaises(ns["Halt"]) as ctx:ns["fetch_sources"](op)
                self.assertEqual(ctx.exception.args,(stage,))
                self.assertEqual(len(op.urls),1)
        self.assertIsNone(ns["Direct"]().redirect_request(None))
if __name__=="__main__":unittest.main()
