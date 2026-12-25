import io, json, os, stat, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
import archive_verify as g

def package(files=None,manifest=None,props=None):
    entries=dict(g.FILES if files is None else files)
    entries[g.MANIFEST]=g.canonical(g.expected_manifest()) if manifest is None else manifest
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in entries.items():
            if props and name==props[0]:
                i=zipfile.ZipInfo(name);i.create_system=3;i.external_attr=props[1];z.writestr(i,data)
            else:z.writestr(name,data)
    return b.getvalue()
class TestArchive(unittest.TestCase):
    def verify(self,raw):return g.verify_bytes(raw,g.digest(raw))
    def deny(self,raw,reason):
        with self.assertRaisesRegex(g.Refused,reason):self.verify(raw)
    def test_fixed_fixture_no_extract_or_exec(self):
        r=self.verify(package())
        self.assertEqual(r["status"],"SYNTHETIC_ARCHIVE_VERIFIED")
        for flag in ("extracted","executed","windows_verified","operational_go"):self.assertIs(r[flag],False)
    def test_external_pin_required(self):
        with self.assertRaisesRegex(g.Refused,"ARCHIVE_PIN"):g.verify_bytes(package(),"0"*64)
    def test_archive_malformed_or_too_large(self):
        self.deny(b"NOT ZIP","ARCHIVE_FORMAT")
        self.deny(b"x"*(g.MAX_ARCHIVE+1),"ARCHIVE_SIZE")
    def test_windows_path_deny_and_alias(self):
        for value in ("../safe.json","fixtures/../status.json","/fixtures/status.json","C:/abc","fixtures\\status.json","fixtures//status.json","fixtures/status.json.","fixtures/status.json ","CON.json","fixtures/NUL","fixtures/LPT9.txt","fixtures/é.json","fixtures/x\n.json"):
            with self.subTest(value=value),self.assertRaisesRegex(g.Refused,"WINDOWS_PATH"):g.safe_name(value)
        files={"fixtures/timeline.json":b"x","FIXTURES/TIMELINE.JSON":b"x"}
        self.deny(package(files),"WINDOWS_ALIAS")
    def test_member_count_exact_allowlist(self):
        self.deny(package({**g.FILES,"clinical.json":b"x"}),"FILE_COUNT")
        bad={"fixtures/timeline.json":g.FILES["fixtures/timeline.json"],"runtime/script.py":b"x"}
        self.deny(package(bad),"FILE_SET")
    def test_symlink_and_windows_reparse_rejected(self):
        n="fixtures/timeline.json"
        for attr in ((stat.S_IFLNK|0o777)<<16,(stat.S_IFREG|0o600)<<16|0x400,(stat.S_IFDIR|0o700)<<16):
            self.deny(package(props=(n,attr)),"NONREGULAR_MEMBER")
    def test_modified_fixture_rejected_even_when_zip_repinned(self):
        self.deny(package({**g.FILES,"fixtures/timeline.json":b'{"classification":"synthetic","event":"different"}'}),"FIXTURE_CONTENT")
    def test_manifest_no_free_text_or_type_coercion(self):
        for obj in ({**g.expected_manifest(),"operational_go":0},{**g.expected_manifest(),"clinical_approval":False},{**g.expected_manifest(),"scope":"PRODUCTION"}):
            self.deny(package(manifest=g.canonical(obj)),"MANIFEST_CONTRACT")
        self.deny(package(manifest=b'{"schema":"a","schema":"b"}'),"DUPLICATE_MANIFEST_FIELD")
    def test_member_limit_and_ratio(self):
        self.deny(package({**g.FILES,"fixtures/timeline.json":b"x"*(g.MAX_MEMBER+1)}),"MEMBER_BOUND")
        self.deny(package({**g.FILES,"fixtures/timeline.json":b"x"*8000}),"MEMBER_RATIO")
    def test_archive_snapshot_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/g.NAME;raw=package();p.write_bytes(raw)
            res=subprocess.run([sys.executable,"-B",str(Path(g.__file__).resolve()),"--fixture",str(p),"--sha256",g.digest(raw)],capture_output=True,text=True,check=False)
            self.assertEqual(res.returncode,0);self.assertEqual(json.loads(res.stdout)["status"],"SYNTHETIC_ARCHIVE_VERIFIED")
            self.assertEqual(list(Path(d).iterdir()),[p])
            p.rename(p.with_name("HORUS_PRIVATE.zip"))
            with self.assertRaisesRegex(g.Refused,"SYNTHETIC_FILE_REQUIRED"):g.read_snapshot(str(Path(d)/"HORUS_PRIVATE.zip"))
    def test_links_and_nonregular_snapshot(self):
        if os.name!="posix":self.skipTest("POSIX fixture links")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/g.NAME;target=Path(d)/"target.zip";target.write_bytes(package())
            p.symlink_to(target)
            with self.assertRaisesRegex(g.Refused,"SYNTHETIC_FILE_REQUIRED"):g.read_snapshot(str(p))
            p.unlink();os.link(target,p)
            with self.assertRaisesRegex(g.Refused,"ARCHIVE_FILE"):g.read_snapshot(str(p))
            p.unlink();os.mkfifo(p)
            with self.assertRaisesRegex(g.Refused,"ARCHIVE_FILE"):g.read_snapshot(str(p))
if __name__=="__main__":unittest.main()
