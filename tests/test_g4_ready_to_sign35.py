"""Prospective G4 timing regression; no I/O, signing key, native effect, or live authority."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]/"experimentos/general35/g4_late_sign_candidate"
def load_serve(path,env):
    tree=ast.parse(path.read_text(encoding="utf-8"))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="serve")
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
    return env["serve"]

class ReadyGate(unittest.TestCase):
    def run_actor(self,*,wrong=False,delay=150,expired=False):
        now=[100]; calls=[]; plan=SimpleNamespace(id="plan",seal="seal",issued=100,expires=580)
        task=SimpleNamespace(session="session",actor="actor",role="forrageiras")
        binding=SimpleNamespace(role=task.role,mode="live_http")
        phases=("open","reserve","result","close")
        recv=[{"mode":"D3_BROKER_MEDIATED_PUBLIC","plan_id":plan.id,"role":task.role,"session":task.session}]
        for p in phases:
            if p=="result":recv.append({"public":"synthetic"})
            recv.append({"mode":"G4_READY_TO_SIGN","plan_id":plan.id,"session":task.session,"phase":("wrong" if wrong and p=="open" else p)})
            recv.append({"receipt":"synthetic"})
        def read(_):
            x=recv.pop(0)
            if x.get("mode")=="G4_READY_TO_SIGN":now[0]+=delay if x["phase"] in ("open","wrong") else 15
            if x.get("receipt") and expired:now[0]+=120
            return x
        def require(x):
            if not x:raise ValueError("denied")
        def sign_stub(*args,ttl):
            calls.append((now[0],ttl))
            return {"frame":{"issued":now[0],"expires":now[0]+ttl}}
        def receipt(req,reply,*args):
            require(reply=={"receipt":"synthetic"} and now[0]<req["frame"]["expires"])
            return {"receipt":"synthetic"},now[0]
        env={"bind":lambda *_:(plan,task),"require":require,"recv_frame":read,
            "send_frame":lambda *_:None,"sign":sign_stub,"MAX_TTL":120,
            "check_receipt":receipt,"scope":SimpleNamespace(reservation=lambda *_:{},),
            "checked_evidence":lambda *_:{}}
        serve=load_serve(ROOT/"actor.py",env)
        if wrong or expired:
            with self.assertRaises(ValueError):serve({},binding,None,None,None,clock=lambda:now[0])
        else:serve({},binding,None,None,None,clock=lambda:now[0])
        return calls
    def test_pre_sign_delay_does_not_consume_signed_ttl(self):
        self.assertEqual(self.run_actor(),[(250,120),(265,120),(280,120),(295,120)])
    def test_wrong_ready_is_rejected_before_signing(self):self.assertEqual(self.run_actor(wrong=True),[])
    def test_expired_signed_frame_not_reused(self):self.assertEqual(self.run_actor(expired=True),[(250,120)])
    def test_absolute_plan_deadline_still_denies(self):
        # Pre-sign delay can exceed the plan, even though no signed TTL began.
        with self.assertRaises(ValueError):self.run_actor(delay=481)
    def test_host_order_and_post_pending_guard_not_removed(self):
        tree=ast.parse((ROOT/"effect.py").read_text(encoding="utf-8"))
        fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=="effect")
        src=ast.unparse(fn)
        self.assertLess(src.index("guard()"),src.index("G4_READY_TO_SIGN"))
        self.assertLess(src.index("same()"),src.index("G4_READY_TO_SIGN"))
        pending=src.index("'PENDING'")
        self.assertLess(pending,src.index("guard()",pending))
        self.assertLess(src.index("exact_request",pending),src.index("connection.transaction"))
        self.assertEqual(src.count("exact_request"),2)
if __name__=="__main__":unittest.main()
