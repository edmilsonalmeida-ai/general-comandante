import unittest,hashlib,tempfile,zipfile,struct
from pathlib import Path
from unittest.mock import patch
from fixture import verify,extract_client,url,bounded_directory
class Tests(unittest.TestCase):
    def test_pin(self):
        b=b'fixture';pin=('test.whl',hashlib.blake2b(b,digest_size=32).hexdigest(),hashlib.sha256(b).hexdigest(),len(b))
        self.assertTrue(verify(pin,b));self.assertFalse(verify(pin,b+b'!'));self.assertFalse(verify(pin,b'wrong!'));self.assertTrue(url(pin).startswith('https://files.pythonhosted.org/packages/'))
    def test_extract_only_client(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'test.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('pgsql/bin/libpq.dll','fixture');z.writestr('pgsql/bin/postgres.exe','not extracted');z.writestr('pgsql/bin/../../outside.dll','not extracted')
            dest,n=extract_client(p,root,3)
            self.assertEqual(n,1);self.assertEqual([x.name for x in dest.iterdir()],['libpq.dll'])
    def test_duplicate_casefold_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'test.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('pgsql/bin/libpq.dll','fixture');z.writestr('pgsql/bin/LIBPQ.DLL','duplicate')
            with self.assertRaises(ValueError):extract_client(p,root,2)
    def test_zip64_even_without_sentinel(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'test.zip'
            with patch.object(zipfile,'ZIP_FILECOUNT_LIMIT',1),zipfile.ZipFile(p,'w') as z:z.writestr('pgsql/bin/libpq.dll','x');z.writestr('pgsql/bin/other.dll','y')
            self.assertEqual(bounded_directory(p,2),2)
            raw=bytearray(p.read_bytes());loc=raw.rfind(b'PK\x06\x07');self.assertGreater(loc,0)
            offset=struct.unpack_from('<Q',raw,loc+8)[0]
            struct.pack_into('<Q',raw,offset+24,99999);struct.pack_into('<Q',raw,offset+32,99999)
            p.write_bytes(raw)
            with self.assertRaises(ValueError):bounded_directory(p,2)
    def test_exact_count(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('pgsql/bin/libpq.dll','x')
            with self.assertRaises(ValueError):bounded_directory(p,2)
if __name__=='__main__':unittest.main()
