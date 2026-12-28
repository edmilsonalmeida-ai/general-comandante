import unittest,tempfile,pathlib,zipfile,hashlib
from unittest.mock import patch
import native_client as n
class Test(unittest.TestCase):
    def test_names(self):
        for name in ("..","x:evil","CON.txt","x ","a/b","\\x"):
            with self.subTest(name=name),self.assertRaises(ValueError):n.checked_name(name)
        for name in ("GMT+1","metadata.json","LICENSE"):n.checked_name(name)
    def test_inherited(self):
        sid="S-1-5-21-1-2-3-1001"
        ace=lambda sid,mask,flags:dict(kind="allow",sid=sid,mask=mask,flags=flags)
        row=dict(owner=sid,dacl_present=True,protected=False,aces=[ace(sid,n.s.MODIFY,16),ace(n.a.SYSTEM,n.a.FILE_ALL_ACCESS,16)])
        n.validate_inherited(row,sid,False)
        for bad in (dict(row,owner=n.a.ADMIN),dict(row,protected=True),dict(row,aces=[*row["aces"],ace(n.a.ADMIN,1,0)]),dict(row,aces=[ace(sid,n.s.MODIFY,3),row["aces"][1]])):
            with self.assertRaises(ValueError):n.validate_inherited(bad,sid,False)
    def test_wheel_unpack(self):
        for malicious in (None,'psycopg/../escape.py','psycopg/hook.pth','psycopg/lib.dll','psycopg/__INIT__.py','other/x.py'):
            with self.subTest(malicious=malicious),tempfile.TemporaryDirectory() as d:
                root=pathlib.Path(d); wheels=[];pins=[]
                for name,ver in zip(('psycopg','typing_extensions','tzdata','certifi'),('3.3.11','4.16.0','2026.6','2026.10.23')):
                    w=root/(name+'.whl');wheels.append(w)
                    with zipfile.ZipFile(w,'w') as z:
                        z.writestr(name+'.py' if name=='typing_extensions' else name+'/__init__.py','')
                        z.writestr(name+'-'+ver+'.dist-info/METADATA','sample')
                        z.writestr(name+'-'+ver+'.dist-info/RECORD','')
                        if malicious and name=='psycopg':z.writestr(malicious,'x')
                    b=w.read_bytes();pins.append((w.name,hashlib.blake2b(b,digest_size=32).hexdigest(),hashlib.sha256(b).hexdigest(),len(b)))
                with patch.object(n,'PINS',tuple(pins)):
                    if malicious:
                        with self.assertRaises(ValueError):n.unpack_pure(wheels,root)
                    else:self.assertTrue(n.unpack_pure(wheels,root).is_dir())
    def test_ci_predicates(self):
        self.assertEqual(n.enforce_predicates(1,4,0,8,0x405),(1,0x405))
        for args in ((0,4,0,8,4),(2,4,0,8,4),(True,4,0,8,4),(1,1,0,8,4),(1,4,-1,8,4),(1,4,0,0,4),(1,4,0,8,0),(1,4,0,8,6),(1,4,0,8,12),(1,4,0,8,20),(1,4,0,8,132)):
            with self.subTest(args=args),self.assertRaises(ValueError):n.enforce_predicates(*args)
    def test_platform(self):
        if n.sys.platform!="win32":
            with self.assertRaises(ValueError):n.run()
if __name__=='__main__':unittest.main()
