import hashlib, json, sqlite3, tempfile, unittest
from pathlib import Path
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore
from core.micelio_public_evidence import stage,recover_for_host,validate
ROOT=Path(__file__).resolve().parents[1]
RAW=(ROOT/'evidence'/'fontes_public_evidence_20261224.json').read_bytes()
HASH='171a0a45d88336eeec96f42af4905a555da684f29f59d7f789665d3dd7d905ab'
class PublicEvidenceTests(unittest.TestCase):
    def test_stage_and_reopen_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); a=PrivateContentStore(p/'content'); b=Checkpoint(p/'checkpoint')
            self.assertEqual(stage(a,b,RAW,HASH),'sha256:'+HASH)
            a=PrivateContentStore(p/'content'); b=Checkpoint(p/'checkpoint')
            r=recover_for_host(a,b,RAW,HASH);self.assertFalse(r['delivery_verified']);self.assertFalse(r['learning_verified']);self.assertFalse(r['historical_identity_bound'])
            stage(a,b,RAW,HASH)
            with sqlite3.connect(p/'content') as db:
                self.assertEqual(db.execute('SELECT count(*) FROM content35').fetchone(),(1,))
                self.assertEqual(db.execute('SELECT count(*) FROM content35_grant').fetchone(),(0,))
            with sqlite3.connect(p/'checkpoint') as db:self.assertEqual(db.execute('SELECT count(*) FROM receipts').fetchone(),(1,))
            with sqlite3.connect(p/'content') as db:db.execute('UPDATE content35 SET value=?',(b'altered',))
            with self.assertRaises(ValueError):recover_for_host(a,b,RAW,HASH)
    def test_fail_closed_flags_source_and_digest(self):
        self.assertEqual(len(validate(RAW,HASH)['records']),7)
        with self.assertRaises(ValueError):validate(RAW+b' ',HASH)
        for key in ('learning_verified','historical_identity_bound','delivery_verified','independent_agent_call'):
            x=json.loads(RAW);x['not_claims'][key]=True;raw=json.dumps(x).encode()
            with self.assertRaises(ValueError):validate(raw,hashlib.sha256(raw).hexdigest())
        x=json.loads(RAW);x['records'][0]['source']='https://example.org/';raw=json.dumps(x).encode()
        with self.assertRaises(ValueError):validate(raw,hashlib.sha256(raw).hexdigest())
if __name__=='__main__':unittest.main()
