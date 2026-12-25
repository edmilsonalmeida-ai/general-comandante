import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core import micelio_fontes_stage_c9 as c9

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "missoes" / "receipts" / (c9.MISSION + ".json")
CALL = """import json,os,sys
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_fontes_stage_c9 import stage_c9,recover_c9
os.umask(0o077)
p=Path(sys.argv[1])
s=PrivateContentStore(p/'content.db')
c=Checkpoint(p/'checkpoint.db')
print(json.dumps(stage_c9(s,c,sys.argv[3]) if sys.argv[2]=='stage' else recover_c9(s,c)))
"""


class C9StageTests(unittest.TestCase):
    def test_exact_receipt_separates_one_plugin_observation_and_editorial(self):
        raw = SOURCE.read_bytes()
        self.assertEqual(len(raw), c9.SIZE)
        self.assertEqual(sha256(raw).hexdigest(), c9.DIGEST) # receipt, not raw HTTP
        x = c9.verify_c9(raw)
        self.assertEqual(x["observations"], 1)
        self.assertEqual(x["editorial_crosschecks"], 1)
        self.assertIs(x["editorial_counted_as_plugin_observation"], False)
        self.assertIs(x["raw_http_sha256_recomputed"], False)
        self.assertIs(x["fulltext_verified"], False)
        self.assertIs(x["license_verified"], False)
        self.assertIs(x["preprint_counted_as_independent_study"], False)
        self.assertEqual(x["retraction_status"], "not_determined")

    def test_reopen_replay_preserves_previous_stage_without_grants(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            src = p/"c9.json"
            src.write_bytes(SOURCE.read_bytes())
            # Unrelated host-only test sentinel, NOT an earlier source receipt.
            old = b"unrelated-test-sentinel"
            s = PrivateContentStore(p/"content.db")
            c = Checkpoint(p/"checkpoint.db")
            oldref=s.put(old)
            oldhash=sha256(old).hexdigest()
            c.record_verified("prior-test-sentinel",oldhash,1,1,old)
            def invoke(*args):
                run = subprocess.run([sys.executable,"-B","-c",CALL,str(p),*map(str,args)],
                                     cwd=ROOT,capture_output=True,text=True,timeout=20,check=True)
                return json.loads(run.stdout)
            first=invoke("stage",src)
            self.assertEqual(first["observations"],1)
            self.assertEqual(first["provider_calls"],0)
            self.assertIs(first["host_recovery_verified"],True)
            for k in ("historical_identity_bound","delivery_verified","learning_verified","independent_review"):
                self.assertIs(first[k],False)
            src.unlink()
            self.assertEqual(invoke("recover"),first)
            src.write_bytes(SOURCE.read_bytes())
            self.assertEqual(invoke("stage",src),first)
            src.unlink()
            self.assertEqual(invoke("recover"),first)
            with closing(sqlite3.connect(p/"content.db")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(),(2,))
                self.assertEqual(db.execute("SELECT value FROM content35 WHERE ref=?",(oldref,)).fetchone(),(old,))
                self.assertEqual(db.execute("SELECT count(*) FROM content35_grant").fetchone(),(0,))
            with closing(sqlite3.connect(p/"checkpoint.db")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(),(2,))
                self.assertEqual(db.execute("SELECT count(*) FROM receipts WHERE doc=?",(c9.DOC,)).fetchone(),(1,))
            self.assertTrue(c.verify_receipt("prior-test-sentinel",oldhash,1,1,old))

    def test_wrong_input_and_tampered_bytes_refused_before_write(self):
        raw=SOURCE.read_bytes()
        for bad in (raw.decode(),b"",raw[:-1],raw.replace(b"2025",b"2024",1)):
            with self.subTest(bad_type=type(bad)),self.assertRaises(ValueError):
                c9.verify_c9(bad)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            s=PrivateContentStore(p/"content.db")
            c=Checkpoint(p/"checkpoint.db")
            bad=p/"bad.json"
            bad.write_bytes(raw+b" ")
            with self.assertRaises(ValueError):c9.stage_c9(s,c,bad)
            with closing(sqlite3.connect(p/"content.db")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM content35").fetchone(),(0,))
            with closing(sqlite3.connect(p/"checkpoint.db")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(),(0,))

    def test_partial_stage_recovery_and_corruption_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            s=PrivateContentStore(p/"content.db")
            c=Checkpoint(p/"checkpoint.db")
            self.assertEqual(s.put(SOURCE.read_bytes()),c9.REF)
            with self.assertRaises(ValueError):c9.recover_c9(s,c)
            self.assertEqual(c9.stage_c9(s,c,SOURCE)["observations"],1)
            with closing(sqlite3.connect(p/"checkpoint.db")) as db,db:
                db.execute("UPDATE b1_receipt_hashes SET digest=? WHERE doc=?",("f"*64,c9.DOC))
            with self.assertRaises(ValueError):c9.recover_c9(s,c)
            with self.assertRaises(ValueError):c9.stage_c9(s,c,SOURCE)
            with closing(sqlite3.connect(p/"content.db")) as db,db:
                db.execute("UPDATE content35 SET value=? WHERE ref=?",(b"changed",c9.REF))
            with self.assertRaises(ValueError):c9.recover_c9(s,c)
            with self.assertRaises(ValueError):c9.stage_c9(s,c,SOURCE)

    def test_semantic_guard_refuses_conflation_even_if_bad_fixture_repinned(self):
        # Temporary test-only patch simulates a mistaken new content pin.
        # Production always uses the immutable exact pin above.
        def reject(change):
            d=json.loads(SOURCE.read_bytes())
            change(d)
            raw=json.dumps(d,ensure_ascii=False,indent=2).encode()+b"\n"
            with patch.object(c9,"SIZE",len(raw)),patch.object(c9,"DIGEST",sha256(raw).hexdigest()):
                with self.assertRaises(ValueError):c9.verify_c9(raw)
        changes=[
            lambda d:d["observations"].append(d["editorial_crosscheck"]),
            lambda d:d["observations"][0]["result"].update(doi=c9.PREPRINT),
            lambda d:d["observations"][0]["result"].update(authors_provenance="unknown"),
            lambda d:d["observations"][0]["result"].update(fulltext_verified=True),
            lambda d:d["observations"][0]["result"].update(license_status="CC-BY"),
            lambda d:d["observations"][0].update(raw_http_sha256_recomputed=True),
            lambda d:d["editorial_crosscheck"].update(counted_as_plugin_observation=True),
            lambda d:d["editorial_crosscheck"].update(reported_sha256="a"*64),
            lambda d:d["editorial_crosscheck"].update(license_verified=True),
            lambda d:d["editorial_crosscheck"]["related_preprint"].update(counted_as_independent_study=True),
            lambda d:d["editorial_crosscheck"].update(authors_provenance="unknown"),
            lambda d:d.update(schema="wrong"),
            lambda d:d["editorial_crosscheck"].update(volume=99),
            lambda d:d["editorial_crosscheck"]["related_preprint"].update(date="2025-04-01"),
            lambda d:d["editorial_crosscheck"]["related_preprint"].update(relationship="independent"),
            lambda d:d["observations"][0]["result"].update(extra="unexpected"),
            lambda d:d["limitations"].pop("preprint_not_independent_study"),

        ]
        for i,change in enumerate(changes):
            with self.subTest(variant=i):reject(change)


if __name__=="__main__":unittest.main()
