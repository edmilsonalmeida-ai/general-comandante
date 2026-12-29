"""Offline SQLite fixture; no native Windows call or actual LAB directory."""
import copy,sqlite3,tempfile,unittest
from contextlib import closing
from unittest.mock import patch
from pathlib import Path
from experimentos.general26.prospective_hold_candidate import custody_probe as m

class FakeStore:
    def __init__(self,path):
        self.directory=Path(path);self.created=False;self.identity=None
        self.rollback_checks=0;self.fail_at=None
    def allocate_once(self):
        m.need(not self.created and not list(self.directory.iterdir()))
        self.created=True
        file=self.directory/m.NAME
        with file.open("xb"):pass
        self.identity=((1,str(file.stat().st_ino)),((1,"ancestor"),(1,str(self.directory.stat().st_ino))))
        return self.identity
    def verify(self,name,expected=None,*,rollback=False):
        m.need(name==m.NAME and self.created)
        actual={p.name for p in self.directory.iterdir()}
        m.need(actual==({m.NAME,m.NAME+"-journal"} if rollback else {m.NAME}))
        p=self.directory/name
        ident=((1,str(p.stat().st_ino)),((1,"ancestor"),(1,str(self.directory.stat().st_ino))))
        m.need(ident==self.identity and (expected is None or ident==expected))
        if rollback:
            self.rollback_checks+=1
            m.need((self.directory/(name+"-journal")).stat().st_ino!=p.stat().st_ino)
            m.need(self.rollback_checks!=self.fail_at)
        return ident

def actual_runtime():
    with closing(sqlite3.connect(":memory:")) as db:return m.old._runtime(db)[:3]

class CustodyProbe(unittest.TestCase):
    def test_record_and_readback_unknown_never_authority(self):
        with tempfile.TemporaryDirectory() as d:
            store=FakeStore(d);runtime=actual_runtime()
            want=m._record_once(store,runtime_prefix=runtime)
            self.assertEqual(want["bounded_projection_micro"],0)
            self.assertEqual(want["residual_upper_bound_micro"],1790000)
            self.assertIs(want["unresolved_inventory"],True)
            self.assertFalse(want["live_authorized"]);self.assertFalse(want["custody_verified"])
            self.assertGreaterEqual(store.rollback_checks,2)
            self.assertEqual(m._read(store,store.identity,expected_identity=want["store_identity_sha256"],
              expected_policy=m.policy.digest(want),runtime_prefix=runtime),want)
            with self.assertRaises(PermissionError):m._record_once(store,runtime_prefix=runtime)
            for k,v in (("expected_identity","a"*64),("expected_policy","b"*64)):
                args=dict(expected_identity=want["store_identity_sha256"],expected_policy=m.policy.digest(want),runtime_prefix=runtime)
                args[k]=v
                with self.assertRaises(PermissionError):m._read(store,store.identity,**args)
    def test_existing_and_sidecars_refused(self):
        for name in (m.NAME,m.NAME+"-journal",m.NAME+"-wal",m.NAME+"-shm","unexpected"):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                (Path(d)/name).write_bytes(b"existing")
                with self.assertRaises(PermissionError):m._record_once(FakeStore(d),runtime_prefix=actual_runtime())
                self.assertEqual((Path(d)/name).read_bytes(),b"existing")
        with tempfile.TemporaryDirectory() as d:
            store=FakeStore(d);want=m._record_once(store,runtime_prefix=actual_runtime())
            (Path(d)/"unexpected").touch()
            with self.assertRaises(PermissionError):m._read(store,store.identity,
              expected_identity=want["store_identity_sha256"],expected_policy=m.policy.digest(want),runtime_prefix=actual_runtime())
    def test_transaction_interruptions_preserve_no_retry(self):
        for n in (1,2):
            with self.subTest(n=n),tempfile.TemporaryDirectory() as d:
                store=FakeStore(d);store.fail_at=n
                with self.assertRaises(PermissionError):m._record_once(store,runtime_prefix=actual_runtime())
                self.assertTrue((Path(d)/m.NAME).exists())
                with self.assertRaises(PermissionError):m._record_once(store,runtime_prefix=actual_runtime())
                with closing(sqlite3.connect(Path(d)/m.NAME)) as db:
                    self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(),[])
    def test_readback_tamper_and_fileid(self):
        for mode in ("changed_policy","extra_schema","fileid"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
                store=FakeStore(d);want=m._record_once(store,runtime_prefix=actual_runtime());p=Path(d)/m.NAME
                if mode=="fileid":
                    other=Path(d)/"other";other.write_bytes(p.read_bytes());other.replace(p)
                else:
                    with closing(sqlite3.connect(p)) as db:
                        if mode=="extra_schema":db.execute("CREATE TABLE extra(a)")
                        else:
                            bad=copy.deepcopy(want);bad["live_authorized"]=True
                            db.execute("UPDATE policy SET raw=?",(m.policy.canonical(bad),))
                        db.commit()
                with self.assertRaises(PermissionError):m._read(store,store.identity,
                    expected_identity=want["store_identity_sha256"],expected_policy=m.policy.digest(want),runtime_prefix=actual_runtime())
    def test_commit_return_lost_preserves_one_record_and_no_retry(self):
        with tempfile.TemporaryDirectory() as d:
            store=FakeStore(d);runtime=actual_runtime();connect=sqlite3.connect
            class LostCommit:
                def __init__(self,db):self.db=db
                def __getattr__(self,key):return getattr(self.db,key)
                def commit(self):
                    self.db.commit()
                    raise RuntimeError("COMMIT_RETURN_LOST")
            def open_db(filename,*a,**kw):
                db=connect(filename,*a,**kw)
                return LostCommit(db) if str(filename).endswith("?mode=rw") else db
            with patch.object(m.sqlite3,"connect",side_effect=open_db):
                with self.assertRaisesRegex(RuntimeError,"COMMIT_RETURN_LOST"):
                    m._record_once(store,runtime_prefix=runtime)
            with closing(connect(Path(d)/m.NAME)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM policy").fetchone(),(1,))
            with self.assertRaises(PermissionError):m._record_once(store,runtime_prefix=runtime)
    def test_postcommit_readback_lost_preserves_and_no_retry(self):
        with tempfile.TemporaryDirectory() as d:
            store=FakeStore(d);runtime=actual_runtime()
            with patch.object(m,"_read",side_effect=RuntimeError("READBACK_LOST")):
                with self.assertRaisesRegex(RuntimeError,"READBACK_LOST"):
                    m._record_once(store,runtime_prefix=runtime)
            with closing(sqlite3.connect(Path(d)/m.NAME)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM policy").fetchone(),(1,))
            with self.assertRaises(PermissionError):m._record_once(store,runtime_prefix=runtime)
    def test_exact_environment_names_no_secrets(self):
        m._environment_names(m.SAFE_ENV)
        for k in ("GENERAL_LAB_OWNER_PASSWORD","GENERAL_LAB_PGHOST","NEON_API_KEY",
                  "DEEPSEEK_API_KEY","OPENAI_API_KEY","GITHUB_TOKEN","PGPASSWORD","EXTRA"):
            with self.subTest(k=k),self.assertRaises(PermissionError):
                m._environment_names(set(m.SAFE_ENV)|{k})
        with self.assertRaises(PermissionError):m._environment_names(m.SAFE_ENV-{"PATH"})
        with self.assertRaises(PermissionError):m._environment_names(list(m.SAFE_ENV)+["Path"])
    def test_fixture_cannot_emit_native_marker(self):
        with tempfile.TemporaryDirectory() as d:
            store=FakeStore(d);want=m._record_once(store,runtime_prefix=actual_runtime())
            with patch.object(m,"_native_context"),self.assertRaises(PermissionError):
                m._receipt(store,store.identity,want)
    def test_native_guard_refuses_offline(self):
        if m.sys.platform!="win32":
            with self.assertRaises(PermissionError):m._native_context()
if __name__=="__main__":unittest.main()
