"""Fixture tests execute the exact sanitized parser embedded in the host workflow."""
import json
import os
import pathlib
import subprocess
import sys
import textwrap
import unittest

FLOW = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/general35-host-auth-lab.yml"
SCRIPT = textwrap.dedent(FLOW.read_text(encoding="utf-8").split("python3 - <<'PY'\n", 1)[1].rsplit("\n          PY", 1)[0])
TLS = "SSL connection (protocol: TLSv1.3, cipher: TLS_AES_256_GCM_SHA384, compression: off, ALPN: postgresql)"
ROLE = dict(role_matches=True, session_matches=True, database_matches=True, transaction_read_only=True, default_read_only=True, login_restricted=True, backend_ssl_row=True, backend_ssl=False)
PRIVATE_LINE = "You are connected to database synthetic_private_db as user synthetic_private_user on host synthetic_private_host."
class HostTlsGateTests(unittest.TestCase):
    def run_parser(self, lines, expected):
        result = subprocess.run([sys.executable, "-c", SCRIPT], env={**os.environ, "LAB_SAFE_REPORT":"\n".join(lines), "LAB_POOLER_FLAG":"false"}, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertNotIn("synthetic_private_", result.stdout + result.stderr)
        self.assertNotIn("TLS_AES_", result.stdout + result.stderr)
        return result.stdout
    def test_proxy_tls12_and13(self):
        for proto in ("TLSv1.2","TLSv1.3"):
            with self.subTest(proto=proto):
                result=json.loads(self.run_parser([PRIVATE_LINE,TLS.replace("TLSv1.3",proto),json.dumps(ROLE)],0))
                self.assertTrue(result["client_tls_confirmed"])
                self.assertFalse(result["backend_ssl"])
                self.assertFalse(result["binding_proven"])
                self.assertEqual(result["provider_calls"],0)
    def test_no_client_tls_fails_even_if_backend_ssl_true(self):
        self.run_parser([PRIVATE_LINE,json.dumps(dict(ROLE,backend_ssl=True))],1)
    def test_reject_malformed_and_duplicate_evidence(self):
        for lines in ([TLS.replace("TLSv1.3","TLSv1.0"),json.dumps(ROLE)],
                      [TLS.replace("TLS_AES_256_GCM_SHA384",""),json.dumps(ROLE)],
                      [TLS,TLS,json.dumps(ROLE)],
                      [TLS,json.dumps(ROLE),json.dumps(ROLE)],
                      [TLS,json.dumps(ROLE)[:-1]+',"role_matches":true}'],
                      [TLS,'{invalid json}'],
                      [TLS,json.dumps(dict(ROLE,backend_ssl=0))],
                      ['GSSAPI encrypted connection',json.dumps(ROLE)]):
            with self.subTest(lines=lines): self.run_parser([PRIVATE_LINE,*lines],1)
    def test_composed_gate_rejects_every_required_sql_predicate(self):
        for field in ROLE:
            if field == "backend_ssl": continue
            with self.subTest(field=field):
                self.run_parser([PRIVATE_LINE,TLS,json.dumps(dict(ROLE,**{field:False}))],1)
    def test_reject_unexpected_key(self):
        self.run_parser([PRIVATE_LINE,TLS,json.dumps(dict(ROLE,secret="synthetic_private_secret"))],1)
if __name__ == "__main__": unittest.main()
