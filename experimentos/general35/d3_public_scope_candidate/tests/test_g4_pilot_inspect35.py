import unittest,sqlite3
from hashlib import sha256
from core import g4_pilot_inspect35 as m,d3_pilot_journal35 as j
class Inspect(unittest.TestCase):
 def setUp(self):
    self.db=sqlite3.connect(':memory:',isolation_level=None)
    for stmt in j.SCHEMA:self.db.execute(stmt)
    self.ident=('fixture',);job=m.a.ExpectedJob(m.HIST_JOB,m.HIST_WORKFLOW,m.HIST_HEAD,m.HIST_SOURCE,m.a.scope_pin())
    self.meta={'job':job.id,'code':m.CODE,'before':m.anchor.CURRENT_PIN,'possession':m.POSSESSION,'plan':'a'*64,'approval_transport':'b'*64}
    self.meta['review']=j.digest(['G4-FORRAGEIRAS-PILOT-OWN-RUN',job.id,self.meta['approval_transport'],self.meta['plan'],'forrageiras',5104203,m.anchor.CURRENT_PIN,m.POSSESSION])
    self.raw=j.meta_bytes(self.meta,self.ident);self.db.execute('INSERT INTO ctl VALUES(1,?)',(self.raw,));self.db.execute('PRAGMA user_version=41')
 def tearDown(self):self.db.close()
 def test_empty(self):
    r=m.summarize(self.db,self.ident);self.assertEqual(r['event_count'],0);self.assertIsNone(r['pending_open_expired_at_stop'])
 def test_pending_expired(self):
    frame={'action':'open','issued':1798492500,'expires':1798492620}
    value={'plan':self.meta['plan'],'phase':'open','before':self.meta['before'],'signed_request':{'frame':frame},'request_sha256':j.digest(frame)}
    payload=m.canonical(value);j.append_event(self.db,self.raw,0,'open','PENDING',sha256(payload).hexdigest(),payload);self.db.execute('PRAGMA user_version=42')
    r=m.summarize(self.db,self.ident);self.assertEqual(r['event_count'],1);self.assertTrue(r['pending_open_expired_at_stop'])
 def test_bad_id(self):
    with self.assertRaises(Exception):m.summarize(self.db,('different',))
 def test_wrong_meta(self):
    self.db.execute('UPDATE ctl SET meta=?',(j.meta_bytes(dict(self.meta,job='0'*64),self.ident),))
    with self.assertRaises(Exception):m.summarize(self.db,self.ident)
 def test_wrong_header(self):
    self.db.execute('PRAGMA user_version=0')
    with self.assertRaises(Exception):m.summarize(self.db,self.ident)
if __name__=='__main__':unittest.main(verbosity=2)
