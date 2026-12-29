"""G4 OPEN timing candidate, no-effect by construction. Not a workflow launcher.

Uses the already installed original actor CLI: the initial mode frame is
sent only after guard/snapshot checks. The actor signs exactly one OPEN.
The caller MUST supply a separate native timing-only journal namespace and
a protected, independently verified job/lease. No dispatch, GET, receipt,
credential access, or provider call exists in this module.
"""
from hashlib import sha256
from time import monotonic_ns
import time
from core import d3_public_scope35 as scope,p2_d3_carry_anchor35 as anchor
from core.colony_postgres_broker import Broker,canonical
from core.p2_coordinator35 import stable_snapshot
from core.ring9_host_readback import HostReadback
from core.ring9_runtime import require,recv_frame,send_frame
from core.d3_pilot_timing_journal35 import PilotJournal,KEYS,meta_bytes

ROLE="forrageiras"
MIN_REMAINING_S=30

def exact_open(broker,plan,req):
    q=broker.prepare(req);now=int(time.time());t=plan.task(ROLE)
    require(type(q) is dict and (t.operation,t.municipality)==("ibge_municipality_get",5104203)
        and type(t.municipality) is int and q["generation"]==2 and q["seal"]==plan.seal
        and q["actor"]==t.actor and q["session"]==t.session and q["role"]=="general35_"+ROLE
        and plan.issued<=q["issued"]<=now<q["expires"]<=plan.expires
        and q["action"]=="open" and canonical(q["args"])==canonical({}))
    return q

def measure_open(connection,broker,ring,plan,journal,*,expected_plan_id,expected_before,expected_meta,lease,verify_files,receive,send):
    require(type(broker) is Broker and type(plan) is scope.Plan and plan.id==expected_plan_id
        and expected_before==anchor.CURRENT_PIN and type(journal) is PilotJournal and journal.seq==0)
    require(type(expected_meta) is dict and set(expected_meta)==KEYS and expected_meta["plan"]==plan.id
        and expected_meta["before"]==expected_before and expected_meta["code"]==plan.code_pin
        and canonical(journal.input)==canonical(expected_meta)
        and journal.meta==meta_bytes(expected_meta,journal.ident))
    scope.binding(broker,ring);t=plan.task(ROLE);rb=HostReadback(connection,broker,ring)
    before=stable_snapshot(rb());before_pin=scope.hash_obj(before);require(before_pin==expected_before)
    def guard():
        require(connection.autocommit is True and lease() is True and verify_files() is True
            and plan.issued<=int(time.time())<plan.expires)
        journal.verify(False)
    def same():require(scope.hash_obj(stable_snapshot(rb()))==before_pin)
    # Exactly the original heavy host prechecks, before the actor may sign.
    guard();same()
    start=monotonic_ns()
    send_frame(send,{"mode":"D3_BROKER_MEDIATED_PUBLIC","plan_id":plan.id,"role":ROLE,"session":t.session})
    msg=recv_frame(receive);require(type(msg) is dict and set(msg)=={"request"})
    q=exact_open(broker,plan,msg["request"]);signed_checked=monotonic_ns()
    require(not any(r["request_sha256"]==q["request_sha256"] for r in before["receipts"]))
    data=canonical({"plan":plan.id,"phase":"open","before":before_pin,
        "signed_request":msg["request"],"request_sha256":q["request_sha256"]})
    journal.append("open","PENDING",sha256(data).hexdigest(),evidence=data)
    pending_done=monotonic_ns()
    guard();same();q2=exact_open(broker,plan,msg["request"])
    end=monotonic_ns()
    require(q2==q and journal.seq==1 and start<=signed_checked<=pending_done<=end)
    remaining=q["expires"]-int(time.time())
    # No success if insufficient margin, even though all checks passed.
    require(remaining>=MIN_REMAINING_S)
    # Do not send a broker receipt. The protected caller terminates this
    # single actor channel; it may not advance to reserve or any plugin.
    return {"status":"G4_OPEN_TIMING_NO_EFFECT","frame_validity_s":q["expires"]-q["issued"],
        "remaining_s":remaining,"initial_to_verify_ms":(signed_checked-start+999999)//1000000,
        "pending_ms":(pending_done-signed_checked+999999)//1000000,
        "post_pending_verify_ms":(end-pending_done+999999)//1000000,
        "total_ms":(end-start+999999)//1000000,"journal_events":1,
        "source_snapshot_sha256":before_pin,"request_sha256":q["request_sha256"],
        "actual_get_calls":0,"provider_calls":0,"paid_usd":0,"dispatch_calls":0,
        "broker_receipts_new":0,"plugin_proven":False,"operational_go":False}
