"""Reason-only diagnostics; no native Windows access, storage or permissions."""
import os, subprocess, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from core import p2_windows_acl35 as acl
from core import p2_windows_filesystem35 as fs
from test_p2_windows_acl35 import sample,ace,USER,OTHER
from test_p2_windows_filesystem35 import token

class DiagnosticTests(unittest.TestCase):
    def check(self,reason,action):
        with self.assertRaises(PermissionError) as e:action()
        self.assertEqual(fs.diagnostic_reason(e.exception),reason)
        self.assertNotIn(USER,str(e.exception))
        self.assertNotIn(OTHER,str(e.exception))

    def test_acl_reasons_without_raw_values(self):
        for reason,mutate in [
            ('ACL_ANCESTOR_MUTABLE_ALLOW',lambda d:d['dirs'][0]['aces'].append(ace(OTHER,2,0))),
            ('ACL_ANCESTOR_OWNER',lambda d:d['dirs'][0].update(owner=OTHER)),
            ('ACL_LEAF_OWNER',lambda d:d['dirs'][-1].update(owner=OTHER)),
            ('ACL_LEAF_ATTRIBUTES',lambda d:d['dirs'][-1].update(attributes=0x410)),
            ('ACL_LEAF_UNTRUSTED_ALLOW',lambda d:d['dirs'][-1]['aces'].append(ace(OTHER,1,3))),
            ('ACL_CURRENT_DIRECTORY_RIGHTS',lambda d:d['dirs'][-1].update(aces=[ace(acl.ADMIN)])),
            ('ACL_CURRENT_FILE_INHERITANCE',lambda d:d['dirs'][-1].update(aces=[ace(USER,0x1f01ff,0)])),
            ('ACL_LEAF_DENY',lambda d:d['dirs'][-1]['aces'].append(ace(USER,0x1f01ff,3,'deny'))),
            ('ACL_TARGET_EXISTS',lambda d:d.update(present_targets=[acl.JOURNAL])),
            ('ACL_DACL_MISSING',lambda d:d['dirs'][-1].update(dacl_present=False)),
            ('ACL_PROFILE_MISMATCH',lambda d:d.update(env_local=r'C:\Other\AppData\Local')),
            ('ACL_VOLUME_POLICY',lambda d:d['volume'].update(type='Network')),
        ]:
            d=sample();mutate(d)
            with self.subTest(reason=reason):self.check(reason,lambda:acl.verify_observation(d))

    def test_ps_exact_marker_allowlist_and_no_passthrough(self):
        for reason in acl.PS_REASONS:
            for newline in (b'\n',b'\r\n'):
                p=SimpleNamespace(returncode=2,stderr=b'P2_ACL_PS_STOP '+reason.encode()+newline,stdout=b'raw')
                self.check(reason,lambda:acl._check_ps_output(p))
        for stderr in (b'P2_ACL_PS_STOP ACL_PS_PROFILE\nprivate',b'private opaque ACL_PS_PROFILE\n',
                       b'P2_ACL_PS_STOP UNKNOWN_PATH\n',b''):
            p=SimpleNamespace(returncode=2,stderr=stderr,stdout=b'')
            self.check('ACL_PS_EXECUTION',lambda:acl._check_ps_output(p))
        self.check('ACL_PS_OUTPUT',lambda:acl._check_ps_output(SimpleNamespace(
            returncode=0,stderr=b'warning',stdout=b'opaque')))

    def test_token_reasons_precise(self):
        for reason,mutate in [
            ('FS_THREAD_TOKEN',lambda t:t.update(thread_impersonating=True)),
            ('FS_TOKEN_DEFAULT_DACL',lambda t:t.update(dacl_present=False)),
            ('FS_TOKEN_UNTRUSTED_ALLOW',lambda t:t['aces'].append(ace(OTHER,1,0))),
            ('FS_TOKEN_DENY',lambda t:t['aces'].append(ace(USER,1,0,'deny'))),
            ('FS_TOKEN_CURRENT_RIGHTS',lambda t:t.update(aces=[ace(USER,1,0)])),
        ]:
            t=token();mutate(t)
            with self.subTest(reason=reason):self.check(reason,lambda:fs.verify_default_dacl(t))

    def test_unknown_exception_text_never_a_reason(self):
        self.assertEqual(acl.diagnostic_reason(RuntimeError('ACL_PS_PROFILE raw')), 'ACL_UNKNOWN')
        self.assertEqual(fs.diagnostic_reason(RuntimeError('ACL_PS_PROFILE raw')), 'FS_UNKNOWN')
        self.assertEqual(acl.diagnostic_reason(acl.AclStop('raw private path')), 'ACL_UNKNOWN')
        self.assertEqual(fs.diagnostic_reason(fs.FsStop('raw private path')), 'FS_UNKNOWN')
        self.assertNotIn('raw',str(acl.AclStop('raw private path')))

    def test_mock_native_stage_refusal_propagates_only_reason(self):
        # This is a fixture, not a Windows API execution.
        fake=SimpleNamespace(token=token)
        with patch.object(fs.sys,'platform','win32'),patch.object(fs.sys,'flags',SimpleNamespace(isolated=True,dont_write_bytecode=True)),patch.dict(os.environ,{'LOCALAPPDATA':r'C:\Users\User\AppData\Local'}),patch.object(fs,'Win32',return_value=fake):
            with patch.object(acl,'native_preflight',side_effect=acl.AclStop('ACL_ANCESTOR_MUTABLE_ALLOW')):
                self.check('ACL_ANCESTOR_MUTABLE_ALLOW',fs.native_filesystem_preflight)
            with patch.object(acl,'native_preflight',side_effect=RuntimeError('private path secret')):
                self.check('ACL_EFFECTIVE_ACCESS',fs.native_filesystem_preflight)

    def test_actual_non_windows_entry_fixed_stdout_stderr(self):
        root=Path(__file__).resolve().parents[1]
        code=('import sys,runpy;sys.path.insert(0,sys.argv[1]);'
              'runpy.run_module("core.p2_windows_filesystem35",run_name="__main__")')
        proc=subprocess.run([sys.executable,'-I','-B','-c',code,str(root)],
                            capture_output=True,timeout=10)
        self.assertNotEqual(proc.returncode,0)
        self.assertEqual(proc.stdout,b'')
        self.assertEqual(proc.stderr,b'P2_WINDOWS_FS_STOP_READ_ONLY reason=FS_PLATFORM\n')

if __name__=='__main__':unittest.main()
