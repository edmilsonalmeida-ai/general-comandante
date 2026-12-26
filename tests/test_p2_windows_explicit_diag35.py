"""Linux fixtures; Windows APIs are never invoked, local SQLite is memory only."""
import copy
from contextlib import contextmanager
import unittest
from unittest.mock import patch
from pathlib import PureWindowsPath
from core import p2_windows_acl35 as acl
from core import p2_windows_filesystem35 as fs
from core import p2_windows_explicit_diag35 as diag
from test_p2_windows_filesystem35 import USER,OTHER,ace,sample

class SplitDiagnosticTests(unittest.TestCase):
    def test_default_untrusted_still_rejected_original(self):
        d=sample();d["token"]["aces"].append(ace(OTHER,1))
        with self.assertRaises(fs.FsStop) as cm:fs.verify_preflight_observation(d)
        self.assertEqual(cm.exception.reason,"FS_TOKEN_UNTRUSTED_ALLOW")
        self.assertEqual(diag.classify_default(d["token"]),(USER,"FS_TOKEN_UNTRUSTED_ALLOW",False))
        self.assertEqual(fs.verify_path_observation(USER,{k:d[k] for k in ("directories","rechecked_directories","targets")}),len(d["directories"]))
        with self.assertRaises(fs.FsStop):fs.verify_path_observation(USER,d)
    def test_other_default_and_identity_failures(self):
        d=sample();d["token"]["aces"]=[ace(USER,1)]
        self.assertEqual(diag.classify_default(d["token"]),(USER,"FS_TOKEN_CURRENT_RIGHTS",False))
        d=sample();d["token"]["aces"]+=[ace(OTHER,1,kind="deny")]
        self.assertEqual(diag.classify_default(d["token"]),(USER,"FS_TOKEN_DENY",False))
        for k,v in (("thread_impersonating",True),("sid",acl.SYSTEM),("dacl_present",False)):
            d=sample();d["token"][k]=v
            with self.assertRaises(PermissionError):diag.classify_default(d["token"])
        d=sample();d["token"]["aces"] += [ace(OTHER,1),ace(flags=8)]
        with self.assertRaises(PermissionError):diag.classify_default(d["token"])
    def test_real_memory_only_metadata(self):
        r=diag.sqlite_metadata()
        self.assertTrue(r["sqlite_database_paths_empty"]); self.assertFalse(r["sqlite_disk_opened"])
        self.assertFalse(r["vfs_measurement_proven"])
        self.assertRegex(r["sqlite_compile_options_sha256"],r"^[a-f0-9]{64}$")
    def test_source_id_documented_alt_and_unknown_shape(self):
        import hashlib
        prefix="2020-01-01 01:02:03 "
        for n in (40,64):
            canonical=prefix+"a"*n
            self.assertEqual(diag.source_id_evidence(canonical)["sqlite_source_id_format"],"CANONICAL_SHAPE")
            for suffix in ("alt1","alt2"):
                value=prefix+"a"*(n-4)+suffix
                r=diag.source_id_evidence(value)
                self.assertEqual(r["sqlite_source_id_format"],"PATCHED_ALT4_SHAPE")
                self.assertEqual(r["sqlite_source_id"],value)
                self.assertEqual(r["sqlite_source_id_sha256"],hashlib.sha256(value.encode()).hexdigest())
        for value in (prefix+"a"*60+"alt3",prefix+"a"*60+"alt1\nprivate", "PRIVATE_PATH_OR_SID"):
            r=diag.source_id_evidence(value)
            self.assertEqual(r["sqlite_source_id_format"],"NONCANONICAL_HASH_ONLY")
            self.assertIsNone(r["sqlite_source_id"])
            self.assertEqual(r["sqlite_source_id_sha256"],hashlib.sha256(value.encode()).hexdigest())
        for value in ("", "x"*257, "\ud800", 123, None):
            self.assertEqual(diag.source_id_evidence(value),{"sqlite_source_id":None,
                "sqlite_source_id_sha256":None,"sqlite_source_id_format":"REJECTED"})
    def test_noncanonical_sqlite_metadata_does_not_abort_independent_path(self):
        class Cursor:
            def __init__(self,rows):self.rows=rows
            def fetchone(self):return self.rows[0]
            def __iter__(self):return iter(self.rows)
        class Conn:
            closed=False
            def execute(self,q):
                if q=="SELECT sqlite_version(), sqlite_source_id()":
                    return Cursor([(diag.sqlite3.sqlite_version,"PRIVATE_PATH_OR_SID")])
                if q=="PRAGMA compile_options":return Cursor([("OPT",)])
                if q=="PRAGMA database_list":return Cursor([(0,"main","")])
                raise AssertionError("unexpected SQL")
            def close(self):self.closed=True
        conn=Conn()
        with patch.object(diag.sqlite3,"connect",return_value=conn) as connect:
            r,count=self.run_mock(sample())
        self.assertEqual(count,1);self.assertTrue(r["path_observation_matches_policy"])
        self.assertEqual(r["sqlite_source_id_format"],"NONCANONICAL_HASH_ONLY")
        self.assertIsNone(r["sqlite_source_id"]);self.assertTrue(conn.closed)
        connect.assert_called_once_with(":memory:")
    def run_mock(self,doc,acl_error=None,token_recheck=None):
        class Native:
            def __init__(self):self.i=0;self.t=0
            def token(self):
                self.t+=1
                return copy.deepcopy(doc["token"] if self.t==1 or token_recheck is None else token_recheck)
            def directory(self,path):
                i=self.i;self.i+=1
                rows=doc["directories"] if i<len(doc["directories"]) else doc["rechecked_directories"]
                return copy.deepcopy(rows[i%len(rows)])
            @contextmanager
            def handle(self,path,*,absent_ok=False):
                yield None if doc["targets"][path.name]=="ABSENT_FILE_NOT_FOUND" else object()
        flags=type("Flags",(),dict(isolated=True,dont_write_bytecode=True))()
        with patch.object(diag.sys,"platform","win32"),patch.object(diag.sys,"flags",flags),patch.dict(diag.os.environ,{"LOCALAPPDATA":str(PureWindowsPath(doc["directories"][-1]["path"]).parent)},clear=True),patch.object(fs,"Win32",Native),patch.object(acl,"native_preflight",side_effect=acl_error,return_value={"effective_directory_access_verified":True,"creation_proven":False}) as p:
            return diag.native_diagnostic(),p.call_count
    def test_known_default_failure_continues_read_only(self):
        d=sample();d["token"]["aces"].append(ace(OTHER,1))
        r,count=self.run_mock(d);self.assertEqual(count,1)
        self.assertEqual(r["default_dacl_reason"],"FS_TOKEN_UNTRUSTED_ALLOW")
        self.assertTrue(r["path_observation_matches_policy"])
        for key in ("old_preflight_pass","native_execution_proven","create_new_proven","protected_new_folder_proven","directory_creation_rights_proven","sidecar_acl_proven","journal_write_authorized","default_dacl_matches_policy"):
            self.assertFalse(r[key])
    def test_ancestor_stop_still_keeps_metadata(self):
        d=sample();d["token"]["aces"].append(ace(OTHER,1))
        r,count=self.run_mock(d,acl.AclStop("ACL_ANCESTOR_MUTABLE_ALLOW"))
        self.assertEqual(count,1); self.assertEqual(r["path_reason"],"ACL_ANCESTOR_MUTABLE_ALLOW")
        self.assertEqual(r["default_dacl_reason"],"FS_TOKEN_UNTRUSTED_ALLOW")
        self.assertFalse(r["path_observation_matches_policy"]);self.assertTrue(r["sqlite_database_paths_empty"])
    def test_missing_identity_prevents_path(self):
        d=sample();d["token"]["thread_impersonating"]=True
        r,count=self.run_mock(d);self.assertEqual(count,0);self.assertFalse(r["identity_observed"])
        self.assertEqual(r["path_reason"],"NOT_OBSERVED");self.assertTrue(r["sqlite_database_paths_empty"])
    def test_path_rechecks_and_existing_target_refused(self):
        for mutate in (lambda d:d["rechecked_directories"][-1]["metadata"].update(file_id="f"*32),
                       lambda d:d["targets"].update({acl.JOURNAL:"PRESENT"}),
                       lambda d:d["directories"][-1]["aces"].append(ace(OTHER,1,1))):
            d=sample();mutate(d);r,count=self.run_mock(d);self.assertEqual(count,1)
            self.assertFalse(r["path_observation_matches_policy"]);self.assertFalse(r["targets_absent"])
        d=sample();other=copy.deepcopy(d["token"]);other["aces"].append(ace(OTHER,1))
        r,count=self.run_mock(d,token_recheck=other);self.assertEqual(r["path_reason"],"FS_TOKEN_RECHECK")
    def test_nonwindows_refused(self):
        with patch.object(diag.sys,"platform","linux"),patch.object(fs,"Win32",side_effect=AssertionError("no native")):
            with self.assertRaises(fs.FsStop):diag.native_diagnostic()
if __name__=="__main__":unittest.main()
