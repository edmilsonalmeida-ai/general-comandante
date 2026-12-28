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
    def test_vhdx_anchor_no_wrong_state(self):
        reg={"present":True,"exact_name":True,"wsl2":True,"base_match":True,"new_is_default":False}
        result={"registry":reg,"new_stopped_verified":True,"wsl_list_consistent":True,
                "root":{"present":True,"acl_verified":True,"id_sha256":r.VHDX_ANCHOR["root"]},
                "instance":{"present":True,"acl_verified":True,"id_sha256":r.VHDX_ANCHOR["instance"]},
                "files":{name:{"present":True,"acl_verified":True,**r.VHDX_ANCHOR[name]} for name in ("journal","source","derived")}}
        result["files"]["journal"].update(journal_valid=True,journal={"states":["RESERVED","ROOTFS_VERIFIED","IMPORT_ADMITTED"],
              "source_pin":r.VHDX_ANCHOR["source"]["sha256"],"derived_pin":r.VHDX_ANCHOR["derived"]["sha256"]})
        self.assertTrue(r.anchor_matches(result))
        from copy import deepcopy
        for name,key,val in (("source","sha256","x"*64),("derived","id_sha256","x"*64),("journal","size",21),("journal","journal_valid",False)):
            changed=deepcopy(result);changed["files"][name][key]=val;self.assertFalse(r.anchor_matches(changed))
        changed=deepcopy(result);changed["registry"]["new_is_default"]=True;self.assertFalse(r.anchor_matches(changed))
        changed=deepcopy(result);changed["files"]["journal"]["journal"]["states"].append("IMPORT_OBSERVED");self.assertFalse(r.anchor_matches(changed))
        changed=deepcopy(result);changed["new_stopped_verified"]=False;self.assertFalse(r.anchor_matches(changed))
    def test_vhdx_acl_aggregate_exact_differences_no_sid(self):
        sid="S-1-5-21-1-2-3-1000";acl=r.store.acl;other="S-1-5-21-9-8-7-9111"
        base={"owner":sid,"dacl_present":True,"protected":False,"aces":[
            {"kind":"allow","sid":sid,"mask":r.store.MODIFY,"flags":16},
            {"kind":"allow","sid":acl.SYSTEM,"mask":acl.FILE_ALL_ACCESS,"flags":16}]}
        self.assertTrue(r.acl_aggregate(base,sid)["strict_acl_verified"])
        from copy import deepcopy
        bad=deepcopy(base);bad["owner"]=other;bad["aces"][0]["mask"]=acl.FILE_ALL_ACCESS
        bad["aces"].append({"kind":"deny","sid":other,"mask":2,"flags":3})
        result=r.acl_aggregate(bad,sid);self.assertFalse(result["strict_acl_verified"])
        self.assertEqual(set(result["vetting_differences"]),{"OWNER_MISMATCH","ACE_COUNT_MISMATCH","CURRENT_MASK_MISMATCH","NON_ALLOW_ACE","UNEXPECTED_PRINCIPAL","FLAGS_MISMATCH"})
        self.assertTrue(result["owner_is_other"]);self.assertEqual(result["ace_count"],3)
        for raw in (sid,other,acl.SYSTEM):self.assertNotIn(raw,json.dumps(result))
        for group in result["ace_aggregates"]:
            self.assertEqual(set(group),{"principal_class","type","flags_class","mask_class","count"})
            self.assertIn(group["flags_class"],("zero","inherited","other"))
            self.assertIn(group["mask_class"],("modify","full","other"))
        self.assertNotIn('"flags":',json.dumps(result));self.assertNotIn('"mask":',json.dumps(result))
        # Distinct unfamiliar bit patterns collapse into one finite class, never numeric leakage.
        bad["aces"].append({"kind":"deny","sid":other,"mask":0xdeadbeef,"flags":0x7f})
        aggregate=r.acl_aggregate(bad,sid)
        self.assertNotIn(str(0xdeadbeef),json.dumps(aggregate));self.assertNotIn(str(0x7f),json.dumps(aggregate))
        self.assertEqual(sum(g["count"] for g in aggregate["ace_aggregates"] if g["principal_class"]=="other" and g["mask_class"]=="other" and g["flags_class"]=="other"),2)
        # Protected explicit expected flags=0; inherited flags are then refused.
        bad=deepcopy(base);bad["protected"]=True
        self.assertIn("FLAGS_MISMATCH",r.acl_aggregate(bad,sid)["vetting_differences"])
    def test_vhdx_meta_handle_held_and_no_payload(self):
        from contextlib import ExitStack
        api=MagicMock();sid="S-1-5-21-1-2-3-1000";acl=r.store.acl
        row={"owner":sid,"dacl_present":True,"protected":False,"aces":[
              {"kind":"allow","sid":sid,"mask":acl.FILE_ALL_ACCESS,"flags":16},
              {"kind":"allow","sid":acl.SYSTEM,"mask":acl.FILE_ALL_ACCESS,"flags":16}]}
        meta={"attributes":0,"volume":1,"file_id":"b"*32,"nlink":1,"size":2048}
        api.open.return_value=123;api.invalid=-1;api.metadata.return_value=meta;api.read_acl.return_value=row
        checks=[]
        with ExitStack() as held,patch("builtins.open") as op:
            result=r.observe_disk_acl(api,pathlib.Path("ext4.vhdx"),sid,1,held,checks)
            op.assert_not_called();self.assertFalse(result["payload_read"]);self.assertFalse(result["strict_acl_verified"])
            api.open.assert_called_once_with("ext4.vhdx",0x20080,1,None,3,0x00200080,None)
            api.close.assert_not_called();self.assertEqual(len(checks),1);checks[0]()
            meta["nlink"]=2
            with self.assertRaises((PermissionError,ValueError)):checks[0]()
        api.close.assert_called_once_with(123)
    def test_vhdx_projection_erases_on_fence_or_registry_loss(self):
        result={"filesystem_fence_verified":True,"stages":{"FINAL_FENCE":"OBSERVED"},"vhdx_anchor_verified":True,
                "new_stopped_verified":True,"registration_recheck":True,"disk_acl_diagnostic":{"ace_count":2}}
        self.assertTrue(r.project_vhdx(result)["diagnostic_completed"])
        for key in ("filesystem_fence_verified","vhdx_anchor_verified","new_stopped_verified","registration_recheck"):
            invalid={**result,key:False}
            self.assertIsNone(r.project_vhdx(invalid)["acl_diagnostic"])
        result["stages"]={"FINAL_FENCE":"CHECK_FAILED"}
        self.assertIsNone(r.project_vhdx(result)["acl_diagnostic"])
if __name__=="__main__":unittest.main()
