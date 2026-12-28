import ast,pathlib,types,unittest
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
        self.assertIn("persist-credentials: false",wf)
        self.assertIn("python.exe -I -B -S {0}",wf)
        self.assertIn("github.event.repository.private == false",wf)
        self.assertIn("head.repo.full_name == github.repository",wf)
        self.assertIn("lab/e26-coherent-root-ro-20261228",wf)
        for absent in ("workflow_dispatch:","schedule:","self-hosted","environment: lab","secrets.","pull_request_target:"):
            self.assertNotIn(absent,wf)
        self.assertEqual(len(ns["PINS"]),7)
        self.assertIn('experimentos/general26/cache_acl_shape_diagnostic/core/native_fixture.py',ns['PINS'])
        self.assertTrue(all(len(p)==64 for p in ns["PINS"].values()))
        self.assertIn('sys.modules["native_fixture"].main()',src)
        self.assertNotIn('sys.modules["e26_diag"].run()',src)
        self.assertNotIn("SetSecurity",src)
    def test_non_windows_refused(self):
        with self.assertRaises(ns["Halt"]):ns["main"]()
if __name__=="__main__":unittest.main()
