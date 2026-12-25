from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
import receipt_gate as g
import receipt_store as s

def fixture(serial=1, ident="PMID:34625401", observed="2026-12-25T17:48:00Z"):
    doc = dict(schema=g.VERSION,receipt_id=f"{serial:032x}",observed_at=observed,
               tool="horus_evidence",source="NCBI_PUBMED",identifier=ident,
               classification="PUBLIC_BIBLIOGRAPHIC_METADATA",
               limits=["NO_FULL_TEXT_VERIFICATION","NO_CLINICAL_INTERPRETATION"],
               source_response_sha256="b"*64,scope="LAB_ONLY",operational_go=False,
               personal_data=False,genomic_data=False,clinical_claims=False,
               synthetic_input=False,paid_calls=0)
    raw=json.dumps(doc,sort_keys=True,separators=(",", ":")).encode()
    return raw,hashlib.sha256(raw).hexdigest()

def mode(p):return stat.S_IMODE(p.stat().st_mode)
class Store(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve()
        self.path=self.base/"private"
        self.identity=s.initialize(self.path)
        self.db=self.path/s.NAME

    def rows(self):
        with closing(sqlite3.connect(self.db.as_uri()+"?mode=ro",uri=True)) as c:
            return c.execute("SELECT * FROM receipts ORDER BY receipt_id").fetchall()

    def test_modes_and_explicit_init(self):
        self.assertEqual(mode(self.path),0o700)
        self.assertEqual(mode(self.db),0o600)
        self.assertRaises(s.StoreDenied,s.initialize,self.path)
        self.assertEqual(self.rows(),[])

    def test_minimized_storage_only(self):
        raw,pin=fixture()
        result=s.record(self.path,self.identity,[(raw,pin)])
        self.assertEqual(result["recorded"],1)
        self.assertFalse(result["source_authenticated"])
        self.assertFalse(result["anti_rollback_verified"])
        self.assertFalse(result["cross_host_verified"])
        doc,expected,key=g.validate(raw,pin)
        self.assertEqual(self.rows(),[(doc["receipt_id"],expected,s.key_digest(key),"LAB_ONLY")])
        b=self.db.read_bytes()
        for forbidden in (raw,b"PMID:34625401",b"2026-12-25T17:48:00Z",b"NCBI_PUBMED",b"NO_FULL_TEXT_VERIFICATION"):
            self.assertNotIn(forbidden,b)
        self.assertEqual(sorted(p.name for p in self.path.iterdir()),[s.NAME])

    def test_repeat_and_semantic_duplicate(self):
        a=fixture()
        s.record(self.path,self.identity,[a])
        for item in (a,fixture(2),fixture(1,"PMID:99","2026-12-25T17:49:00Z")):
            self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[item])
        self.assertEqual(len(self.rows()),1)

    def test_wrong_store_identity(self):
        self.assertRaises(s.StoreDenied,s.record,self.path,"a"*32,[fixture()])
        self.assertEqual(self.rows(),[])

    def test_batch_atomicity_on_second_duplicate(self):
        a=fixture();b=fixture(2,"PMID:99")
        s.record(self.path,self.identity,[a])
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[b,a])
        self.assertEqual(len(self.rows()),1)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[b,b])
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(s.record(self.path,self.identity,[b])["recorded"],1)

    def test_input_corruption_refused_before_record(self):
        raw,pin=fixture()
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[(raw+b" ",pin)])
        self.assertEqual(len(self.rows()),0)
        doc=json.loads(raw);doc["clinical_claims"]=True
        bad=json.dumps(doc).encode()
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[(bad,hashlib.sha256(bad).hexdigest())])
        self.assertEqual(len(self.rows()),0)

    def test_missing_database_not_recreated(self):
        self.db.unlink()
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        self.assertFalse(self.db.exists())
        self.assertRaises(s.StoreDenied,s.initialize,self.path)

    def test_insecure_permissions_links_and_symlink(self):
        self.db.chmod(0o644)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        self.db.chmod(0o600)
        self.path.chmod(0o755)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        self.path.chmod(0o700)
        hard=self.base/"hard";os.link(self.db,hard)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        hard.unlink()
        link=self.base/"alias";link.symlink_to(self.path,target_is_directory=True)
        self.assertRaises(s.StoreDenied,s.record,link,self.identity,[fixture()])
        copy=self.path/"original";self.db.rename(copy);self.db.symlink_to(copy)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])

    def test_reopen_separate_process_cli_and_no_recreate(self):
        raw,pin=fixture()
        f=self.base/"fixture.json";f.write_bytes(raw)
        cmd=[sys.executable,"-B",str(Path(s.__file__)), "record","--store",str(self.path),
             "--store-id",self.identity,"--receipt",str(f),pin]
        first=subprocess.run(cmd,capture_output=True,text=True)
        second=subprocess.run(cmd,capture_output=True,text=True)
        self.assertEqual(first.returncode,0);self.assertEqual(second.returncode,2)
        self.assertEqual(json.loads(first.stdout)["status"],"METADATA_GUARD_RECORDED")
        self.assertNotIn("PMID",first.stdout+second.stderr)
        self.assertEqual(len(self.rows()),1)

    def test_lost_ack_after_record_and_process_exit(self):
        raw,pin=fixture()
        code = ("import os,sys,receipt_store as s; "
                "data=sys.stdin.buffer.read(); "
                "s.record(sys.argv[1],sys.argv[2],[(data,sys.argv[3])]); os._exit(86)")
        run=subprocess.run([sys.executable,"-B","-c",code,str(self.path),self.identity,pin],
                           input=raw,capture_output=True,cwd=Path(s.__file__).parent)
        self.assertEqual(run.returncode,86)
        self.assertEqual(run.stdout,b"")
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[(raw,pin)])
        self.assertEqual(len(self.rows()),1)

    def test_abrupt_uncommitted_sqlite_process_rolls_back(self):
        raw,pin=fixture()
        # Exercise the underlying local SQLite failure boundary only; not a
        # provider or host crash and not an operational dispatcher.
        code = ("import os,sys,receipt_store as s; data=sys.stdin.buffer.read(); "
                "rows=s.rows_from_receipts([(data,sys.argv[3])]); "
                "c=s.connect_rw(s.root_path(sys.argv[1])); "
                "c.execute('PRAGMA synchronous=FULL'); c.execute('BEGIN IMMEDIATE'); "
                "s.verify_database(c,sys.argv[2]); "
                "c.execute('INSERT INTO receipts VALUES(?,?,?,?)',rows[0]); os._exit(87)")
        run=subprocess.run([sys.executable,"-B","-c",code,str(self.path),self.identity,pin],
                           input=raw,capture_output=True,cwd=Path(s.__file__).parent)
        self.assertEqual(run.returncode,87)
        self.assertEqual(s.record(self.path,self.identity,[(raw,pin)])["recorded"],1)
        self.assertEqual(len(self.rows()),1)

    def test_gate_source_drift_denied_before_store(self):
        copied=self.base/"candidate";copied.mkdir()
        (copied/"receipt_store.py").write_bytes(Path(s.__file__).read_bytes())
        (copied/"receipt_gate.py").write_bytes(Path(g.__file__).read_bytes()+b"\n# altered\n")
        raw,pin=fixture();f=self.base/"fixture.json";f.write_bytes(raw)
        result=subprocess.run([sys.executable,"-B",str(copied/"receipt_store.py"),"record",
               "--store",str(self.path),"--store-id",self.identity,"--receipt",str(f),pin],
               capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(self.rows(),[])

    def test_cli_explicit_init_and_duplicate_init(self):
        cmd=[sys.executable,"-B",str(Path(s.__file__)),"init","--store",str(self.base/"another")]
        first=subprocess.run(cmd,capture_output=True,text=True)
        second=subprocess.run(cmd,capture_output=True,text=True)
        self.assertEqual(first.returncode,0);self.assertEqual(second.returncode,2)
        self.assertTrue(s.matches(s.ID_RX,json.loads(first.stdout)["store_id"]))

    def test_two_parallel_connections_single_effect(self):
        def attempt(_):
            try:s.record(self.path,self.identity,[fixture()]);return "APPLIED"
            except s.StoreDenied:return "DENIED"
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(attempt,range(4)))
        self.assertEqual(result.count("APPLIED"),1)
        self.assertEqual(len(self.rows()),1)

    def test_corrupt_file_stays_unchanged(self):
        b=b"not a database";self.db.write_bytes(b)
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        self.assertEqual(self.db.read_bytes(),b)

    def test_schema_drift_and_row_corruption(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE unexpected(x TEXT)")
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("DROP TABLE unexpected")
            conn.execute("INSERT INTO receipts VALUES(?,?,?,?)",("z"*32,"b"*64,"c"*64,"LAB_ONLY"))
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[fixture()])

    def test_failure_in_second_insert_rolls_back_without_retry(self):
        # Induce a real constraint failure, not a simulated replay success.
        a,b=fixture(),fixture(2,"PMID:99")
        s.record(self.path,self.identity,[a])
        self.assertRaises(s.StoreDenied,s.record,self.path,self.identity,[b,a])
        self.assertEqual(len(self.rows()),1)

if __name__=="__main__":unittest.main(verbosity=2)
