import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch
import receipt_gate as m

def encode(v):
    raw=json.dumps(v,sort_keys=True,separators=(",", ":")).encode()
    return raw,hashlib.sha256(raw).hexdigest()

def doc(tool="horus_evidence",ident="PMID:34625401",serial=1):
    source,klass,limits,synth=m.POLICIES[tool]
    return dict(schema=m.VERSION,receipt_id=f"{serial:032x}",observed_at="2026-12-25T17:48:00Z",
                tool=tool,source=source,identifier=ident,classification=klass,limits=list(limits),
                source_response_sha256="b"*64,scope="LAB_ONLY",operational_go=False,
                personal_data=False,genomic_data=False,clinical_claims=False,
                synthetic_input=synth,paid_calls=0)

class TestGate(unittest.TestCase):
    def test_all_five_allowlist(self):
        rows=[doc(),doc("horus_trials","NCT00896233",2),
              doc("horus_host","rs12345",3),doc("horus_timeline","SYNTHETIC_TIMELINE_NORMALIZED",4),
              doc("horus_ngs_status","SCAFFOLDED_NOT_CONNECTED",5)]
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):
            out=m.ReceiptSession().verify_batch([encode(r) for r in rows])
        self.assertEqual(len(out["receipts"]),5)
        self.assertFalse(out["source_authenticated"])
        self.assertFalse(out["source_response_verified"])
        self.assertFalse(out["full_text_verified"])
        self.assertEqual(out["provider_calls"],0)
    def test_doi(self):
        self.assertEqual(m.validate(*encode(doc(ident="DOI:10.1234/fixture.01")))[0]["identifier"],"DOI:10.1234/fixture.01")
    def test_pin_and_altered_payload(self):
        raw,pin=encode(doc())
        self.assertRaises(m.Denied,m.validate,raw+b" ",pin)
        self.assertRaises(m.Denied,m.validate,raw,"a"*64)
        self.assertRaises(m.Denied,m.validate,raw,None)
    def test_default_deny_unknown_or_claim(self):
        for update in ({"tool":"unknown"},{"source":"https://example.com"},
                       {"classification":"CLINICAL_EFFECT"},{"clinical_claims":True},
                       {"personal_data":True},{"genomic_data":True},{"operational_go":True},
                       {"paid_calls":1},{"paid_calls":False},{"scope":"LIVE"},
                       {"recommendation":"text"},{"limits":["NO_CLINICAL_INTERPRETATION"]},
                       {"identifier":"free text"},{"patient_id":"fiction"},
                       {"source_response_sha256":"tampered"}):
            with self.subTest(update=update):
                self.assertRaises(m.Denied,m.validate,*encode(dict(doc(),**update)))
    def test_reference_and_synthetic_boundaries(self):
        for row in (dict(doc("horus_host","rs12"),synthetic_input=False),
                    doc("horus_host","genotype:AA"),
                    doc("horus_timeline","real-event"),
                    doc("horus_ngs_status","CONNECTED")):
            self.assertRaises(m.Denied,m.validate,*encode(row))
    def test_calendar_and_type(self):
        for val in ("2026-02-30T10:00:00Z","2026-12-25T10:00:60Z","2026-12-25T10:00:00+00:00",None):
            self.assertRaises(m.Denied,m.validate,*encode(dict(doc(),observed_at=val)))
    def test_duplicate_key_and_nonfinite(self):
        for raw in (b'{"a":1,"a":2}',b'{"a":NaN}',b'{}',b'x'*13000):
            self.assertRaises(m.Denied,m.validate,raw,hashlib.sha256(raw).hexdigest())
    def test_replay_and_atomic_batch(self):
        g=m.ReceiptSession()
        a=encode(doc()); b=encode(doc("horus_trials","NCT00896233",2))
        self.assertRaises(m.Denied,g.verify_batch,[a,a])
        self.assertEqual(len(g.ids),0)
        g.verify_batch([a,b])
        self.assertRaises(m.Denied,g.verify_batch,[a])
        self.assertRaises(m.Denied,g.verify_batch,[encode(doc(serial=3))])
        self.assertRaises(m.Denied,g.verify_batch,[encode(dict(doc(ident="PMID:12"),observed_at="2026-12-25T17:49:00Z"))])
        self.assertEqual(len(g.ids),2)
        # Another timestamp is a different observation; no source uniqueness claim.
        self.assertEqual(len(g.verify_batch([encode(dict(doc(serial=3),observed_at="2026-12-25T17:49:00Z"))])["receipts"]),1)
    def test_doi_case_variant_replay(self):
        g=m.ReceiptSession()
        g.verify_batch([encode(doc(ident="DOI:10.1234/AbC"))])
        self.assertRaises(m.Denied,g.verify_batch,[encode(doc(ident="DOI:10.1234/abc",serial=2))])
    def test_cli_good_bad_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"receipt.json";raw,pin=encode(doc());p.write_bytes(raw)
            cmd=[sys.executable,"-B",str(pathlib.Path(m.__file__)),"--receipt",str(p),pin]
            x=subprocess.run(cmd,capture_output=True,text=True,check=False)
            self.assertEqual(x.returncode,0);self.assertEqual(json.loads(x.stdout)["status"],"METADATA_CONTRACT_VALID")
            y=subprocess.run(cmd+["--receipt",str(p),pin],capture_output=True,text=True,check=False)
            self.assertEqual(y.returncode,2);self.assertEqual(json.loads(y.stderr)["reason"],"REPLAY")
            p.write_bytes(raw+b" ")
            z=subprocess.run(cmd,capture_output=True,text=True,check=False)
            self.assertEqual(z.returncode,2);self.assertEqual(json.loads(z.stderr)["reason"],"PIN_MISMATCH")
    def test_symlink_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"receipt.json";p.write_bytes(b"x")
            link=pathlib.Path(d)/"link";link.symlink_to(p)
            self.assertRaises((OSError,m.Denied),m.read_regular,link)
            p.write_bytes(b"x"*13000)
            self.assertRaises(m.Denied,m.read_regular,p)

if __name__=="__main__":unittest.main(verbosity=2)
