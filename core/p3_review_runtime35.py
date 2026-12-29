"""Inactive P3 reviewer wire protocol. Actual host must verify runtime and approval.
No provider, new grants, generic signer, or key loading here.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from uuid import UUID
import re,time
from core import p3_public_review35 as review,p3_receipt_review35 as evidence
from core import p3_review_journal35 as journals
from core.colony_postgres_broker import Broker,canonical,sign,MAX_TTL,SETUP,DISPATCH
from core.ring9_host_readback import HostReadback
from core.ring9_runtime import Ring,check_binding,require,recv_frame,send_frame
from core.p2_coordinator35 import stable_snapshot
from core.d3_native_admission_review35 import _historical_parameter
from core.d3_public_actor35 import check_receipt

from core.p3_review_actor35 import ROLES,MAX_PLAN,FINAL_295,FIELDS,pin,validate,Binding,serve
def build_plan(broker,ring,role,session,nonce,code,issued,expires,bundle):
    require(type(broker) is Broker and type(ring) is Ring and role in ROLES)
    check_binding(broker,ring);evidence.assess(bundle)
    aid=ring.member(role);entry=broker.registry.get(aid)
    require(entry.role==role and broker.bindings[aid].role=="general35_"+role)
    p=dict(role=role,actor=aid,public=broker.auth.public[aid],runtime=entry.runtime_binding,
        seal=broker.seal,manifest=broker.registry.digest,epoch=broker.auth.epoch,
        session=session,nonce=nonce,code=code,issued=issued,expires=expires,
        evidence=review.digest(bundle))
    validate(p);return p

def exact_request(broker,plan,packet,op,args):
    q=broker.prepare(packet);now=int(time.time())
    require(type(q) is dict and q["generation"]==2 and q["seal"]==plan["seal"]
        and q["actor"]==plan["actor"] and q["role"]=="general35_"+plan["role"]
        and q["session"]==plan["session"] and q["action"]==op and canonical(q["args"])==canonical(args)
        and plan["issued"]<=q["issued"]<=now<q["expires"]<=plan["expires"])
    return q

def committed(broker,plan,op,signed,prepared,raw,before,after,now):
    # Exact V2 historical audit; no fresh authorization after COMMIT.
    q=_historical_parameter(broker,signed,prepared);checked=broker.validate_result(q,raw);r=checked["receipt"]
    stamp=datetime.fromisoformat(r["recorded_at"])
    require(stamp.utcoffset() is not None and q["issued"]<=int(stamp.timestamp())<q["expires"]
        and int(stamp.timestamp())<=now and plan["issued"]<=now<plan["expires"]
        and q["actor"]==plan["actor"] and q["session"]==plan["session"] and q["action"]==op
        and r["repeated"] is False and r["generation"]==2)
    baseline=stable_snapshot(before);want={**baseline,**{k:list(baseline[k]) for k in ("sessions","receipts","messages","acks","memories")}}
    require(not any(x["receipt_id"]==r["receipt_id"] or x["request_sha256"]==r["request_sha256"] for x in want["receipts"]))
    want["receipts"].append(r);session=dict(session_id=plan["session"],agent_id=plan["actor"],closed=False)
    if op=="open":
        require(not any(x["session_id"]==plan["session"] for x in want["sessions"]));want["sessions"].append(session)
    elif op=="close":
        require(want["sessions"].count(session)==1);want["sessions"].remove(session);want["sessions"].append({**session,"closed":True})
    else:
        require(op=="put_memory" and want["sessions"].count(session)==1)
        a=q["args"];require(not any(x["agent_id"]==plan["actor"] and x["key"]==a["key"] for x in want["memories"]))
        want["memories"].append({"agent_id":plan["actor"],"key":a["key"],"version":1,"ref":a["value"]})
    require(canonical(stable_snapshot(want))==canonical(stable_snapshot(after)))
    return checked

def execute_review(connection,broker,ring,plan,journal,*,bundle,expected_meta,expected_before,lease,verify_files,receive,send):
    pid=validate(plan);expected=build_plan(broker,ring,plan["role"],plan["session"],plan["nonce"],plan["code"],plan["issued"],plan["expires"],bundle)
    require(canonical(expected)==canonical(plan) and type(journal) is journals.PilotJournal and journal.role==plan["role"] and journal.seq==0
        and journal.lease is lease and journal.verify_files is verify_files and canonical(journal.input)==canonical(expected_meta)
        and expected_meta["plan"]==pid and expected_meta["before"]==expected_before and expected_meta["code"]==plan["code"]
        and journal.meta==journals.meta_bytes(expected_meta,journal.ident))
    rb=HostReadback(connection,broker,ring);before=stable_snapshot(rb());before_pin=review.digest(before)
    require(before_pin==expected_before)
    def guard():
        require(connection.autocommit is True and plan["issued"]<=int(time.time())<plan["expires"])
        journal.verify(False)
        require(connection.autocommit is True and plan["issued"]<=int(time.time())<plan["expires"])
    def same():require(review.digest(stable_snapshot(rb()))==before_pin)
    def record(phase,state,obj):
        raw=canonical(obj);journal.append(phase,state,sha256(raw).hexdigest(),evidence=raw)
    verdict=None
    for phase,op in (("open","open"),("review","put_memory"),("close","close")):
        guard();same()
        send_frame(send,{"mode":"P3_READY_TO_SIGN","plan_id":pid,"session":plan["session"],"phase":phase})
        packet=recv_frame(receive);require(type(packet) is dict and set(packet)==({"request","verdict"} if phase=="review" else {"request"}))
        if phase=="review":
            verdict=packet["verdict"]
            require(canonical(verdict)==canonical(evidence.review(bundle,plan["role"],plan["nonce"],plan["session"])))
            args=evidence.memory(bundle,verdict)
        else:args={}
        q=exact_request(broker,plan,packet["request"],op,args)
        require(not any(r["request_sha256"]==q["request_sha256"] for r in before["receipts"]))
        pending={"plan":pid,"before":before_pin,"packet":packet,"request_sha256":q["request_sha256"]}
        if phase=="open":pending["receipt_bundle"]=bundle
        record(phase,"PENDING",pending)
        guard();same();q2=exact_request(broker,plan,packet["request"],op,args)
        require(canonical(q)==canonical(q2) and q["expires"]-int(time.time())>=30)
        prepared=canonical(q2)
        with connection.transaction():
            for sql in SETUP:connection.execute(sql)
            row=connection.execute(DISPATCH,(prepared.decode("ascii"),)).fetchone()
            require(type(row) is tuple and len(row)==1)
            raw=row[0];checked=broker.validate_result(q,raw);require(checked["receipt"]["repeated"] is False)
        guard();after=stable_snapshot(rb())
        require(committed(broker,plan,op,packet["request"],prepared,raw,before,after,int(time.time()))==checked)
        before=after;before_pin=review.digest(after)
        record(phase,"SETTLED",{"request_sha256":q["request_sha256"],"raw_broker_result":raw,"after":before_pin})
        guard()
        send_frame(send,{"receipt":checked["receipt"],"data":checked["data"],"result_text":raw["result_text"]})
    require(verdict is not None and recv_frame(receive)=={"mode":"P3_REVIEW_COMPLETE","plan_id":pid,"verdict_sha256":review.digest(verdict)})
    guard();same();require(journal.seq==6)
    return {"role":plan["role"],"verdict_sha256":review.digest(verdict),"journal_chain_sha256":journal.summary(),
        "final_snapshot_sha256":before_pin,"new_sessions":1,"new_receipts":3,"new_memory_refs":1,
        "audited_receipt_count":verdict["technical"]["receipt_count"],"provider_calls":0,"actual_get_calls":0,"semantic_learning_proven":False,"operational_go":False}
