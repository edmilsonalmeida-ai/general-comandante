"""Prospective remainder G4: exact post-pilot projection and fixed routes. No network."""
import ast,base64,copy,importlib.util,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
from core.p2_coordinator35 import stable_snapshot
from core.ring9_runtime import digest
ROOT=Path(__file__).resolve().parents[1]
B=ROOT/"experimentos/general35/g4_ring6_candidate"
def load(name,filename):
    spec=importlib.util.spec_from_file_location(name,B/filename)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
anchor=load("g4_post_pilot_anchor_fixture","anchor.py")
transport=load("g4_ring6_transport_fixture","transport.py")
class Ring6(unittest.TestCase):
    def sample(self):
        old={"seal":"fixture","old_receipt_count":77,"old_receipt_digest":"f"*64,
            "sessions":[{"session_id":str(i),"agent_id":"old","closed":True} for i in range(45)],
            "receipts":[{"receipt_id":str(i),"recorded_at":"2026-12-28T00:00:00+00:00"} for i in range(267)],
            "messages":[{"message_id":str(i)} for i in range(26)],"acks":[{"message_id":str(i)} for i in range(26)],
            "memories":[{"agent_id":"old","key":str(i),"version":1,"ref":"fixture"} for i in range(45)]}
        old=stable_snapshot(old);new=copy.deepcopy(old);session="test-pilot";actor="fixture-role";plan="a"*64
        keys=["d3scope."+plan+".forrageiras","d3result."+plan+".forrageiras"]
        new["sessions"].append({"session_id":session,"agent_id":actor,"closed":True})
        for i,(op,subject) in enumerate(zip(("open","put_memory","put_memory","close"),(session,*keys,session))):
            new["receipts"].append({"receipt_id":"new"+str(i),"recorded_at":"2026-12-29T02:20:00+00:00","generation":2,
                "repeated":False,"request_sha256":str(i)*64,"session_id":session,"agent_id":actor,"action":op,"subject":subject})
        for key in keys:new["memories"].append({"agent_id":actor,"key":key,"version":1,"ref":"sha256:"+"b"*64})
        return old,stable_snapshot(new)
    def test_exact_projected_historical_state(self):
        old,new=self.sample()
        with patch.object(anchor,"PILOT2_PIN",digest(new)),patch.object(anchor,"D2_PIN",digest(old)):
            self.assertEqual(anchor.project_pilot2(new),old)
            bad=copy.deepcopy(new);bad["messages"][0]["message_id"]="tampered"
            with self.assertRaises(PermissionError):anchor.project_pilot2(bad)
            # Even a recomputed prospective pin can't substitute changed D2 state.
            with patch.object(anchor,"PILOT2_PIN",digest(stable_snapshot(bad))):
                with self.assertRaises(PermissionError):anchor.project_pilot2(bad)
    def test_delta_wrong_session_or_memory_denied(self):
        old,new=self.sample()
        for key,value in [("session_id","unknown"),("subject","wrong")]:
            bad=copy.deepcopy(new)
            next(r for r in bad["receipts"] if r.get("receipt_id")=="new1")[key]=value
            with patch.object(anchor,"PILOT2_PIN",digest(stable_snapshot(bad))),patch.object(anchor,"D2_PIN",digest(old)):
                with self.assertRaises(PermissionError):anchor.project_pilot2(bad)
    def test_six_routes_only(self):
        expected={"engenharia":"5103601","ciencias":"5104807","operacoes":"5105200","governanca":"5103908","vigia":"5107404","conselho":"5107602"}
        self.assertEqual(set(transport.TARGETS),set(expected))
        for r,code in expected.items():
            url=transport.target_url(r)
            self.assertTrue(url.startswith("https://") and code in url)
            if r in ("ciencias","operacoes","vigia"):self.assertEqual(url,"https://apisidra.ibge.gov.br/values/t/4714/n6/"+code+"/v/93/p/2022")
            else:self.assertEqual(url,"https://servicodados.ibge.gov.br/api/v1/localidades/municipios/"+code)
        for r in ("forrageiras","general","https://example.org",None):
            with self.assertRaises(PermissionError):transport.target_url(r)
        tree=ast.parse(transport.WORKER)
        target=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="targets")
        self.assertEqual(ast.literal_eval(target.value),dict(transport.TARGETS))
    def test_transport_exact_response_envelope(self):
        role="ciencias";url=transport.target_url(role)
        row={"url":url,"status":200,"content_type":"application/json","encoding":"identity","raw_base64":base64.b64encode(b"fixture").decode()}
        from core.colony_postgres_broker import canonical
        self.assertEqual(transport.parse(canonical(row)+b"\n",role).body,b"fixture")
        for key,value in (("url",transport.target_url("vigia")),("status",302),("raw_base64","?"),("encoding","gzip")):
            bad={**row,key:value}
            with self.assertRaises(Exception):transport.parse(canonical(bad)+b"\n",role)

class Ring6HostEnvelope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import textwrap,hashlib,re
        source=textwrap.dedent((B/"workflow.yml").read_text(encoding="utf-8").split("        run: |\n",1)[1])
        tree=ast.parse(source)
        cls.tree=tree
        names={"FILES","SOURCE_MAP","PIN","ROLES","FIRST_PIN","STAGES"}
        funcs={"check","validate_role","validate_batch","parse"}
        body=[n for n in tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names) or (isinstance(n,ast.FunctionDef) and n.name in funcs)]
        cls.ns={"json":json,"re":re}
        exec(compile(ast.Module(body=body,type_ignores=[]),"<fixture>","exec"),cls.ns)
        cls.records=[]; before=cls.ns["FIRST_PIN"]
        for n,(role,op,code) in enumerate(cls.ns["ROLES"],1):
            h=hashlib.sha256(str(n).encode()).hexdigest()
            item=dict(status="G4_RING6_ROLE_NATIVE_MATCH",ordinal=n,role=role,operation=op,municipality=code,
                before_snapshot_sha256=before,actual_public_get_calls=1,actor_plugin_grant=False,broker_receipts_new=4,
                new_sessions=1,new_memory_refs=2,provider_calls=0,paid_usd=0,semantic_learning_proven=False,operational_go=False,
                prior_historical_preserved=77,prior_gen2_preserved=271+4*(n-1),actual_actor_channel_verified=True,native_durable_fence_verified=True)
            item.update({k:h for k in ("final_snapshot_sha256","raw_sha256","normalized_sha256","journal_identity_sha256","journal_chain_sha256","review_sha256","approval_transport_sha256")})
            cls.records.append(item);before=h
        cls.batch=dict(status="G4_RING6_BATCH_NATIVE_MATCH",completed_roles=[r[0] for r in cls.ns["ROLES"]],actual_public_get_calls=6,
          broker_receipts_new=24,new_sessions=6,new_memory_refs=12,final_snapshot_sha256=before,lease_released=True,
          prior_historical_preserved=77,prior_gen2_preserved=271,provider_calls=0,paid_usd=0,operational_go=False,semantic_learning_proven=False)
    def proc(self,records,batch,rc=0,stderr=b""):
        from types import SimpleNamespace
        lines=[json.dumps(x).encode() for x in records]
        lines.append(batch if isinstance(batch,bytes) else json.dumps(batch).encode())
        return SimpleNamespace(stdout=b"\n".join(lines)+b"\n",stderr=stderr,returncode=rc)
    def test_full_chain_and_exact_source_package(self):
        import hashlib
        self.assertEqual(self.ns["parse"](self.proc(self.records,self.batch)),(self.records,self.batch,None))
        files=self.ns["FILES"];mapping=self.ns["SOURCE_MAP"]
        self.assertEqual(len(files),102)
        self.assertEqual(len(set(mapping.get(p,p) for p in files)),102)
        pin=hashlib.sha256(b"".join(hashlib.sha256((ROOT/mapping.get(p,p)).read_bytes()).digest() for p in files)).hexdigest()
        self.assertEqual(pin,self.ns["PIN"])
        for f in B.glob("*.py"):ast.parse(f.read_text(encoding="utf-8"))
    def test_reject_wrong_role_order_chain_or_journal(self):
        for k,v in (("role","forrageiras"),("ordinal",3),("before_snapshot_sha256","f"*64),("journal_identity_sha256",self.records[0]["journal_identity_sha256"]),("paid_usd",1),("municipality",1234567)):
            bad=copy.deepcopy(self.records);bad[1][k]=v
            with self.assertRaises(PermissionError):self.ns["parse"](self.proc(bad,self.batch))
        with self.assertRaises(PermissionError):self.ns["parse"](self.proc(self.records[:5],self.batch))
    def test_stop_preserves_only_validated_prefix(self):
        stop=b"G4_RING6_STOP PILOT_EFFECT RECONCILE_READ_ONLY"
        self.assertEqual(self.ns["parse"](self.proc(self.records[:2],stop,1)),(self.records[:2],None,"PILOT_EFFECT"))
        self.assertEqual(self.ns["parse"](self.proc(self.records[:2],b"unexpected",1)),([],None,"CHILD_STOP"))
        with self.assertRaises(PermissionError):self.ns["parse"](self.proc(self.records,self.batch,stderr=b"unexpected"))


class Ring6SignedFixtures(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"),"isolated signed fixture")
    def test_signed_wire_all_roles(self):
        import os,subprocess
        old=B.parent/"d3_public_scope_candidate"
        boot=("import sys,runpy,pathlib;"
              "root=pathlib.Path(sys.argv[1]);old=pathlib.Path(sys.argv[2]);new=pathlib.Path(sys.argv[3]);"
              "sys.path[:0]=[str(root),str(root/'tests'),str(old/'tests')];"
              "import core,scripts;"
              "core.__path__=[str(old/'core')]+list(core.__path__);"
              "scripts.__path__=[str(old/'scripts')]+list(scripts.__path__);"
              "target=str(new/'test_wire.py');sys.argv=[target,'-v'];runpy.run_path(target,run_name='__main__')")
        p=subprocess.run([sys.executable,"-I","-B","-c",boot,str(ROOT),str(old),str(B)],cwd=ROOT,env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8"},stdin=subprocess.DEVNULL,capture_output=True,timeout=85,check=False)
        report=(p.stdout+p.stderr).decode("utf-8",errors="replace")
        self.assertEqual(p.returncode,0,report[-12000:])
        self.assertIn("Ran 14 tests",report)
        self.assertIn("OK",report)


class Ring6SequentialStop(unittest.TestCase):
    def test_role2_stop_preserves_role1_and_never_visits_role3(self):
        from contextlib import contextmanager
        from types import SimpleNamespace as NS
        import hashlib,time
        s=ast.parse((B/"windows.py").read_text(encoding="utf-8"))
        run=next(x for x in s.body if isinstance(x,ast.FunctionDef) and x.name=="run")
        roles=("engenharia","ciencias","operacoes","governanca","vigia","conselho")
        def snapshot(n):
            return {"receipts":[None]*(271+4*n),"sessions":[{"closed":True}]*(46+n),"memories":[None]*(47+2*n),
                    "messages":[None]*26,"acks":[None]*26,"old_receipt_count":77}
        def hp(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
        state=[snapshot(0)];visited=[];journal_roles=[];published=[];unlocks=[]
        guard=lambda:True
        @contextmanager
        def file_scope(*args,**kwargs):yield guard,object()
        @contextmanager
        def journal_scope(origin,files,lease,meta,role):
            journal_roles.append(role)
            yield NS(seq=0,verify=lambda _:True,ident=("fixture",role),summary=lambda:hp(role))
        @contextmanager
        def channel(channels,plan,lease,role):
            visited.append(role);yield None,None
        def execute(*args,**kwargs):
            role=kwargs["role"]
            if role=="ciencias":raise PermissionError("fixture stop")
            self.assertEqual(kwargs["expected_before"],hp(state[0]))
            state[0]=snapshot(1);args[4].seq=10
            return {"final_snapshot_sha256":hp(state[0])}
        def query(sql):
            if "unlock" in sql:unlocks.append(sql)
            return NS(fetchone=lambda:(123,True))
        conn=NS(execute=query)
        scope=NS(ASSIGNMENTS={r:("fixture",n) for n,r in enumerate(roles)},hash_obj=hp,
            build_plan=lambda *a,**kw:NS(id="p"*64,expires=kw["expires"],code_pin=kw["code_pin"]))
        ns=dict(ROLES=roles,require=lambda ok:self.assertTrue(ok),exclusive=lambda c:None,SESSION_IDENTITY="identity",
          lease_callback=lambda *a:guard,binding=lambda *a:(object(),object()),HostReadback=lambda *a:lambda:state[0],
          stable_snapshot=lambda a:a,project_pilot2=lambda a:True,PILOT2_PIN=hp(state[0]),scope=scope,
          files=NS(pilot_file_scope=file_scope),time=time,context=lambda j:j.id,https=NS(_collect_package=lambda *a,**kw:({"fixture":{"observed":int(time.time())}},"t"*64)),
          uuid4=lambda:"fixture",token_hex=lambda n:"fixture",POSSESSION="b"*64,
          journal=NS(new_pilot=journal_scope,digest=hp,DOMAIN="fixture"),channel=channel,effect=NS(execute_pilot=execute),
          print=lambda line,**kw:published.append(json.loads(line)),json=json,LOCK_QUERY="lock")
        exec(compile(ast.Module(body=[run],type_ignores=[]),"<orchestration-fixture>","exec"),ns)
        with self.assertRaisesRegex(PermissionError,"fixture stop"):
            ns["run"](conn,NS(validate_after=lambda:None),None,NS(id="j"*64),"c"*64)
        self.assertEqual(visited,list(roles[:2]));self.assertEqual(journal_roles,list(roles[:2]))
        self.assertEqual(len(published),1);self.assertEqual(published[0]["before_snapshot_sha256"],hp(snapshot(0)))
        self.assertEqual(len(state[0]["receipts"]),275);self.assertEqual(len(state[0]["sessions"]),47)
        self.assertEqual(unlocks,[])

if __name__=="__main__":unittest.main()
