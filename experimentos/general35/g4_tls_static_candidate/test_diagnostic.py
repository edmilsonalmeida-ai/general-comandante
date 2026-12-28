import tempfile, unittest, ssl, subprocess, sys, json
from pathlib import Path
from types import SimpleNamespace as NS
import diagnostic as d
def fail(): raise RuntimeError("PRIVATE_should_not_escape")
class Tests(unittest.TestCase):
    def test_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);root=p/"venv";root.mkdir();ca=root/"cacert.pem";ca.write_bytes(b"fixture")
            ok=dict(load_driver=lambda:NS(pq=NS(version=lambda:180004)),load_certifi=lambda:(NS(where=lambda:str(ca)),"2026.10.23"),prefix=root,context_factory=lambda **k:NS(check_hostname=True,verify_mode=ssl.CERT_REQUIRED,keylog_filename=None))
            outside=p/"outside.pem";outside.write_bytes(b"fixture")
            cases=[
                ("TLS_STATIC_PREREQUISITES_MATCH_ONLY",{}),
                ("PSYCOPG_IMPORT_REFUSED",dict(load_driver=fail)),
                ("LIBPQ_VERSION_UNPROVEN",dict(load_driver=lambda:NS(pq=NS(version=fail)))),
                ("LIBPQ_VERSION_REFUSED",dict(load_driver=lambda:NS(pq=NS(version=lambda:169999)))),
                ("LIBPQ_VERSION_REFUSED",dict(load_driver=lambda:NS(pq=NS(version=lambda:True)))),
                ("CERTIFI_IMPORT_OR_METADATA_REFUSED",dict(load_certifi=fail)),
                ("CERTIFI_VERSION_REFUSED",dict(load_certifi=lambda:(NS(where=lambda:str(ca)),"old"))),
                ("CA_OUTSIDE_INTERPRETER",dict(load_certifi=lambda:(NS(where=lambda:str(outside)),"2026.10.23"))),
                ("PYTHON_CA_PARSE_REFUSED",dict(context_factory=ssl.create_default_context)),
                ("PYTHON_CA_CONTEXT_REFUSED",dict(context_factory=lambda **k:NS(check_hostname=False,verify_mode=ssl.CERT_REQUIRED,keylog_filename=None))),
                ("PYTHON_CA_CONTEXT_REFUSED",dict(context_factory=lambda **k:NS(check_hostname=True,verify_mode=ssl.CERT_REQUIRED,keylog_filename="private"))),
            ]
            for want,delta in cases:
                with self.subTest(want=want,delta=list(delta)):
                    args=dict(ok);args.update(delta);r=d.diagnose(**args)
                    self.assertEqual(r,d.result(want));self.assertNotIn("PRIVATE",str(r))
            ca.unlink();self.assertEqual(d.diagnose(**ok),d.result("CA_FILE_UNPROVEN"))
    def test_linux_entrypoint_denied(self):
        if sys.platform=="win32": self.skipTest("fixture is for non-host refusal")
        proc=subprocess.run([sys.executable,"-I","-B",str(Path(d.__file__))],capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,1)
        self.assertEqual(json.loads(proc.stdout),d.result("NATIVE_CONTEXT_REFUSED"))
        self.assertEqual(proc.stderr,b"")
if __name__=="__main__": unittest.main()
