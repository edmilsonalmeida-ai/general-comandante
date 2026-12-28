import hashlib, sqlite3, tempfile, unittest
from pathlib import Path
from core import d3_pilot_journal35 as p
class TestJournal(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'j.sqlite'
        self.db=sqlite3.connect(self.path,isolation_level=None);self.meta=p.meta_bytes({k:'a'*64 for k in p.KEYS},[1,2])
        for stmt in p.SCHEMA:self.db.execute(stmt)
        self.db.execute('INSERT INTO ctl VALUES(1,?)',(self.meta,))
    def tearDown(self):self.db.close();self.temp.cleanup()
    def append(self,i,evidence=b'packet'):
        phase,state=p.expected_step(i)
        value=hashlib.sha256(evidence).hexdigest() if evidence else 'b'*64
        self.db.execute('BEGIN IMMEDIATE')
        try:p.append_event(self.db,self.meta,i,phase,state,value,evidence);self.db.commit()
        except BaseException:self.db.rollback();raise
    def test_exact_closed_chain_and_reopen_get(self):
        for i in range(10):self.append(i,b'public-only fixture' if i==5 else b'packet')
        with sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True) as rd:
            rows,chain=p.audit(rd,self.meta);self.assertEqual(len(rows),10);self.assertEqual(chain,rows[-1][-1])
            self.assertEqual(rd.execute('SELECT raw FROM evidence WHERE id=6').fetchone(),(b'public-only fixture',))
    def test_replay_and_skip(self):
        self.append(0)
        for i in [0,2,10]:
            with self.assertRaises(Exception):self.append(i)
        self.assertEqual(len(p.audit(self.db,self.meta)[0]),1)
    def test_get_requires_evidence(self):
        for i in range(5):self.append(i)
        with self.assertRaises(Exception):self.append(5,None)
        self.assertEqual(len(p.audit(self.db,self.meta)[0]),5)
        self.assertEqual(self.db.execute('SELECT count(*) FROM evidence').fetchone(),(5,))
    def test_tampered_event_and_evidence(self):
        for i in range(6):self.append(i,b'raw' if i==5 else b'packet')
        self.db.execute("UPDATE evidence SET raw=x'00' WHERE id=6")
        with self.assertRaises(Exception):p.audit(self.db,self.meta)
        self.db.execute("UPDATE evidence SET raw=? WHERE id=6",(b'raw',))
        self.db.execute("UPDATE event SET pin=? WHERE seq=1",('c'*64,))
        with self.assertRaises(Exception):p.audit(self.db,self.meta)
    def test_wrong_meta(self):
        with self.assertRaises(Exception):p.audit(self.db,b'wrong')
    def test_no_evidence_for_pending(self):
        with self.assertRaises(Exception):self.append(0,None)
        self.assertEqual(p.audit(self.db,self.meta)[0],[])
    def test_non_native_constructor_refuses(self):
        if p.sys.platform!='win32':
            with self.assertRaises(Exception):p.PilotJournal(None,None,None,None,{})

if __name__=="__main__": unittest.main(verbosity=2)
