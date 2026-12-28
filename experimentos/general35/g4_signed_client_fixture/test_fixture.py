import tempfile,unittest,zipfile
from pathlib import Path
from fixture import observe_archive
class Tests(unittest.TestCase):
    def case(self,rows):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/'test.zip'
            with zipfile.ZipFile(p,'w') as z:
                for n,b in rows:z.writestr(n,b)
            result=observe_archive(p)
            self.assertEqual(len(list(root.iterdir())),1)
            return result
    def test_known_root_and_crc(self):
        x=self.case([('pgsql/bin/libpq.dll',b'fixture'),('pgsql/bin/postgres.exe',b'ignore'),('pgAdmin 4/runtime/libpq.dll',b'decoy')])
        self.assertEqual(x['status'],'ARCHIVE_CLIENT_LAYOUT_AND_CRC_MATCH_ONLY');self.assertEqual(x['dll_count'],1)
    def test_alternative_known_root(self):
        self.assertEqual(self.case([('bin/libpq.dll',b'x')])['status'],'ARCHIVE_CLIENT_LAYOUT_AND_CRC_MATCH_ONLY')
    def test_unknown_root(self):
        self.assertEqual(self.case([('unexpected/bin/libpq.dll',b'x')])['status'],'CLIENT_ROOT_UNPROVEN')
    def test_duplicate(self):
        self.assertEqual(self.case([('pgsql/bin/libpq.dll',b'x'),('pgsql/bin/LIBPQ.DLL',b'y')])['status'],'CLIENT_ROOT_UNPROVEN')
    def test_zip64_directory(self):
        from unittest.mock import patch
        with patch.object(zipfile,"ZIP_FILECOUNT_LIMIT",1):
            result=self.case([("pgsql/bin/libpq.dll",b"x"),("pgsql/bin/libcrypto.dll",b"y")])
        self.assertEqual(result["status"],"ARCHIVE_CLIENT_LAYOUT_AND_CRC_MATCH_ONLY")
    def test_other_dll_duplicate(self):
        self.assertEqual(self.case([('pgsql/bin/libpq.dll',b'x'),('pgsql/bin/other.dll',b'y'),('pgsql/bin/OTHER.DLL',b'z')])['status'],'NAME_REFUSED')
if __name__=='__main__':unittest.main()
