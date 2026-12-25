import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_stage_c7 import MISSION, REF, stage_c7, recover_c7, verify_c7

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "missoes" / "receipts" / (MISSION + ".json")
CALL = """import json,os,sys
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_stage_c7 import stage_c7,recover_c7
os.umask(0o077)
p=Path(sys.argv[1])
s=PrivateContentStore(p/'content.db')
c=Checkpoint(p/'checkpoint.db')
print(json.dumps(stage_c7(s,c,sys.argv[3]) if sys.argv[2]=='stage' else recover_c7(s,c)))
"""


class C7StageTests(unittest.TestCase):
    def test_reopen_and_replay_one_receipt_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            src = p / "c7.json"
            src.write_bytes(SOURCE.read_bytes())

            def invoke(*args):
                run = subprocess.run([sys.executable, "-c", CALL, str(p), *map(str, args)],
                                     cwd=ROOT, capture_output=True, text=True, timeout=20,
                                     check=True)
                return json.loads(run.stdout)

            first = invoke("stage", src)
            self.assertEqual(first["observations"], 2)
            self.assertEqual(first["provider_calls"], 0)
            self.assertIs(first["host_recovery_verified"], True)
            self.assertIs(first["historical_identity_bound"], False)
            self.assertIs(first["delivery_verified"], False)
            self.assertIs(first["learning_verified"], False)
            src.unlink()
            self.assertEqual(invoke("recover"), first)
            src.write_bytes(SOURCE.read_bytes())
            self.assertEqual(invoke("stage", src), first)
            src.unlink()
            self.assertEqual(invoke("recover"), first)
            with sqlite3.connect(p / "content.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(), (1,))
                self.assertEqual(db.execute("SELECT count(*) FROM content35_grant").fetchone(), (0,))
            with sqlite3.connect(p / "checkpoint.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(), (1,))

    def test_tampered_receipt_refused_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            s = PrivateContentStore(p / "content.db")
            c = Checkpoint(p / "checkpoint.db")
            bad = p / "bad"
            bad.write_bytes(SOURCE.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                stage_c7(s, c, bad)
            with sqlite3.connect(p / "content.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(), (0,))
            with sqlite3.connect(p / "checkpoint.db") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(), (0,))

    def test_partial_write_resumes_and_corruption_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            s = PrivateContentStore(p / "content.db")
            c = Checkpoint(p / "checkpoint.db")
            self.assertEqual(s.put(SOURCE.read_bytes()), REF)
            with self.assertRaises(ValueError):
                recover_c7(s, c)
            self.assertEqual(stage_c7(s, c, SOURCE)["observations"], 2)
            with sqlite3.connect(p / "checkpoint.db") as db:
                db.execute("DELETE FROM receipts")
            with self.assertRaises(ValueError):
                recover_c7(s, c)
            with sqlite3.connect(p / "content.db") as db:
                db.execute("UPDATE content35 SET value=? WHERE ref=?", (b"changed", REF))
            with self.assertRaises(ValueError):
                recover_c7(s, c)

    def test_wrong_input_refused(self):
        raw = SOURCE.read_bytes()
        for bad in (raw.decode(), b"", raw[:-1], raw.replace(b'false', b'true ', 1)):
            with self.subTest(bad_type=type(bad)), self.assertRaises(ValueError):
                verify_c7(bad)


if __name__ == "__main__":
    unittest.main()
