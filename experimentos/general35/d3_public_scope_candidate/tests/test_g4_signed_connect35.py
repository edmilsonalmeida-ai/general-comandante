"""Offline structural parity of scoped connector; no Windows/DB action."""
import ast,unittest,inspect
from pathlib import Path
from scripts import general35_g4_signed_connect as n
from scripts import general35_session_lab as old
class Test(unittest.TestCase):
    def test_connection_contract_parity(self):
        def connect_kwargs(fn):
            calls=[x for x in ast.walk(ast.parse(inspect.getsource(fn))) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=="connect" and isinstance(x.func.value,ast.Name) and x.func.value.id=="psycopg"]
            self.assertEqual(len(calls),1)
            return ast.dump(calls[0],include_attributes=False)
        self.assertEqual(connect_kwargs(n.connect_host),connect_kwargs(old.connect_host))
        self.assertEqual(n.HOST_PIN,old.HOST_PIN)
    def test_runtime_signed_probe_not_connection(self):
        p=ast.parse(n.VERIFY_PROBE)
        self.assertFalse(any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr in ("connect","execute","cursor","commit","rollback") for x in ast.walk(p)))
        self.assertIn("==180007",n.VERIFY_PROBE)
        self.assertIn("==client/'libpq.dll'",n.VERIFY_PROBE)
    def test_boot_isolated_and_exact(self):
        code=inspect.getsource(n.boot)
        self.assertIn("sys.flags.no_site==1",code)
        self.assertIn("sys.path.append(str(legacy))",code)
        self.assertNotIn("site.main()",code)
        self.assertIn('version("cryptography")=="51.0.1"',code)
        self.assertIn('os.environ.pop("PGHOST")',code)
        self.assertIn('return launch(workflow_id,source_sha,code_pin)',code)
    def test_wrong_platform_refused_before_host(self):
        from unittest.mock import patch
        import os,contextlib,io
        with patch.dict(os.environ,{"PGHOST":"fixture","PGPASSWORD":"fixture"},clear=True),patch.object(n.sys,"platform","linux"),patch.object(n,"Native") as api:
            sink=io.StringIO()
            with contextlib.redirect_stdout(sink):self.assertEqual(n.boot("1","a"*64,"b"*64),1)
            self.assertEqual(sink.getvalue().strip(),"G4_NATIVE_PREFLIGHT_STOP SIGNED_RUNTIME RECONCILE_READ_ONLY")
            api.assert_not_called()
if __name__=='__main__':unittest.main()
