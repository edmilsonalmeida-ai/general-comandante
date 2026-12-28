"""Synthetic archive and resume contract tests; no host commands."""
import io,hashlib,tarfile,unittest
from unittest.mock import patch
from core import d3_debian_resume35 as r
from core import d3_debian_install_policy as p
def fixture(extra=(),*,devices=None):
    out=io.BytesIO()
    entries=[("etc","dir",None),("dev","dir",None),("etc/os-release","file",b"ID=debian\nVERSION_ID=13\n"),
             ("etc/wsl.conf","file",b"old"),("etc/wsl-distribution.conf","file",b"old"),
             ("usr/share/man/man3/Locale::gettext.3pm.gz","file",b"man"),
             ("var/lib/dpkg/info/libc6:amd64.shlibs","file",b"info"),
             ("ordinary","file",b"preserve"),("devlink","symlink","/dev/null"),*extra]
    with tarfile.open(fileobj=out,mode="w:gz",format=tarfile.GNU_FORMAT) as tar:
        for name,kind,value in entries:
            q=tarfile.TarInfo("./"+name);q.uid=10;q.gid=20;q.mode=0o640;q.mtime=123
            if kind=="dir":q.type=tarfile.DIRTYPE;tar.addfile(q)
            elif kind=="file":q.size=len(value);tar.addfile(q,io.BytesIO(value))
            elif kind=="hard":q.type=tarfile.LNKTYPE;q.linkname=value;tar.addfile(q)
            elif kind=="fifo":q.type=tarfile.FIFOTYPE;tar.addfile(q)
            else:q.type=tarfile.SYMTYPE;q.linkname=value;tar.addfile(q)
        for name,(major,minor) in (r.DEVICES if devices is None else devices).items():
            q=tarfile.TarInfo("./"+name);q.type=tarfile.CHRTYPE;q.devmajor=major;q.devminor=minor;q.mode=0o666;tar.addfile(q)
    out.seek(0);return out
class Resume(unittest.TestCase):
    def test_exact_narrow_transform(self):
        out=r.BoundedBuffer();metadata=r.derive(fixture(),out)
        self.assertEqual(metadata["allowed_devices_omitted"],8)
        self.assertTrue(metadata["debian13_verified"]);self.assertEqual(metadata["source_colon_count"],2)
        expected=["usr/share/man/man3/Locale::gettext.3pm.gz","var/lib/dpkg/info/libc6:amd64.shlibs"]
        self.assertEqual(metadata["source_colon_sha256"],hashlib.sha256(r.obs.canonical(expected)).hexdigest())
        with tarfile.open(fileobj=out,mode="r:") as t:
            rows={r.linux_name(q.name):q for q in t}
            self.assertFalse(set(rows)&set(r.DEVICES))
            self.assertFalse(any(q.ischr() or q.isblk() or q.isfifo() for q in rows.values()))
            self.assertNotIn("etc/wsl-distribution.conf",rows)
            self.assertEqual(t.extractfile(rows["etc/wsl.conf"]).read(),r.old.CONFIG)
            q=rows["ordinary"];self.assertEqual((q.uid,q.gid,q.mode,q.mtime),(10,20,0o640,123));self.assertEqual(t.extractfile(q).read(),b"preserve")
            self.assertEqual(rows["devlink"].linkname,"/dev/null")
    def test_colon_scope_and_link(self):
        for bad in ("C:/escape","bad:amd64.list","usr/share/man/man3/Bad::Name.3pm.gz/child","var/lib/dpkg/info/foo:arm64.list","var/lib/dpkg/info/foo:amd64.bad","a/../b","//server/x","a\\b"):
            with self.assertRaises(ValueError):r.linux_name(bad)
        self.assertEqual(r.linux_target("usr/share/man/man3/link","Locale::gettext.3pm.gz"),"usr/share/man/man3/Locale::gettext.3pm.gz")
        for target in ("../../escape","C:/escape",r"\\server\\share"):
            with self.assertRaises(ValueError):r.linux_target("x",target)
        with self.assertRaises(ValueError):r.linux_target("x","/ordinary",hard=True)
        for raw in ("//server/share","foo/C:bar/../../etc","C:/../etc","foo/C:bar/","foo/C:bar/.."):
            with self.assertRaises(ValueError):r.linux_target("link",raw)
        self.assertEqual(r.linux_target("etc/os-release","../usr/lib/os-release"),"usr/lib/os-release")
        self.assertEqual(r.linux_target("usr/share/man/man3/link","/usr/share/man/man3/Locale::gettext.3pm.gz"),"usr/share/man/man3/Locale::gettext.3pm.gz")
    def test_devices_exact_and_no_descendants(self):
        bads=[{**r.DEVICES,"dev/evil":(1,1)},{**r.DEVICES,"dev/null":(1,4)},{k:v for k,v in r.DEVICES.items() if k!="dev/null"}]
        for bad in bads:
            with self.assertRaises(ValueError):r.derive(fixture(devices=bad),r.BoundedBuffer())
        for extra in ([("dev/null/child","file",b"x")],[("a","fifo",None)],[("dev/null","file",b"x")],
                      [("etc/wsl.conf","symlink","ordinary")],[("ordinary/child","file",b"x")],[("alias","hard","/ordinary")]):
            with self.assertRaises(ValueError):r.derive(fixture(extra),r.BoundedBuffer())
    def test_exact_generated_unicode_pax_only(self):
        entries=[(r.CERT_CRT,"file",b"certificate"),(r.CERT_PEM,"symlink","/"+r.CERT_CRT),
                 (r.CERT_HASHLINK,"symlink",r.CERT+".pem")]
        out=r.BoundedBuffer();shape=r.derive(fixture(entries),out)
        self.assertEqual(shape["derived_pax_count"],3)
        self.assertEqual(shape["derived_pax_sha256"],hashlib.sha256(r.obs.canonical(r.DERIVED_PAX)).hexdigest())
        with tarfile.open(fileobj=out,mode="r:") as tar:
            observed={r.linux_name(q.name):q.pax_headers for q in tar if q.pax_headers}
        self.assertEqual(observed,r.DERIVED_PAX)
        for bad in ([("unexpected","symlink","/usr/share/ca-certificates/mozilla/é.crt")],
                    [(r.CERT_HASHLINK,"symlink","é.pem")]):
            with self.assertRaises(ValueError):r.derive(fixture(bad),r.BoundedBuffer())
        # The same generated PAX headers remain forbidden in SOURCE inventory.
        out.seek(0)
        with tarfile.open(fileobj=out,mode="r:") as tar:
            with self.assertRaises(ValueError):r.inventory(tar,official=True)
        with self.assertRaises(ValueError):r.verify_official_transform(shape,out)
    def test_bounded_writer_before_write(self):
        with patch.object(r,"MAX_DERIVED",3):
            out=r.BoundedBuffer();out.write(b"a")
            with self.assertRaises(ValueError):out.write(b"abc")
            self.assertEqual(out.getvalue(),b"a")
    def test_anchor_and_contract(self):
        self.assertEqual(hashlib.sha256(r.RESERVED).hexdigest(),r.JOURNAL_SHA)
        self.assertEqual(len(r.RESERVED),21)
        for pin in (r.ROOT_ID,r.SOURCE_ID,r.JOURNAL_ID):self.assertRegex(pin,r"^[a-f0-9]{64}$")
        for path,(major,minor) in r.DEVICES.items():
            self.assertIn(f"readlink -f /{path}".encode(),r.BOOT)
            self.assertIn(f"readlink -f /{path}".encode(),r.READBACK)
            self.assertIn(f"test -c /{path}\n".encode(),r.BOOT)
            self.assertIn(f"'{major:x}:{minor:x}'".encode(),r.READBACK)
        self.assertIn(b'readlink -f /dev/ptmx',r.BOOT)
        self.assertNotIn(b"mknod",r.BOOT)
        with self.assertRaises(ValueError):r.source_pin(fixture())
    def test_environment_and_native_refusal(self):
        env={**r.EXPECTED,"GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40,"GITHUB_RUN_ID":"1","SystemRoot":r"C:\Windows","WSLENV":"secret"}
        self.assertNotIn("WSLENV",r.context(env))
        with self.assertRaises(ValueError):r.context({**env,"GITHUB_RUN_ATTEMPT":"2"})
        with patch.object(r.sys,"platform","linux"):
            with self.assertRaises(ValueError):r.native()
if __name__=="__main__":unittest.main()
