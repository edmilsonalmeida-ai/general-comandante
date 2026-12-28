"""Pure synthetic inventory/rootfs fixtures, no system changes."""
import io,pathlib,tarfile,unittest
from core import d3_debian_install_policy as p
def tar_fixture(records):
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:gz') as t:
        for name,kind,value in records:
            q=tarfile.TarInfo(name)
            if kind=='file':q.size=len(value);t.addfile(q,io.BytesIO(value))
            elif kind=='link':q.type=tarfile.SYMTYPE;q.linkname=value;t.addfile(q)
            elif kind=='device':q.type=tarfile.CHRTYPE;t.addfile(q)
    buf.seek(0);return buf
GOOD=[('etc/os-release','link','../usr/lib/os-release'),('usr/lib/os-release','file',b'ID=debian\nVERSION_ID="13"\n')]
class Policy(unittest.TestCase):
    def test_utf16_inventory_default(self):
        names=p.inventory('Ubuntu-24.04\r\nOther Name\r\n'.encode('utf-16-le'))
        default=p.default_name(b'NAME STATE VERSION\n* Ubuntu-24.04 Running 2\n  Other Name Stopped 2\n',names)
        self.assertEqual(default,'Ubuntu-24.04');p.before_gate(names,default);p.after_gate(names,default,(*names,p.NAME),default)
    def test_existing_and_drift(self):
        for names in [(p.NAME,),('Ubuntu',p.NAME.lower())]:
            with self.assertRaises(ValueError):p.before_gate(names,names[0])
        for after,default in [(('Ubuntu',p.NAME),p.NAME),(('Changed',p.NAME),'Ubuntu'),(('Ubuntu',p.NAME,'Extra'),'Ubuntu')]:
            with self.assertRaises(ValueError):p.after_gate(('Ubuntu',),'Ubuntu',after,default)
        with self.assertRaises(ValueError):p.inventory(b'Ubuntu\nubuntu\n')
    def test_paths_and_disk(self):
        root,source,instance=p.target_paths(r'C:\Users\User\AppData\Local')
        self.assertEqual(root.name,p.NAME);self.assertEqual(source.name,'source.wsl');self.assertEqual(instance.name,'instance')
        for x in (r'D:\Users\User\AppData\Local',r'\\server\share',r'C:\Users\User\AppData\..\Local',r'C:\Temp'):
            with self.assertRaises(ValueError):p.target_paths(x)
        p.disk_gate(p.MIN_FREE)
        for x in (True,p.MIN_FREE-1):
            with self.assertRaises(ValueError):p.disk_gate(x)
    def test_state_no_replay(self):
        h=()
        for state in p.STATES:h=p.append_state(h,state)
        with self.assertRaises(ValueError):p.append_state(h,'IMPORT_ADMITTED')
        with self.assertRaises(ValueError):p.append_state(('RESERVED',),'IMPORT_ADMITTED')
    def test_rootfs_good(self):
        r=p.inspect_rootfs(tar_fixture(GOOD));self.assertTrue(r['debian13']);self.assertEqual(r['members'],2)
    def test_tar_traversal_and_special(self):
        for bad in [('a/../escape','file',b'x'),('a','link','../../escape'),('a','device',None),('usr/lib/os-release','file',b'x'),('C:/escape','file',b'x')]:
            with self.assertRaises(ValueError):p.inspect_rootfs(tar_fixture([*GOOD,bad]))
    def test_wrong_distro_and_cycle(self):
        for bad in [[('etc/os-release','file',b'ID=ubuntu\nVERSION_ID=24.04\n')],[('etc/os-release','link','os-release')],[('etc/os-release','file',b'ID=debian\nVERSION_ID=12\n')]]:
            with self.assertRaises(ValueError):p.inspect_rootfs(tar_fixture(bad))
    def test_fixture_not_official_pin(self):
        with self.assertRaises(ValueError):p.verify_rootfs(tar_fixture(GOOD))
if __name__=='__main__':unittest.main()
