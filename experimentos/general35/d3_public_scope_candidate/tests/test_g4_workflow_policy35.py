"""Verify inactive workflow syntax/pins without invoking its host code."""
import hashlib,json,os,textwrap,unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from core import d3_github_approval_review35 as a

class Test(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).resolve().parents[4]
        self.path=self.root/'.github/workflows/general35-p2-d3-public-scope-lab.yml'
        self.text=self.path.read_text(encoding='utf-8')
        self.header,code=self.text.split('        run: |\n',1)
        self.ns={'__name__':'fixture'}
        exec(compile(textwrap.dedent(code),'g4-bootstrap-fixture','exec'),self.ns)
    def test_manual_owner_gate_only(self):
        self.assertEqual(self.header.count('  workflow_dispatch:'),1)
        self.assertNotIn('  push:',self.header);self.assertNotIn('  pull_request:',self.header)
        self.assertNotIn('  schedule:',self.header);self.assertIn('permissions: {}',self.header)
        self.assertIn('environment: lab',self.header)
        self.assertIn('runs-on: [self-hosted, Windows, X64, general-lab]',self.header)
        for exact in ("github.ref == 'refs/heads/main'","github.actor_id == '334182461'","github.run_attempt == '1'"):
            self.assertIn(exact,self.header)
        self.assertEqual(self.header.count('# D3_SCOPE_SHA256='+a.scope_pin()),1)
        self.assertEqual(self.ns['WORKFLOW_REF'],a.REPO+'/'+a.PATH+'@refs/heads/main')
    def test_exact_source_map_and_bundle(self):
        files=self.ns['FILES'];mapping=self.ns['SOURCE_MAP']
        self.assertEqual(len(files),91);self.assertEqual(len(files),len(set(files)))
        paths=[self.root/mapping.get(f,f) for f in files]
        self.assertEqual(len(paths),len(set(paths)))
        self.assertTrue(all(p.is_file() and p.resolve()==p for p in paths))
        actual=hashlib.sha256(b''.join(hashlib.sha256(p.read_bytes()).digest() for p in paths)).hexdigest()
        self.assertEqual(actual,self.ns['PIN'])
        for f in ('core/d3_possession_review35.py','scripts/general35_g4_possession_actor_cli.py','scripts/general35_g4_possession_windows.py','scripts/general35_g4_native_preflight.py'):
            self.assertTrue(mapping[f].startswith('experimentos/general35/d3_public_scope_candidate/'))
    def test_signed_manifest_boundary(self):
        self.assertEqual(self.ns['SOURCE_MAP']['core/g4_signed_tls_probe.py'],'experimentos/general35/g4_signed_tls_candidate/tls_probe.py')
        self.assertIn("tls.reopen_client_root()",self.text)
        self.assertEqual(self.text.count("tls.tree_digests(scope,snap)==digests"),2)
        self.assertIn('tls.hold_client_dlls(scope,dlls)',self.text)
        self.assertIn('selected_ci_predicates_unchanged',self.text)
        self.assertIn('"SIGNED_RUNTIME"',self.text)
    def test_tls_ambient_refused_before_context(self):
        for key in ("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR","REQUESTS_CA_BUNDLE","CURL_CA_BUNDLE"):
            with patch.dict(os.environ,{key:'fixture'},clear=True),patch.object(self.ns['ssl'],'create_default_context') as ctx:
                with self.assertRaises(PermissionError):self.ns['direct_client']()
                ctx.assert_not_called()
    def test_receipt_no_effect_only(self):
        good=dict(status='G4_NATIVE_NO_EFFECT_PREFLIGHT_ONLY',prospective_bindings_verified=7,
          possession_receipt_sha256='a'*64,review_sha256='b'*64,approval_transport_sha256='c'*64,
          lease_released=True,carry_unchanged=True,historical_preserved=77,gen2_receipts_preserved=267,
          session_opened=False,dispatch_authorized=False,durable_fence_proven=False,actual_get_calls=0,
          provider_calls=0,writes=0,paid_usd=0,operational_go=False)
        parse=self.ns['parse']
        self.assertEqual(parse(SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(good).encode()))[0],good)
        for field,value in [('session_opened',True),('dispatch_authorized',True),('provider_calls',1),('writes',1),('prospective_bindings_verified',6)]:
            with self.assertRaises(PermissionError):parse(SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(dict(good,**{field:value})).encode()))
        self.assertEqual(parse(SimpleNamespace(returncode=1,stderr=b'',stdout=b'G4_NATIVE_PREFLIGHT_STOP APPROVAL RECONCILE_READ_ONLY\n')),(None,'APPROVAL'))
if __name__=='__main__':unittest.main()
