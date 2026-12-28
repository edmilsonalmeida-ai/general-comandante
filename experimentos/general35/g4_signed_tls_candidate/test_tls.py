import ast,unittest
from unittest.mock import patch
import tls_probe as n
class Test(unittest.TestCase):
    def test_manifest_shape(self):
        d={str(i):"0"*64 for i in range(773)}
        self.assertEqual(len(n.manifest_digest(d)),64)
        self.assertNotEqual(n.manifest_digest(d),n.MANIFEST)
        for x in ({}, {"a":"x"},dict(d,other="0"*64)):
            with self.assertRaises(ValueError):n.manifest_digest(x)
    def test_ci_selected_states(self):
        self.assertEqual(n.enforce_predicates(1,4,0,8,0x405),(1,0x405))
        for flags in (0,6,12,20,132):
            with self.assertRaises(ValueError):n.enforce_predicates(1,4,0,8,flags)
    def test_probe_ast(self):
        astree=ast.parse(n.PROBE)
        calls=[x for x in ast.walk(astree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute)]
        connects=[x for x in calls if x.func.attr=="connect" and isinstance(x.func.value,ast.Name) and x.func.value.id=="psycopg"]
        self.assertEqual(len(connects),1)
        k={x.arg:ast.literal_eval(x.value) for x in connects[0].keywords if x.arg not in ("host","password")}
        self.assertEqual(k["sslmode"],"verify-full")
        self.assertEqual(k["sslrootcert"],"system")
        self.assertEqual(k["channel_binding"],"require")
        self.assertEqual(k["gssencmode"],"disable")
        self.assertIn("default_transaction_read_only=on",k["options"])
        self.assertTrue(k["autocommit"])
        self.assertFalse(any(c.func.attr in ("execute","executemany","cursor","commit","rollback","transaction") for c in calls))
    def test_no_creation_entry(self):
        import inspect
        t=ast.parse(inspect.getsource(n.reopen_client_root))
        self.assertFalse(any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr in ("create_directory","mkdir","create_database","unlink","write_text","write_bytes") for x in ast.walk(t)))
    def test_valid_native_integer_flags(self):
        # Reproduces old strict require(int(1)) fault; normal CPython flags are integer.
        with self.assertRaises(ValueError):n.require(1)
        n.require(n.context_ok("win32",(3,11),8,1,1,1))
        for args in (("linux",(3,11),8,1,1,1),("win32",(3,11),8,0,1,1),
                     ("win32",(3,11),8,1,0,1),("win32",(3,11),8,1,1,0),
                     ("win32",(3,11),8,True,1,1),("win32",(3,10),8,1,1,1)):
            with self.subTest(args=args):self.assertFalse(n.context_ok(*args))
    def test_platform_refused(self):
        if n.sys.platform!="win32":
            with self.assertRaises(ValueError):n.run()
if __name__=="__main__":unittest.main()
