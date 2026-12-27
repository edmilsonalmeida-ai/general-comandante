"""Pure policy and fixture tests only; real Windows/WSL not invoked."""
import base64,copy,hashlib,importlib.util,json,pathlib,re,unittest
ROOT=pathlib.Path(__file__).resolve().parent
if not (ROOT/'linux_probe.py').is_file():
    ROOT=ROOT.parent/'experimentos/general35/d3_wsl_public_preflight'
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
l=load('linux_probe');w=load('windows_adapter')
class TestPolicy(unittest.TestCase):
    def test_fixed_command_no_shell(self):
        raw=(ROOT/'linux_probe.py').read_bytes()
        cmd=w.command(raw,r'C:\Windows\System32\wsl.exe')
        self.assertEqual(cmd[:-1],[r'C:\Windows\System32\wsl.exe','--distribution','Ubuntu-24.04','--user','user','--cd','/tmp','--exec','/usr/bin/env','-i','LC_ALL=C','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-S','-c'])
        self.assertEqual(cmd[-1].encode(),raw)
        for source,exe in ((raw+b'\n',cmd[0]),(raw,r'D:\wsl.exe')):
            with self.assertRaises(ValueError):w.command(source,exe)
    def test_environment_minimum(self):
        e={**w.EXPECTED,'GITHUB_SHA':'a'*40,'GITHUB_RUN_ID':'123','SystemRoot':r'C:\Windows','PGPASSWORD':'SYNTHETIC','DEEPSEEK_API_KEY':'SYNTHETIC','PATH':'injected'}
        safe,sha,run=w.validate_environment(e)
        self.assertEqual(safe,{'SystemRoot':r'C:\Windows','PATH':r'C:\Windows\System32'})
        for k in ('GITHUB_ACTOR_ID','GITHUB_TRIGGERING_ACTOR','GITHUB_RUN_ATTEMPT','GITHUB_REF'):
            with self.assertRaises(ValueError):w.validate_environment(dict(e,**{k:'other'}))
    def test_dependency_and_isolation_false(self):
        r=l.result(True,True,False,True,True,0,False)
        self.assertEqual(w.parse(json.dumps(r).encode()),r)
        self.assertFalse(r['prerequisites_match'])
        self.assertFalse(r['canary_allowed'])
    def test_all_match_still_readonly(self):
        r=l.result(True,True,True,True,True,10,True)
        self.assertTrue(r['prerequisites_match']);self.assertTrue(r['frozen_system_compatible'])
        self.assertFalse(r['canary_allowed']);self.assertFalse(r['heldout_allowed'])
        self.assertEqual(w.parse(json.dumps(r).encode()),r)
    def test_failclosed_values(self):
        r=l.result(True,True,True,True,True,10,True)
        for k,v in [('system_dependencies_matching',True),('system_dependencies_matching',9),('provider_calls',False),('canary_allowed',True),('prerequisites_match',False),('unexpected','private'),('isolation_verified',1),('frozen_runner_sha256','0'*64)]:
            m=copy.deepcopy(r);m[k]=v
            with self.assertRaises(ValueError):w.parse(json.dumps(m).encode())
        with self.assertRaises(ValueError):w.parse((json.dumps(r)[:-1]+',"provider_calls":0}').encode())
    def test_workflow_embeds_exact_no_credentials(self):
        f=ROOT/'general35-d3-wsl-public-preflight-lab.yml'
        if not f.is_file():f=ROOT.parents[2]/'.github/workflows/general35-d3-wsl-public-preflight-lab.yml'
        text=f.read_text()
        for name,source in [('ADAPTER','windows_adapter.py'),('PROBE','linux_probe.py')]:
            raw=base64.b64decode(re.search(name+'_B64 = "([^"]+)"',text).group(1),validate=True)
            pin=re.search(name+'_SHA = "([0-9a-f]{64})"',text).group(1)
            self.assertEqual(raw,(ROOT/source).read_bytes());self.assertEqual(hashlib.sha256(raw).hexdigest(),pin)
        self.assertIn('  workflow_dispatch:',text);self.assertIn('permissions: {}',text)
        self.assertNotIn('secrets.',text);self.assertNotIn('pull_request:',text);self.assertNotIn('push:',text);self.assertNotIn('schedule:',text)
        self.assertIn("github.ref == 'refs/heads/main'",text);self.assertIn("github.triggering_actor == github.actor",text);self.assertIn('environment: lab',text)
    def test_distro_exact(self):
        self.assertTrue(l.ubuntu_2404('ID=ubuntu\nVERSION_ID="24.04"\n'))
        self.assertFalse(l.ubuntu_2404('ID=debian\nVERSION_ID=24.04\n'))
        self.assertFalse(l.ubuntu_2404('ID=ubuntu\nVERSION_ID=22.04\n'))
        self.assertFalse(l.ubuntu_2404('ID=ubuntu\nID=debian\nVERSION_ID=24.04\n'))
    def test_fixed_system_pins(self):
        self.assertEqual(len(l.DEPS),10)
        self.assertTrue(all(re.fullmatch('[0-9a-f]{64}',x) for x in l.DEPS.values()))
        self.assertIn('io_uring_setup',l.DENY);self.assertIn('socketpair',l.DENY)
        self.assertFalse(l.dependency_match('other','0'*64))
if __name__=='__main__':unittest.main()
