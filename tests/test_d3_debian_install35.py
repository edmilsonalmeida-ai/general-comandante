"""Disposable pure fixtures; no native invocation or real network."""
import io, json, pathlib, tarfile, unittest
from unittest.mock import patch,MagicMock
from core import d3_debian_install35 as n
from core import d3_debian_install_policy as p

def make(extra=()):
    buf=io.BytesIO()
    entries=[("etc","dir",None),("etc/os-release","file",b"ID=debian\nVERSION_ID=13\n"),
             ("etc/wsl.conf","file",b"[boot]\nsystemd=true\n"),("etc/wsl-distribution.conf","file",b"[oobe]\ncommand=bad\n"),
             ("other","file",b"unchanged"),*extra]
    with tarfile.open(fileobj=buf,mode="w:gz") as f:
        for name,kind,val in entries:
            q=tarfile.TarInfo(name);q.uid=10;q.gid=20;q.mode=0o640;q.mtime=123
            if kind=="dir":q.type=tarfile.DIRTYPE;f.addfile(q)
            elif kind=="file":q.size=len(val);f.addfile(q,io.BytesIO(val))
            elif kind=="hard":q.type=tarfile.LNKTYPE;q.linkname=val;f.addfile(q)
            elif kind=="paxlink":
                q.type=tarfile.SYMTYPE;q.linkname=val;q.pax_headers={"linkpath":val};f.addfile(q)
            else:q.type=tarfile.SYMTYPE;q.linkname=val;f.addfile(q)
    buf.seek(0);return buf
class NativePolicy(unittest.TestCase):
    def test_transform_exact_config_only(self):
        dst=io.BytesIO();n.derived_rootfs(make(),dst)
        with tarfile.open(fileobj=dst,mode="r:") as t:
            self.assertEqual(t.extractfile("etc/wsl.conf").read(),n.CONFIG)
            self.assertNotIn("etc/wsl-distribution.conf",t.getnames())
            q=t.getmember("other");self.assertEqual((q.uid,q.gid,q.mode,q.mtime),(10,20,0o640,123))
            self.assertEqual(t.extractfile(q).read(),b"unchanged")
        self.assertIn(b"mountFsTab=false",n.CONFIG)
        self.assertIn(b"enabled=false",n.CONFIG)
    def test_transform_ancestor_and_ambiguous(self):
        for bad in [[("link","link","etc"),("link/x","file",b"x")],
                    [("/absolute","file",b"x")],[("etc/wsl.conf","link","other")],
                    [("etc/../outside","file",b"x")]]:
            with self.assertRaises(ValueError):n.derived_rootfs(make(bad),io.BytesIO())
    def test_context_and_no_secret_env(self):
        env={**n.EXPECTED,"GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40,"GITHUB_RUN_ID":"1",
             "SystemRoot":r"C:\Windows","DEEPSEEK_API_KEY":"test","WSLENV":"secret","GITHUB_TOKEN":"test"}
        safe=n.environment(env)
        for key in ("DEEPSEEK_API_KEY","WSLENV","GITHUB_TOKEN"):self.assertNotIn(key,safe)
        for key,val in (("GITHUB_REF","refs/heads/lab"),("GITHUB_RUN_ATTEMPT","2"),("GITHUB_WORKFLOW_SHA","b"*40),("RUNNER_OS","Linux")):
            with self.assertRaises(ValueError):n.environment({**env,key:val})
    def test_only_new_distro_command(self):
        for user in (None,"root"):
            argv=n.explicit_command(user);self.assertEqual(argv[1:3],["--distribution",p.NAME])
            self.assertEqual(argv[-2:],["/bin/sh","-s"])
            self.assertNotIn("Ubuntu-24.04",argv)
        with self.assertRaises(ValueError):n.explicit_command("user")
        self.assertIn(b"reject_match",n.BOOT)
        self.assertIn(b"35035",n.READBACK)
        self.assertNotIn(b"apt ",n.BOOT)
    def test_http_error_refused_before_any_write(self):
        from unittest.mock import MagicMock
        conn=MagicMock();resp=MagicMock(status=302);conn.getresponse.return_value=resp
        out=io.BytesIO()
        context=MagicMock(check_hostname=True,verify_mode=n.ssl.CERT_REQUIRED,keylog_filename=None)
        with patch.dict(n.os.environ,{},clear=True),patch.object(n.ssl,"create_default_context",return_value=context),patch.object(n.http.client,"HTTPSConnection",return_value=conn):
            with self.assertRaises(ValueError):n.rootfs_download(out)
        self.assertEqual(out.getvalue(),b"");conn.close.assert_called_once()
    def test_native_refused_nonwindows(self):
        with patch.object(n.sys,"platform","linux"):
            with self.assertRaises(ValueError):n.native()
    def test_hardlink_and_pax_refused(self):
        for bad in (("alias","hard","/other"),("alias","hard","a/../other"),("alias","paxlink","other")):
            with self.assertRaises(ValueError):n.derived_rootfs(make([bad]),io.BytesIO())
        dst=io.BytesIO();n.derived_rootfs(make([("alias","hard","other"),("abs","link","/other")]),dst)
        with tarfile.open(fileobj=dst,mode="r:") as f:self.assertEqual(f.getmember("abs").linkname,"/other")
    def test_registry_exact_new_and_default(self):
        a="{11111111-1111-1111-1111-111111111111}"; b="{22222222-2222-2222-2222-222222222222}"
        path=r"C:\Users\User\AppData\Local\GENERAL-D3-DEBIAN13-LAB\instance"
        old=(a,{a:("Ubuntu-24.04",2,r"C:\Ubuntu")})
        n.registry_before(old,("Ubuntu-24.04",),"Ubuntu-24.04")
        for base in (path,"\\\\?\\"+path):
            new=(a,{**old[1],b:(p.NAME,2,base)})
            self.assertEqual(n.registry_after(old,new,path),b)
        for value in ((p.NAME,1,path),(p.NAME,True,path),(p.NAME.lower(),2,path),
                      (p.NAME,2,path+"\\..\\instance"),(p.NAME,2,path+"\\"),
                      (p.NAME,2,path.replace("C:","D:"))):
            with self.assertRaises(ValueError):n.registry_after(old,(a,{**old[1],b:value}),path)
        with self.assertRaises(ValueError):n.registry_after(old,(b,{**old[1],b:(p.NAME,2,path)}),path)
        with self.assertRaises(ValueError):n.registry_after(old,(a,{a:("Ubuntu-24.04",2,r"C:\Other"),b:(p.NAME,2,path)}),path)
    def test_verbose_exact_wsl2_and_stopped(self):
        n.wsl2_row(("  "+p.NAME+" Stopped 2\n").encode("utf-16-le"),("Ubuntu",p.NAME))
        for bad in ("  "+p.NAME+" Stopped 1\n","  "+p.NAME+"-x Stopped 2\n",
                    "  "+p.NAME+" Stopped 2\n  "+p.NAME+" Stopped 2\n"):
            with self.assertRaises(ValueError):n.wsl2_row(bad.encode(),("Ubuntu",p.NAME))
        with patch.object(n,"run",return_value=b"Ubuntu\n"):n.stopped({},("Ubuntu",p.NAME))
        with patch.object(n,"run",return_value=(p.NAME+"\n").encode()):
            with self.assertRaises(ValueError):n.stopped({},("Ubuntu",p.NAME))
    def test_tls_ambient_rejected_before_context(self):
        for key in ("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR"):
            with patch.dict(n.os.environ,{key:"X"}),patch.object(n.ssl,"create_default_context") as c:
                with self.assertRaises(ValueError):n.rootfs_download(io.BytesIO())
                c.assert_not_called()
    def test_vhdx_metadata_acl_and_identity(self):
        from contextlib import contextmanager
        sid="S-1-5-21-1-2-3-1000";acl=n.store.acl
        instance=MagicMock();instance.iterdir.return_value=[pathlib.Path("ext4.vhdx")]
        directory={"attributes":16,"volume":1,"file_id":"a"*32,"nlink":1,"size":0}
        file={"attributes":0,"volume":1,"file_id":"b"*32,"nlink":1,"size":2048}
        def row(flags,protected):
            return {"owner":sid,"dacl_present":True,"protected":protected,"aces":[
                   {"kind":"allow","sid":sid,"mask":n.store.MODIFY,"flags":flags},
                   {"kind":"allow","sid":acl.SYSTEM,"mask":acl.FILE_ALL_ACCESS,"flags":flags}]}
        api=MagicMock();dir_acl=row(3,True);file_acl=row(16,False)
        @contextmanager
        def hold(path,code):yield "dir" if path is instance else "file"
        api.hold.side_effect=hold;api.metadata.side_effect=lambda h:directory if h=="dir" else file
        api.read_acl.side_effect=lambda h:dir_acl if h=="dir" else file_acl
        prior=((1,"a"*32),dir_acl)
        d=n.disk_image(api,instance,sid,1,prior)
        self.assertEqual(d[0],(1,"b"*32));n.disk_image(api,instance,sid,1,prior,d)
        for key,val in (("attributes",0x400),("nlink",2),("volume",2),("size",0),("file_id","c"*32)):
            old=file[key];file[key]=val
            with self.assertRaises((ValueError,PermissionError)):n.disk_image(api,instance,sid,1,prior,d)
            file[key]=old
        file_acl["aces"][0]["sid"]="S-1-1-0"
        with self.assertRaises((ValueError,PermissionError)):n.disk_image(api,instance,sid,1,prior,d)
if __name__=="__main__":unittest.main()
