import json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_receipt_verify import PINS, PREFIX
from core.micelio_fontes_stage35 import stage_all, recover_all

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"docs"/"missoes"/"receipts"
def copy_pinned(src):
    src.mkdir()
    for cycle in PINS:
        name=PREFIX+str(cycle)+".json"
        shutil.copy2(SOURCE/name,src/name)

CALL="""import json,sys,os
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_stage35 import stage_all,recover_all
os.umask(0o077)
p=Path(sys.argv[1]);s=PrivateContentStore(p/'content.db');c=Checkpoint(p/'checkpoint.db')
print(json.dumps(stage_all(s,c,sys.argv[3]) if sys.argv[2]=='stage' else recover_all(s,c)))
"""
class StagePublicFontesTests(unittest.TestCase):
    def test_real_processes_recover_without_source_and_no_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);src=p/"source";copy_pinned(src)
            def invoke(*args):
                out=subprocess.run([sys.executable,"-c",CALL,str(p),*map(str,args)],cwd=ROOT,capture_output=True,text=True,timeout=20,check=True)
                return json.loads(out.stdout)
            first=invoke("stage",src)
            self.assertEqual(first["observation_count"],19)
            shutil.rmtree(src)
            self.assertEqual(first,invoke("recover"))
            copy_pinned(src)
            self.assertEqual(first,invoke("stage",src))
            shutil.rmtree(src)
            self.assertEqual(first,invoke("recover"))
            for key in ("historical_identity_bound","delivery_verified","learning_verified"):self.assertIs(first[key],False)
            with sqlite3.connect(p/"content.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(),(4,))
                self.assertEqual(db.execute("SELECT count(*) FROM content35_grant").fetchone(),(0,))
            with sqlite3.connect(p/"checkpoint.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(),(4,))
    def test_prevalidate_all_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);src=p/"source";copy_pinned(src)
            bad=src/(PREFIX+"5.json");bad.write_bytes(bad.read_bytes()+b" ")
            s=PrivateContentStore(p/"content");c=Checkpoint(p/"checkpoint")
            with self.assertRaises(ValueError):stage_all(s,c,src)
            with sqlite3.connect(p/"content") as db:self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(),(0,))
            with sqlite3.connect(p/"checkpoint") as db:self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(),(0,))
    def test_partial_stage_recovers_after_idempotent_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s=PrivateContentStore(p/"content");c=Checkpoint(p/"checkpoint")
            s.put((SOURCE/(PREFIX+"2.json")).read_bytes())
            with self.assertRaises(ValueError):recover_all(s,c)
            self.assertEqual(stage_all(s,c,SOURCE)["observation_count"],19)
            with sqlite3.connect(p/"content") as db:self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(),(4,))
    def test_same_inode_store_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s=PrivateContentStore(p/"content")
            os.link(p/"content",p/"alias")
            c=Checkpoint(p/"alias")
            with self.assertRaises(ValueError):stage_all(s,c,SOURCE)
    def test_corruption_and_missing_checkpoint_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s=PrivateContentStore(p/"content");c=Checkpoint(p/"checkpoint");stage_all(s,c,SOURCE)
            with sqlite3.connect(p/"checkpoint") as db:db.execute("DELETE FROM receipts WHERE doc LIKE '%-c5'")
            with self.assertRaises(ValueError):recover_all(s,c)
            with sqlite3.connect(p/"content") as db:db.execute("UPDATE content35 SET value=? WHERE ref=?",(b"altered","sha256:"+PINS[2][0]))
            with self.assertRaises(ValueError):recover_all(s,c)
            with self.assertRaises(ValueError):stage_all(s,c,SOURCE)
if __name__=="__main__":unittest.main()
