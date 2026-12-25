import unittest,sqlite3,tempfile,threading
from pathlib import Path
from dataclasses import replace
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
import intake_gate_fixture as m
def h(c,n=64):return c*n
class T(unittest.TestCase):
 def setUp(self):
  self.old=m.Prior(1,"general35_intake",h("a"),h("b"),111,h("c",40),h("d"),1000)
  self.plan=m.Plan(2,"general35_intake_v2",1,h("e"),h("f"),222,h("a",40),1001,1601,h("d"),h("0"))
  self.obs=m.Observation(self.plan.destination,222,self.plan.commit,1,"workflow_dispatch","refs/heads/main",True,True,1005,h("1"),1436)
  self.db=sqlite3.connect(":memory:",isolation_level=None);self.addCleanup(self.db.close)
  self.j=m.Journal(self.db,clock=lambda:1010)
  self.db.execute("INSERT INTO intake_gate_fixture VALUES(?,?,?,?,?,?,?,?,?,'EXPIRED')",(1,self.old.destination,self.old.challenge,self.old.recipient_sha,self.old.run,self.old.commit,self.old.evidence_sha,self.old.expired_at,None))
 def test_success_replay_prior_retained(self):
  self.assertEqual(self.j.begin(self.old,self.plan,self.obs,1010)["state"],"CHECKING")
  self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,self.obs,1010)
  self.assertEqual(self.db.execute("SELECT serial,state FROM intake_gate_fixture ORDER BY serial").fetchall(),[(1,"EXPIRED"),(2,"CHECKING")])
 def test_expired(self):
  self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,self.obs,1601)
 def test_future(self):
  self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,replace(self.obs,deposited_at=1011),1010)
 def test_mismatch(self):
  for key,value in {"destination":"general35_intake","run":111,"commit":self.old.commit,"attempt":2,"verify_success":False,"relay_success":False,"branch":"refs/heads/dev","size":1435}.items():
   self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,replace(self.obs,**{key:value}),1010)
 def test_reuse(self):
  for key,value in {"destination":self.old.destination,"recipient_sha":self.old.recipient_sha,"run":self.old.run,"intake_serial":1,"broker_generation":2,"prior_sha":h("2"),"commit":self.old.commit}.items():
   self.assertRaises(PermissionError,self.j.begin,self.old,replace(self.plan,**{key:value}),self.obs,1010)
  self.assertEqual(self.db.execute("SELECT count(*) FROM intake_gate_fixture").fetchone(),(1,))
 def test_challenge_bound(self):
  for key,value in {"nonce":h("3"),"destination":"other","recipient_sha":h("2"),"intake_serial":3,"prior_sha":h("2"),"commitment":h("4")}.items():
   self.assertNotEqual(self.plan.challenge,replace(self.plan,**{key:value}).challenge)
 def test_pre_dispatch_challenge_not_circular(self):
  self.assertEqual(self.plan.challenge,replace(self.plan,run=333,commit=h("3",40),approved_at=1002,expires_at=1602).challenge)
  self.assertRaises(PermissionError,self.j.begin,self.old,replace(self.plan,run=333),self.obs,1010)
 def test_encrypted_custody_fixture(self):
  # Fresh synthetic key in process only. Never print or write it.
  password=b"fixture-only-not-a-real-password"
  key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
  encrypted=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(password))
  self.assertTrue(encrypted.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"))
  self.assertRaises((TypeError,ValueError),serialization.load_pem_private_key,encrypted,None)
  self.assertRaises(ValueError,serialization.load_pem_private_key,encrypted,b"wrong")
  restored=serialization.load_pem_private_key(encrypted,password)
  self.assertEqual(key.public_key().public_numbers(),restored.public_key().public_numbers())
 def test_file_reopen_cannot_replay(self):
  with tempfile.TemporaryDirectory() as root:
   p=Path(root)/"fixture.sqlite"
   with sqlite3.connect(p,isolation_level=None) as db:
    j=m.Journal(db,clock=lambda:1010)
    db.execute("INSERT INTO intake_gate_fixture VALUES(?,?,?,?,?,?,?,?,?,'EXPIRED')",(1,self.old.destination,self.old.challenge,self.old.recipient_sha,self.old.run,self.old.commit,self.old.evidence_sha,self.old.expired_at,None))
    self.assertEqual(j.begin(self.old,self.plan,self.obs,1010),{"state":"CHECKING","identity_bound":False,"enrollment_permitted":False})
   db.close()
   reopened=sqlite3.connect(p,isolation_level=None)
   try:
    again=m.Journal(reopened,clock=lambda:1011)
    self.assertRaises(PermissionError,again.begin,self.old,self.plan,self.obs,1011)
    self.assertEqual(reopened.execute("SELECT serial,state FROM intake_gate_fixture ORDER BY serial").fetchall(),[(1,"EXPIRED"),(2,"CHECKING")])
   finally:reopened.close()
 def test_caller_transaction_not_rolled_back(self):
  self.db.execute("BEGIN")
  self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,self.obs,1010)
  self.assertTrue(self.db.in_transaction)
  self.assertEqual(self.db.execute("SELECT count(*) FROM intake_gate_fixture").fetchone(),(1,))
  self.db.rollback()
 def test_prior_commit_and_expiration_are_pinned(self):
  forged=replace(self.old,commit=h("9",40),expired_at=900)
  plan=replace(self.plan,commit=self.old.commit,approved_at=901,expires_at=1501)
  obs=replace(self.obs,commit=self.old.commit,deposited_at=905)
  self.assertRaises(PermissionError,self.j.begin,forged,plan,obs,910)
  self.assertEqual(self.db.execute("SELECT serial,commit_sha,not_after,state FROM intake_gate_fixture").fetchall(),[(1,self.old.commit,self.old.expired_at,"EXPIRED")])
  self.assertRaises(PermissionError,self.j.begin,replace(self.old,expired_at=999),self.plan,self.obs,1010)
  self.assertRaises(PermissionError,self.j.begin,replace(self.old,commit=h("9",40)),self.plan,self.obs,1010)
 def test_plan_and_packet_hash_persist(self):
  self.j.begin(self.old,self.plan,self.obs,1010)
  self.assertEqual(self.db.execute("SELECT commit_sha,evidence_sha,not_after,plan_sha FROM intake_gate_fixture WHERE serial=2").fetchone(),(self.plan.commit,self.obs.packet_sha,self.plan.expires_at,m.digest(m.asdict(self.plan))))
 def test_default_isolation_rejected(self):
  db=sqlite3.connect(":memory:")
  try:self.assertRaises(PermissionError,m.Journal,db,clock=lambda:1010)
  finally:db.close()

 def test_clock_revalidated_under_real_write_lock(self):
  with tempfile.TemporaryDirectory() as root:
   path=Path(root)/"locked.sqlite"
   db=sqlite3.connect(path,isolation_level=None)
   m.Journal(db,clock=lambda:1600)
   db.execute("INSERT INTO intake_gate_fixture VALUES(?,?,?,?,?,?,?,?,?,'EXPIRED')",(1,self.old.destination,self.old.challenge,self.old.recipient_sha,self.old.run,self.old.commit,self.old.evidence_sha,self.old.expired_at,None))
   ready=threading.Event();go=threading.Event();waiting=threading.Event();result=[];clock=[1600]
   def work():
    with sqlite3.connect(path,isolation_level=None,timeout=3) as second:
     j=m.Journal(second,clock=lambda:clock[0])
     second.set_trace_callback(lambda sql:waiting.set() if sql=="BEGIN IMMEDIATE" else None)
     ready.set();go.wait(3)
     try:result.append(j.begin(self.old,self.plan,self.obs,1600))
     except PermissionError:result.append("denied")
   t=threading.Thread(target=work);t.start()
   try:
    self.assertTrue(ready.wait(3));db.execute("BEGIN IMMEDIATE");go.set();self.assertTrue(waiting.wait(3));clock[0]=1601;db.commit();t.join(4)
    self.assertFalse(t.is_alive());self.assertEqual(result,["denied"])
    self.assertEqual(db.execute("SELECT serial,state FROM intake_gate_fixture").fetchall(),[(1,"EXPIRED")])
   finally:
    if db.in_transaction:db.rollback()
    go.set();t.join(4);db.close()
 def test_clock_expiry_before_commit_rolls_back(self):
  ticks=iter([1600,1601]);self.j.clock=lambda:next(ticks)
  self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,self.obs,1599)
  self.assertFalse(self.db.in_transaction)
  self.assertEqual(self.db.execute("SELECT count(*) FROM intake_gate_fixture").fetchone(),(1,))
 def test_clock_rollback_and_failure(self):
  for ticks in ([1009,1011],[1011,1010],[1010,None],[1010]):
   it=iter(ticks);self.j.clock=lambda:next(it)
   self.assertRaises(PermissionError,self.j.begin,self.old,self.plan,self.obs,1010)
   self.assertFalse(self.db.in_transaction)
   self.assertEqual(self.db.execute("SELECT count(*) FROM intake_gate_fixture").fetchone(),(1,))

if __name__=="__main__":
 unittest.main(verbosity=2)
