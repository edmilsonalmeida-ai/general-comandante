"""Pure policy and fixture tests only; real Windows/WSL not invoked."""
import base64,copy,errno,hashlib,importlib.util,io,json,pathlib,re,stat,types,unittest
from contextlib import redirect_stdout
from unittest import mock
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
        self.assertEqual(cmd,[r'C:\Windows\System32\wsl.exe','--distribution','Ubuntu-24.04','--user','user','--cd','/tmp','--exec','/usr/bin/env','-i','LC_ALL=C','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-S','-'])
        for source,exe in ((raw+b'\n',cmd[0]),(raw,r'D:\wsl.exe')):
            with self.assertRaises(ValueError):w.command(source,exe)
    def test_launch_exact_stdin_binary(self):
        raw=(ROOT/'linux_probe.py').read_bytes()
        e={**w.EXPECTED,'GITHUB_SHA':'a'*40,'GITHUB_WORKFLOW_SHA':'a'*40,'GITHUB_RUN_ID':'123','SystemRoot':r'C:\Windows','PGPASSWORD':'SYNTHETIC'}
        fixed_path=mock.MagicMock()
        fixed_path.is_file.return_value=True
        fixed_path.resolve.return_value=fixed_path
        fixed_path.__str__.return_value=r'C:\Windows\System32\wsl.exe'
        reply=types.SimpleNamespace(returncode=0,stdout=json.dumps(l.result(True,True,True,True,True,10,True)).encode(),stderr=b'')
        flags=types.SimpleNamespace(isolated=1,dont_write_bytecode=1,no_site=1)
        with mock.patch.object(w.sys,'platform','win32'),mock.patch.object(w.sys,'flags',flags),mock.patch.dict(w.os.environ,e,clear=True),mock.patch.object(w.pathlib,'Path',return_value=fixed_path),mock.patch.object(w.subprocess,'run',return_value=reply) as sp,redirect_stdout(io.StringIO()) as capture:
            self.assertEqual(w.launch(raw),0)
        argv,kw=sp.call_args
        self.assertEqual(argv[0],w.command(raw,r'C:\Windows\System32\wsl.exe'))
        self.assertIs(kw['input'],raw)
        self.assertNotIn('stdin',kw);self.assertNotIn('shell',kw)
        self.assertEqual(kw['env'],{'SystemRoot':r'C:\Windows','PATH':r'C:\Windows\System32'})
        self.assertEqual(kw['timeout'],65)
        self.assertTrue(json.loads(capture.getvalue())['windows_transport_verified'])
    def test_environment_minimum(self):
        e={**w.EXPECTED,'GITHUB_SHA':'a'*40,'GITHUB_WORKFLOW_SHA':'a'*40,'GITHUB_RUN_ID':'123','SystemRoot':r'C:\Windows','PGPASSWORD':'SYNTHETIC','DEEPSEEK_API_KEY':'SYNTHETIC','PATH':'injected'}
        safe,sha,run=w.validate_environment(e)
        self.assertEqual(safe,{'SystemRoot':r'C:\Windows','PATH':r'C:\Windows\System32'})
        for k in ('GITHUB_ACTOR_ID','GITHUB_TRIGGERING_ACTOR','GITHUB_RUN_ATTEMPT','GITHUB_REF','GITHUB_ACTIONS','GITHUB_REPOSITORY_OWNER','RUNNER_OS','RUNNER_ARCH','GITHUB_WORKFLOW_REF','GITHUB_WORKFLOW_SHA'):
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
    def test_trusted_directory_bounds(self):
        self.assertFalse(l.trusted_file(pathlib.Path('/tmp/x'),pathlib.Path('/usr/bin')))
        self.assertFalse(l.trusted_file(pathlib.Path('/usr/bin/../bin/readelf'),pathlib.Path('/usr/bin')))
        # A mock resolved target outside the expected directory is never used.
        target=mock.MagicMock();target.is_absolute.return_value=True;target.parent=pathlib.Path('/usr/bin');target.resolve.return_value=pathlib.Path('/tmp/readelf')
        self.assertFalse(l.trusted_file(target,pathlib.Path('/usr/bin')))
    def test_bwrap_no_elevated_file_privilege(self):
        directory=pathlib.Path('/usr/bin')
        target=directory/'bwrap'
        mode={'file':stat.S_IFREG|0o755}
        def metadata(path):
            return types.SimpleNamespace(st_uid=0,st_mode=mode['file'] if path==target else stat.S_IFDIR|0o755)
        with mock.patch.object(pathlib.Path,'resolve',lambda self,strict=False:self),mock.patch.object(pathlib.Path,'lstat',metadata):
            with mock.patch.object(l.os,'getxattr',side_effect=OSError(errno.ENODATA,'absent')) as x:
                self.assertTrue(l.trusted_file(target,directory,require_no_capability=True))
                x.assert_called_once_with(target,'security.capability',follow_symlinks=False)
            for value in (b'capability',b''):
                with mock.patch.object(l.os,'getxattr',return_value=value):
                    self.assertFalse(l.trusted_file(target,directory,require_no_capability=True))
            with mock.patch.object(l.os,'getxattr',side_effect=OSError(errno.EACCES,'denied')):
                self.assertFalse(l.trusted_file(target,directory,require_no_capability=True))
            for bit in (stat.S_ISUID,stat.S_ISGID):
                mode['file']=stat.S_IFREG|0o755|bit
                with mock.patch.object(l.os,'getxattr',side_effect=OSError(errno.ENODATA,'absent')) as x:
                    self.assertFalse(l.trusted_file(target,directory,require_no_capability=True))
                    self.assertFalse(l.trusted_file(target,directory))
                    x.assert_not_called()
    def test_fixed_system_pins(self):
        self.assertEqual(len(l.DEPS),10)
        self.assertTrue(all(re.fullmatch('[0-9a-f]{64}',x) for x in l.DEPS.values()))
        self.assertIn('io_uring_setup',l.DENY);self.assertIn('socketpair',l.DENY)
        self.assertFalse(l.dependency_match('other','0'*64))
if __name__=='__main__':unittest.main()
