"""Fixture public-marker review. No host, network, DB or real reviewer key."""
import copy,unittest
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core.colony_postgres_broker import canonical
from core import p3_public_review35 as m

class P3Review(unittest.TestCase):
    def test_four_public_markers(self):
        v=m.evaluate(m.public_manifest())
        self.assertEqual([x["role"] for x in v["findings"]],[r[0] for r in m.TARGETS])
        self.assertEqual(sum(x["receipt_count"] for x in v["findings"]),16)
        self.assertEqual(sum(x["public_get_count"] for x in v["findings"]),4)
        self.assertFalse(v["raw_receipt_signatures_independently_checked"])
        self.assertFalse(v["semantic_learning_proven"])
    def test_prospective_signed_reviews_distinct(self):
        keys=[Ed25519PrivateKey.generate(),Ed25519PrivateKey.generate()]
        pairs=[]
        for i,role in enumerate(m.REVIEWERS):
            key=keys[i];actor="new35-"+uuid4().hex;session=str(uuid4())
            verdict,frame=m.signed_own_memory(m.public_manifest(),role,str(i+1)*64,session,
                actor=actor,public=key.public_key().public_bytes_raw().hex(),seal="f"*64,signer=key)
            self.assertEqual(verdict["reviewer"],role)
            self.assertEqual(frame["frame"]["actor"],actor)
            self.assertEqual(frame["frame"]["session"],session)
            self.assertEqual(frame["frame"]["action"],"put_memory")
            self.assertEqual(frame["frame"]["args"],m.own_memory(verdict))
            key.public_key().verify(bytes.fromhex(frame["signature"]),canonical(frame["frame"]))
            from cryptography.exceptions import InvalidSignature
            with self.assertRaises(InvalidSignature):
                keys[1-i].public_key().verify(bytes.fromhex(frame["signature"]),canonical(frame["frame"]))
            pairs.append(frame["frame"]["args"])
        self.assertNotEqual(pairs[0],pairs[1])
    def test_marker_contraproofs(self):
        for k,v in (("role","vigia"),("ordinal",True),("municipality",5104203),
              ("prior_gen2_preserved",999),("actor_plugin_grant",True),("paid_usd",1),
              ("before_snapshot_sha256","f"*64),("raw_sha256","f"*64),("actual_public_get_calls",True),
              ("semantic_learning_proven",True)):
            bad=m.public_manifest();bad["records"][1][k]=v
            with self.subTest(k=k),self.assertRaises(PermissionError):m.evaluate(bad)
        bad=m.public_manifest();bad["records"][1]["journal_identity_sha256"]=bad["records"][0]["journal_identity_sha256"]
        with self.assertRaises(PermissionError):m.evaluate(bad)
        bad=m.public_manifest();bad["records"].reverse()
        with self.assertRaises(PermissionError):m.evaluate(bad)
        bad=m.public_manifest();bad["records"].append(copy.deepcopy(bad["records"][0]))
        with self.assertRaises(PermissionError):m.evaluate(bad)
    def test_scope_and_key_denial(self):
        key=Ed25519PrivateKey.generate();other=Ed25519PrivateKey.generate();session=str(uuid4())
        for role in ("engenharia","forrageiras","general"):
            with self.assertRaises(PermissionError):m.review(m.public_manifest(),role,"a"*64,session)
        with self.assertRaises(PermissionError):
            m.signed_own_memory(m.public_manifest(),"vigia","b"*64,session,actor="new35-"+uuid4().hex,
                public=other.public_key().public_bytes_raw().hex(),seal="f"*64,signer=key)
        with self.assertRaises(PermissionError):m.review(m.public_manifest(),"vigia","0"*64,session)
        forged=m.review(m.public_manifest(),"vigia","a"*64,session);forged["verdict"]="HALF"
        with self.assertRaises(PermissionError):m.own_memory(forged)
if __name__=="__main__":unittest.main()
