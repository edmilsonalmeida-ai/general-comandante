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
if __name__=="__main__":unittest.main()
