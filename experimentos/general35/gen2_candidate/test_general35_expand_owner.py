"""Offline transaction simulation only. Real PostgreSQL fixture remains mandatory."""
import contextlib,copy,hashlib,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
ROOT=Path(__file__).resolve().parent
BASE=ROOT/"dependencies"
manifest=(ROOT/"DEPENDENCIES.sha256").read_bytes()
assert hashlib.sha256(manifest).hexdigest()=="44c907ab7f66383012bcf323e65e6ec4fd0f65d8cb3eb68dbabefff5555c3941"
for line in manifest.decode("ascii").splitlines():
    digest,relative=line.split("  ",1)
    path=BASE/relative
    assert path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(BASE.resolve())
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,relative
sys.path.insert(0,str(BASE))
import scripts
scripts.__path__.insert(0,str(ROOT/"scripts"))
from scripts import general35_expand_owner as g

class Result:
    def __init__(self,data):self.data=data
    def fetchone(self):return (self.data,)

class Owner:
    def __init__(self,old,new,snapshot):
        self.autocommit=True;self.info=SimpleNamespace(transaction_status=SimpleNamespace(name="IDLE"))
        self.old=old;self.new=new;self.snapshot=snapshot;self.catalog={k:["fixture"] for k in g.SCHEMA_FIELDS};self.phase=1;self.events=[];self.inserts=[];self.locked=False;self.bad_state=False;self.bad_guard=False
    @contextlib.contextmanager
    def transaction(self):
        before=(self.phase,list(self.inserts))
        self.events.append("BEGIN");self.info.transaction_status.name="INTRANS";self.locked=False
        try:yield
        except BaseException:self.phase,self.inserts=before;self.events.append("ROLLBACK");raise
        else:self.events.append("COMMIT")
        finally:self.info.transaction_status.name="IDLE"
    def execute(self,sql,args=None):
        self.events.append(sql)
        if sql.startswith("SET "):return Result(None)
        if sql in (g.first.GUARD,g.ROLE_GUARD):return Result(not self.bad_guard)
        if "pg_namespace n JOIN pg_roles" in sql or "server_version_num" in sql:return Result(True)
        if sql==g.SCHEMA_SQL:return Result(copy.deepcopy(self.catalog))
        if sql==g.SNAPSHOT_SQL:return Result(copy.deepcopy(self.snapshot))
        if sql==g.STATE_SQL:
            phase=2 if len(self.inserts)==17 else self.phase
            result=g._expected_state(self.old,self.new,phase,self.snapshot["receipt"][1])
            if self.bad_state and phase==2:result["open_sessions"]=1
            return Result(result)
        if sql=="SELECT pg_advisory_xact_lock(350026,350035)":return Result(None)
        if sql==g.first.LOCK:self.locked=True;return Result(None)
        if sql.startswith("INSERT INTO"):
            assert self.locked
            self.inserts.append((sql,args))
            if len(self.inserts)==17:self.phase=2
            return Result(None)
        raise AssertionError(sql)

class Test(unittest.TestCase):
    def setUp(self):
        self.roles=g.expansion.ALL
        self.keys={r:Ed25519PrivateKey.generate() for r in self.roles}
        self.pins={r:dict(actor="new35-"+uuid4().hex,public=k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()) for r,k in self.keys.items()}
        self.users={r:(100+i,100+i) for i,r in enumerate(self.roles)}
        self.read=lambda:(copy.deepcopy(self.pins),copy.deepcopy(self.users))
        oldpins={r:self.pins[r] for r in g.review.ACCOUNTS};oldusers={r:self.users[r] for r in g.review.ACCOUNTS}
        newpins={r:self.pins[r] for r in g.expansion.ROLES};newusers={r:self.users[r] for r in g.expansion.ROLES}
        self.old=g.review.plan(oldpins,oldusers);self.oldpin=g.review.digest([g.review.DOMAIN,self.old])
        self.patch=patch.object(g,"PAIR_PIN",self.oldpin);self.patch.start();self.addCleanup(self.patch.stop)
        self.inventory=BASE/"docs/missoes/role_inventory35.json"
        self.epoch="a"*64
        self.new=g.expansion.next_plan(oldpins,oldusers,newpins,newusers,old_pin=self.oldpin,new_bundle=g.BUNDLE_PIN,
                                       epoch=self.epoch,prior_epochs=frozenset({g.review.EPOCH}),inventory=self.inventory)
        self.proposalpin=g.review.digest([g.expansion.DOMAIN,self.new])
        self.snapshot={k:[v,"b"*64] for k,v in g.COUNTS.items()}
        self.owner=Owner(self.old,self.new,self.snapshot)
        self.proofs=[]
    def invoke(self,role,user,frame):
        self.proofs.append(role)
        return self.keys[role].sign(frame)
    def kwargs(self):
        return dict(read_private=self.read,epoch=self.epoch,proposal_pin=self.proposalpin,
                    snapshot_pin=g.review.digest(self.snapshot),schema_pin=g.review.digest(self.owner.catalog),inventory=self.inventory)
    def rotate(self,**overrides):
        return g.rotate(self.owner,invoke_private=self.invoke,confirmed=True,**dict(self.kwargs(),**overrides))
    def test_happy_order_no_replay(self):
        result=self.rotate()
        self.assertEqual(result,dict(generation=2,members_verified=9,old_receipts_preserved=77,new_sessions_proven=False))
        self.assertEqual(self.proofs,list(self.roles))
        self.assertEqual(len(self.owner.inserts),17)
        self.assertEqual(sum("identity(" in sql for sql,_ in self.owner.inserts),7)
        self.assertEqual(sum("broker_member(" in sql for sql,_ in self.owner.inserts),9)
        self.assertEqual(self.owner.events.count("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"),3)
        self.assertLess(self.owner.events.index("SELECT pg_advisory_xact_lock(350026,350035)"),self.owner.events.index(g.first.LOCK))
        self.assertLess(self.owner.events.index(g.first.LOCK),self.owner.events.index(self.owner.inserts[0][0]))
        self.assertEqual(g.inspect_transition(self.owner,**self.kwargs()),result)
        with self.assertRaises(PermissionError):self.rotate()
        self.assertEqual(len(self.owner.inserts),17)
    def test_snapshot_and_guard_denied(self):
        with self.assertRaises(PermissionError):self.rotate(snapshot_pin="c"*64)
        self.owner.bad_guard=True
        with self.assertRaises(PermissionError):self.rotate()
        self.assertEqual(self.owner.inserts,[])
        self.assertEqual(self.proofs,[])
    def test_bad_proof_no_insert(self):
        with self.assertRaises(Exception):
            g.rotate(self.owner,confirmed=True,invoke_private=lambda role,u,f:self.keys["general"].sign(f),**self.kwargs())
        self.assertEqual(self.owner.inserts,[])
    def test_bad_readback_rollback(self):
        self.owner.bad_state=True
        with self.assertRaises(PermissionError):self.rotate()
        self.assertIn("ROLLBACK",self.owner.events)
        self.assertEqual(self.owner.inserts,[])
    def test_schema_pin_denies_definition_and_acl_drift(self):
        args=self.kwargs()
        for field in ("functions","triggers","membership","column_acl","column_definition","constraints","indexes"):
            with self.subTest(field=field):
                self.owner.catalog[field].append("changed")
                with self.assertRaises(PermissionError):self.rotate(**args)
                self.owner.catalog[field].pop()
        self.assertEqual(self.owner.inserts,[])
    def test_wrong_pin_no_sql(self):
        with self.assertRaises(PermissionError):self.rotate(proposal_pin="e"*64)
        self.assertEqual(self.owner.events,[])
    def test_explicit_confirmation_required(self):
        with self.assertRaises(PermissionError):g.rotate(self.owner,invoke_private=self.invoke,**self.kwargs())
        self.assertEqual(self.owner.events,[])
if __name__=="__main__":unittest.main()
