"""P3 review wire fixture; real signatures + SQLite :memory:, fake DB/host."""
import copy,hashlib,json,queue,sqlite3,threading,time,unittest
from contextlib import contextmanager
from datetime import datetime,timezone
from unittest.mock import patch
from uuid import uuid4
from pathlib import Path
import importlib.util,sys,core

ROOT=Path(__file__).resolve().parents[3]
OLD=ROOT/"experimentos/general35/d3_public_scope_candidate"
V2=ROOT/"experimentos/general35/g4_pilot_v2_candidate"
core.__path__=[str(OLD/"core")]+list(core.__path__)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec)
    sys.modules[name]=mod;spec.loader.exec_module(mod);setattr(core,name.rpartition(".")[2],mod);return mod
load("core.d3_public_scope35",V2/"scope.py")
load("core.d3_native_admission_review35",V2/"admission.py")
load("core.d3_public_actor35",V2/"actor.py")
from core import p3_review_runtime35 as m,p3_review_journal35 as j,p3_public_review35 as r,p3_receipt_review35 as ev,p3_review_anchor35 as anchor
from core.ring9_host_readback import OLD_RECEIPT_PIN
import test_ring9_runtime as f

class Journal:
    def __init__(self,meta,role,lease,files):
        self.role=role;self.ident=("fixture",);self.input=meta;self.meta=j.meta_bytes(meta,self.ident);self.seq=0
        self.lease=lease;self.verify_files=files
        self.db=sqlite3.connect(":memory:",isolation_level=None)
        for stmt in j.SCHEMA:self.db.execute(stmt)
        self.db.execute("INSERT INTO ctl VALUES(1,?)",(self.meta,))
    def verify(self,rollback):
        m.require(rollback is False and self.lease() is True and self.verify_files() is True);return self.ident
    def append(self,phase,state,value,evidence=None):
        self.db.execute("BEGIN")
        try:j.append_event(self.db,self.meta,self.seq,phase,state,value,evidence);self.db.commit()
        except BaseException:self.db.rollback();raise
        self.seq+=1
    def summary(self):return j.audit(self.db,self.meta)[1]
class Row:
    def __init__(self,value):self.value=value
    def fetchone(self):return (self.value,)
class Conn:
    autocommit=True
    def __init__(self,base):self.state=copy.deepcopy(base);self.calls=0;self.transactions=0
    @contextmanager
    def transaction(self):
        self.transactions+=1;yield
    def execute(self,sql,params=None):
        if sql!=m.DISPATCH:return None
        q=json.loads(params[0]);self.calls+=1;actor=q["actor"];session=q["session"];op=q["action"];args=q["args"]
        data=session if op in ("open","close") else {"key":args["key"],"version":1}
        raw=canonical(data).decode()
        receipt={"receipt_id":str(uuid4()),"generation":2,"agent_id":actor,"session_id":session,"action":op,
                 "subject":args.get("key",session),"request_sha256":q["request_sha256"],"result_sha256":hashlib.sha256(raw.encode()).hexdigest(),
                 "repeated":False,"recorded_at":datetime.now(timezone.utc).isoformat()}
        self.state["receipts"].append(receipt)
        if op=="open":self.state["sessions"].append({"session_id":session,"agent_id":actor,"closed":False})
        elif op=="close":self.state["sessions"][-1]["closed"]=True
        else:self.state["memories"].append({"agent_id":actor,"key":args["key"],"version":1,"ref":args["value"]})
        return Row({"receipt":receipt,"result_text":raw})
from core.colony_postgres_broker import canonical,Authenticator,Binding,Broker
from core.colony_registry import ColonyRegistry
from core.ring9_runtime import Ring
def fixture_bundle():
    groups=[]
    for role in ev.ROLES:
        records=[]
        for kind,action in ev.STEPS:
            req=hashlib.sha256((role+kind+"request").encode()).hexdigest()
            result=hashlib.sha256((role+kind+"result").encode()).hexdigest()
            records.append(dict(kind=kind,action=action,generation=2,repeated=False,request_sha256=req,result_sha256=result,
                commitment_sha256=ev.commitment(role,kind,action,req,result)))
        groups.append({"role":role,"receipts":records})
    return {"public":r.public_manifest(),"snapshot_sha256":ev.FINAL,"roles":groups}
class Wire(unittest.TestCase):
    def roster(self):
        fixture=f.RingTests();fixture.setUp();manifest=fixture.broker.registry.export_manifest()
        actors={role:"new35-"+uuid4().hex for role in fixture.actors}
        for entry in manifest["agents"]:
            entry["agent_id"]=actors[entry["role"]];entry["runtime_binding"]=hashlib.sha256(entry["role"].encode()).hexdigest()
        registry=ColonyRegistry(manifest,inventory_path=ROOT/"docs/missoes/role_inventory35.json")
        auth=Authenticator({actors[role]:fixture.keys[role].public_key().public_bytes_raw() for role in actors},audience="fixture",
            epoch="e"*64,generation=2,manifest_digest=registry.digest)
        broker=Broker(fixture.db.connect,auth,registry,{v.agent_id:Binding(v.agent_id,"general35_"+v.role,v.runtime_binding) for v in registry.list_agents()})
        ring=Ring(broker.seal,actors);return fixture,broker,ring
    def one(self,role,mode):
        fixture,broker,ring=self.roster();now=int(time.time())
        bundle=fixture_bundle()
        plan=m.build_plan(broker,ring,role,str(uuid4()),"b"*64,"a"*64,now-1,now+479,bundle)
        base={"seal":plan["seal"],"old_receipt_count":77,"old_receipt_digest":OLD_RECEIPT_PIN,"sessions":[],
              "receipts":[],"messages":[],"acks":[],"memories":[]}
        before=r.digest(base);meta={k:"c"*64 for k in j.KEYS};meta.update(plan=m.validate(plan),before=before,code=plan["code"],role=j.digest([j.DOMAIN,role]))
        files=lambda:True
        def lease():return not(mode=="lost" and journal.seq==1)
        journal=Journal(meta,role,lease,files);conn=Conn(base)
        incoming,outgoing=queue.Queue(),queue.Queue();errors=[]
        b=m.Binding(role,plan["actor"],plan["public"],m.validate(plan),plan["code"])
        def emit(raw):
            value=json.loads(raw)
            if mode=="tamper" and "verdict" in value:
                value["verdict"]["verdict"]="forged";raw=canonical(value)+b"\n"
            outgoing.put(raw)
        def peer():
            try:m.serve(plan,bundle,b,fixture.keys[role],lambda n:incoming.get(timeout=1),emit)
            except BaseException as e:errors.append(type(e).__name__)
        thread=threading.Thread(target=peer,daemon=True);thread.start()
        try:
            with patch.object(j,"PilotJournal",Journal),patch.object(m,"HostReadback",lambda *a:lambda:copy.deepcopy(conn.state)):
                kwargs=dict(bundle=bundle,expected_meta=meta,expected_before=before,lease=lease,verify_files=files,
                    receive=lambda n:outgoing.get(timeout=1),send=incoming.put)
                if mode=="ok":
                    result=m.execute_review(conn,broker,ring,plan,journal,**kwargs)
                    self.assertEqual(result["new_receipts"],3);self.assertEqual(result["audited_receipt_count"],16)
                    raw=journal.db.execute("SELECT raw FROM evidence WHERE id=1").fetchone()[0]
                    self.assertEqual(canonical(json.loads(raw)["receipt_bundle"]),canonical(bundle))
                    self.assertLessEqual(len(raw),16384)
                else:
                    with self.assertRaises(PermissionError):m.execute_review(conn,broker,ring,plan,journal,**kwargs)
            self.assertEqual((journal.seq,conn.transactions,conn.calls),{"ok":(6,3,3),"lost":(1,0,0),"tamper":(2,1,1)}[mode])
            self.assertEqual(len(j.audit(journal.db,journal.meta)[0]),journal.seq)
        finally:thread.join(2);journal.db.close()
        if mode=="ok":self.assertEqual(errors,[])
    def test_project_actual_shapes_and_role_binding(self):
        _,broker,ring=self.roster()
        old={"seal":broker.seal,"old_receipt_count":77,"old_receipt_digest":"f"*64,
            "sessions":[{"session_id":str(i),"agent_id":"old","closed":True} for i in range(46)],
            "receipts":[{"receipt_id":str(i),"recorded_at":"2026-12-28T00:00:00+00:00"} for i in range(271)],
            "messages":[{"message_id":str(i)} for i in range(26)],"acks":[{"message_id":str(i)} for i in range(26)],
            "memories":[{"agent_id":"old","key":str(i),"version":1,"ref":"fixture"} for i in range(47)]}
        old=m.stable_snapshot(old);current=copy.deepcopy(old)
        for role in anchor.ROLES:
            sid="private-session-"+role;aid=ring.member(role);pid=hashlib.sha256(role.encode()).hexdigest()
            keys=["d3scope."+pid+"."+role,"d3result."+pid+"."+role]
            current["sessions"].append({"session_id":sid,"agent_id":aid,"closed":True})
            for n,(action,subject) in enumerate(zip(("open","put_memory","put_memory","close"),(sid,*keys,sid))):
                request=hashlib.sha256((role+str(n)+"rq").encode()).hexdigest();result=hashlib.sha256((role+str(n)+"rs").encode()).hexdigest()
                current["receipts"].append({"receipt_id":"private-receipt-"+role+str(n),"recorded_at":"2026-12-29T03:00:00+00:00","generation":2,
                    "repeated":False,"request_sha256":request,"result_sha256":result,"session_id":sid,"agent_id":aid,"action":action,"subject":subject})
            for key in keys:current["memories"].append({"agent_id":aid,"key":key,"version":1,"ref":"sha256:"+"b"*64})
        current=m.stable_snapshot(current)
        with patch.object(anchor,"FINAL",r.digest(current)),patch.object(anchor,"PILOT2",r.digest(old)),patch.object(ev,"FINAL",r.digest(current)):
            bundle=anchor.review_bundle(current,broker,ring);self.assertEqual(ev.assess(bundle)["receipt_count"],16)
            raw=canonical(bundle);self.assertNotIn(b"private-session",raw);self.assertNotIn(b"private-receipt",raw)
            for role in ev.ROLES:self.assertNotIn(ring.member(role).encode(),raw)
            for group in bundle["roles"]:
                self.assertEqual(len(group["receipts"]),4)
                for item in group["receipts"]:self.assertEqual(set(item),ev.KEYS)
            bad=copy.deepcopy(current);a=ring.member("engenharia");b=ring.member("ciencias")
            for table in ("receipts","sessions","memories"):
                for row in bad[table]:
                    if row.get("agent_id")==a:row["agent_id"]=b
                    elif row.get("agent_id")==b:row["agent_id"]=a
            bad=m.stable_snapshot(bad)
            with patch.object(anchor,"FINAL",r.digest(bad)), patch.object(ev,"FINAL",r.digest(bad)),self.assertRaises(PermissionError):
                anchor.review_bundle(bad,broker,ring)
    def test_receipt_metadata_contraproofs(self):
        clean=fixture_bundle()
        self.assertEqual(ev.assess(clean)["receipt_count"],16)
        self.assertEqual([x["role"] for x in ev.assess(clean)["findings"]],list(ev.ROLES))
        for k,val in (("action","close"),("generation",True),("repeated",True),("request_sha256","f"*64),("result_sha256","f"*64),("commitment_sha256","f"*64),("actor","private")):
            bad=copy.deepcopy(clean);bad["roles"][0]["receipts"][0][k]=val
            with self.subTest(k=k),self.assertRaises(PermissionError):ev.assess(bad)
        bad=copy.deepcopy(clean);rec=bad["roles"][1]["receipts"][0]
        rec["request_sha256"]=bad["roles"][0]["receipts"][0]["request_sha256"]
        rec["commitment_sha256"]=ev.commitment(ev.ROLES[1],rec["kind"],rec["action"],rec["request_sha256"],rec["result_sha256"])
        with self.assertRaises(PermissionError):ev.assess(bad)
        bad=copy.deepcopy(clean);bad["roles"][0]["receipts"].reverse()
        with self.assertRaises(PermissionError):ev.assess(bad)
    def test_both_roles(self):
        for role in m.ROLES:
            with self.subTest(role=role):self.one(role,"ok")
    def test_lost_lease_after_claim(self):self.one("vigia","lost")
    def test_tampered_verdict_after_open(self):self.one("conselho","tamper")
if __name__=="__main__":unittest.main(verbosity=2)
