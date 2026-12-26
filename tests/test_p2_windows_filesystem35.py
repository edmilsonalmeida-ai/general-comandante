"""Pure policy fixtures; no Windows API, storage, SQLite, or new files."""
import copy
import unittest
from pathlib import PureWindowsPath
from unittest.mock import patch
from core import p2_windows_filesystem35 as fs
from core import p2_windows_acl35 as acl

USER="S-1-5-21-111-222-333-1001"
OTHER="S-1-5-32-545"
def ace(sid=USER,mask=0x1f01ff,flags=0,kind="allow"):
    return dict(kind=kind,sid=sid,mask=mask,flags=flags)
def token():
    return dict(sid=USER,thread_impersonating=False,dacl_present=True,
                aces=[ace(),ace(acl.SYSTEM),ace(acl.ADMIN)])
def meta(i,directory=True):
    return dict(attributes=16 if directory else 0,volume=123,file_id=format(i,"032x"),nlink=1,size=0)
def sample():
    leaf=PureWindowsPath(r"C:\Users\User\AppData\Local\GENERAL")
    dirs=[dict(path=str(path),metadata=meta(i+1),owner=USER,dacl_present=True,
               aces=[ace(flags=3),ace(acl.SYSTEM,flags=3),ace(acl.ADMIN,flags=3)])
          for i,path in enumerate(list(reversed(leaf.parents))+[leaf])]
    return dict(token=token(),directories=dirs,rechecked_directories=copy.deepcopy(dirs),
                targets={n:"ABSENT_FILE_NOT_FOUND" for n in fs.TARGETS})
class FilesystemPolicyTests(unittest.TestCase):
    def deny(self,doc):
        with self.assertRaises(PermissionError):fs.verify_preflight_observation(doc)
    def test_fixture_does_not_authorize_creation(self):
        r=fs.verify_preflight_observation(sample())
        self.assertEqual(r["status"],"P2_WINDOWS_FS_READBACK_ONLY")
        for k in ("native_execution_proven","create_new_proven","actual_new_file_acl_verified",
                  "sidecar_acl_proven","journal_write_authorized"):self.assertFalse(r[k])
    def test_token_denial(self):
        for kind,value in [("thread_impersonating",True),("dacl_present",False),("sid",acl.SYSTEM)]:
            d=sample();d["token"][kind]=value;self.deny(d)
        for aces in ([ace(OTHER),ace()], [ace(USER,1)], [ace(flags=8)], [ace(),ace(OTHER,1,0,"deny")], []):
            d=sample();d["token"]["aces"]=aces;self.deny(d)
    def test_reparse_and_wrong_volume(self):
        for key,value in [("attributes",0x410),("volume",321),("file_id","0"*32),("nlink",0)]:
            d=sample();d["directories"][2]["metadata"][key]=value
            d["rechecked_directories"]=copy.deepcopy(d["directories"]);self.deny(d)
    def test_swapped_ID_or_DACL_on_recheck(self):
        for key,value in [("file_id","f"*32),("volume",995)]:
            d=sample();d["rechecked_directories"][-1]["metadata"][key]=value;self.deny(d)
        d=sample();d["rechecked_directories"][-1]["aces"][0]["mask"]=1;self.deny(d)
        d=sample();d["directories"][2]["metadata"]["file_id"]=d["directories"][1]["metadata"]["file_id"]
        d["rechecked_directories"]=copy.deepcopy(d["directories"]);self.deny(d)
    def test_existing_target_and_unknown_errors(self):
        for target in fs.TARGETS:
            for value in ("PRESENT","ACCESS_DENIED","PATH_NOT_FOUND",True):
                d=sample();d["targets"][target]=value;self.deny(d)
        d=sample();d["targets"]["alternate.sqlite"]="ABSENT_FILE_NOT_FOUND";self.deny(d)
    def test_path_metadata_acl_same_volume(self):
        d=sample();d["directories"][1]["path"]=r"C:\Other";d["rechecked_directories"]=copy.deepcopy(d["directories"]);self.deny(d)
        d=sample();d["directories"][-1]["aces"].append(ace(OTHER,1,1))
        d["rechecked_directories"]=copy.deepcopy(d["directories"]);self.deny(d)
    def test_empty_file_observation_never_authorizes_payload(self):
        f=dict(name=acl.JOURNAL,metadata=meta(99,False),owner=USER,dacl_present=True,
               aces=[ace(),ace(acl.SYSTEM),ace(acl.ADMIN)])
        self.assertFalse(fs.verify_empty_file_observation(USER,f,123)["payload_allowed"])
        for key,val in [("size",1),("nlink",2),("attributes",0x400),("volume",999)]:
            x=copy.deepcopy(f);x["metadata"][key]=val
            with self.assertRaises(PermissionError):fs.verify_empty_file_observation(USER,x,123)
        for key,val in [("name","other"),("owner",OTHER),("dacl_present",False),("aces",[ace(OTHER),ace()])]:
            with self.assertRaises(PermissionError):fs.verify_empty_file_observation(USER,dict(f,**{key:val}),123)
    def test_non_windows_refused_before_native(self):
        with patch.object(fs.sys,"platform","linux"),patch.object(fs,"Win32",side_effect=AssertionError("no native")):
            with self.assertRaises(PermissionError):fs.native_filesystem_preflight()
if __name__=="__main__":unittest.main()
