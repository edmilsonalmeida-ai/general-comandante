"""Pure fixtures for narrow reconciliation; no native host effects."""
import io,json,pathlib,unittest
from unittest.mock import MagicMock,patch
from contextlib import contextmanager
from core import d3_debian_reconcile35 as r
from core import d3_debian_install_policy as p

def rows(states):
    return b"".join(r.canonical({"state":state,**({"source_sha256":p.ROOTFS_SHA,"derived_sha256":"1"*64} if state=="ROOTFS_VERIFIED" else {})})+b"\n" for state in states)
class Reconcile(unittest.TestCase):
    def test_all_journal_prefixes(self):
        for count in range(1,len(r.STATES)+1):
            data=rows(r.STATES[:count]);result=r.journal(data)
            self.assertEqual(result["states"],list(r.STATES[:count]))
        for data in (b"",b"{}\n",rows(("IMPORT_ADMITTED",)),rows(r.STATES)+b'{"state":"READY_PUBLIC"}\n',
                     rows(r.STATES[:2])[:-1],b'{"state":"RESERVED","state":"RESERVED"}\n',
                     b'{"state":"RESERVED","private":"hidden"}\n',rows(r.STATES[:2]).replace(b"1"*64,b"X"*64)):
            with self.assertRaises(ValueError):r.journal(data)
    def test_registry_current_not_historical(self):
        target=pathlib.PureWindowsPath(r"C:\Users\abc\AppData\Local\GENERAL-D3-DEBIAN13-LAB\instance")
        old=("a",{"a":("Ubuntu",2,r"C:\Ubuntu")})
        self.assertFalse(r.registration(old,target)["present"])
        snapshot=("a",{**old[1],"b":(p.NAME,2,str(target))})
        result=r.registration(snapshot,target);self.assertEqual(result,{"present":True,"exact_name":True,"wsl2":True,"base_match":True,"new_is_default":False})
        self.assertEqual(r.registration(("b",snapshot[1]),target)["new_is_default"],True)
        for name,version,base,field in ((p.NAME.lower(),2,str(target),"exact_name"),(p.NAME,1,str(target),"wsl2"),(p.NAME,2,str(target)+"\\..\\instance","base_match")):
            self.assertFalse(r.registration(("a",{**old[1],"b":(name,version,base)}),target)[field])
        self.assertNotIn(str(target),json.dumps(result))
    def test_tls_bools_not_values(self):
        self.assertEqual(r.tls_presence({"sslkeylogfile":"secret"}),{"SSLKEYLOGFILE":True,"SSL_CERT_FILE":False,"SSL_CERT_DIR":False})
    def test_context_rejects_mismatch(self):
        env={**r.EXPECTED,"GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40,"GITHUB_RUN_ID":"1","SystemRoot":r"C:\Windows","SECRET":"hidden"}
        self.assertNotIn("SECRET",r.context(env))
        with self.assertRaises(ValueError):r.context({**env,"GITHUB_RUN_ATTEMPT":"2"})
        with self.assertRaises(ValueError):r.context({**env,"GITHUB_WORKFLOW_REF":"bad"})
    def test_checkpoint_never_certifies_historical(self):
        base={"root":{"present":False},"registry":{"present":False},"files":{},"filesystem_fence_verified":True,"stages":{"FINAL_FENCE":"OBSERVED"}}
        self.assertEqual(r.finalize(base)["observed_checkpoint"],"NO_ROOT_OBSERVED")
        self.assertEqual(r.finalize({"root":{"present":True},"registry":None,"filesystem_fence_verified":True,"stages":{"FINAL_FENCE":"OBSERVED"},"files":{"journal":{"present":True,"journal_valid":True,"journal":r.journal(rows(r.STATES[:3]))}}})["observed_checkpoint"],"LAST_STATE_IMPORT_ADMITTED")
    def test_final_scope_latch_clears_every_filesystem_positive(self):
        for root in ({"present":False},{"present":True,"id_sha256":"a"*64,"acl_verified":True}):
            result={"stages":{},"root":root,"instance":{"present":True,"id_sha256":"b"*64},
                    "registry":{"present":True},"files":{"journal":{"present":True,"journal_valid":True,"journal":r.journal(rows(r.STATES[:2]))},
                    "source":{"present":True,"size":p.ROOTFS_BYTES,"sha256":p.ROOTFS_SHA},
                    "derived":{"present":True,"sha256":"1"*64}}}
            # Direct finalizer cannot turn unverified state into a positive.
            candidate=r.finalize({**result,"filesystem_fence_verified":True,"stages":{"FINAL_FENCE":"CHECK_FAILED"}});self.assertEqual(candidate["observed_checkpoint"],"ROOT_UNPROVEN")
            self.assertEqual(candidate["files"],{});self.assertIsNone(candidate["root"])
            result=r.latch_filesystem(result,False)
            self.assertEqual(result["observed_checkpoint"],"ROOT_UNPROVEN")
            self.assertIsNone(result["root"]);self.assertIsNone(result["instance"]);self.assertEqual(result["files"],{})
            self.assertIsNone(result["source_matches_official"]);self.assertIsNone(result["derived_matches_journal"])
            self.assertEqual(result["registry"],{"present":True})
    def test_disk_metadata_only_and_refusals(self):
        api=MagicMock();sid="S-1-5-21-1-2-3-1000";acl=r.store.acl
        row={"owner":sid,"dacl_present":True,"protected":False,"aces":[
              {"kind":"allow","sid":sid,"mask":r.store.MODIFY,"flags":16},
              {"kind":"allow","sid":acl.SYSTEM,"mask":acl.FILE_ALL_ACCESS,"flags":16}]}
        meta={"attributes":0,"volume":1,"file_id":"b"*32,"nlink":1,"size":2048}
        @contextmanager
        def handle(*a,**kw):yield 123
        api.handle.side_effect=handle;api.open.return_value=123;api.invalid=-1;api.metadata.return_value=meta;api.read_acl.return_value=row
        with patch("builtins.open") as op:
            result=r.observe_file(api,pathlib.Path("ext4.vhdx"),sid,1,"disk")
            op.assert_not_called()
        self.assertNotIn("b"*32,json.dumps(result));self.assertNotIn("sha256",result)
        meta["nlink"]=2
        with self.assertRaises((PermissionError,ValueError)):r.observe_file(api,pathlib.Path("ext4.vhdx"),sid,1,"disk")
        meta["nlink"]=1;row["aces"][0]["sid"]="S-1-1-0"
        with self.assertRaises((PermissionError,ValueError)):r.observe_file(api,pathlib.Path("ext4.vhdx"),sid,1,"disk")
    def test_native_linux_refused(self):
        with patch.object(r.sys,"platform","linux"):
            with self.assertRaises(ValueError):r.native()
if __name__=="__main__":unittest.main()
