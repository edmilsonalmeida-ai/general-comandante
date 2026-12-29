"""Prospective exact post-PILOT2 carry projection. Read-only; no broker authority.
The two external pins are the independently anchored D2 state and PILOT2's
native final state, not TOFU. No identities or payloads are published.
"""
from collections import Counter
from datetime import datetime,timezone
import re
from core.p2_coordinator35 import stable_snapshot
from core.ring9_runtime import require,digest
PILOT2_PIN="364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691"
D2_PIN="c334aaa516eff14f62fe6a18ec4d9de693dfc7348f6649629646fa40f0909e5e"
START=datetime(2026,12,29,2,16,56,tzinfo=timezone.utc)
END=datetime(2026,12,29,2,33,54,tzinfo=timezone.utc)
POST_COUNTS={"sessions":46,"receipts":271,"messages":26,"acks":26,"memories":47}
D2_COUNTS={"sessions":45,"receipts":267,"messages":26,"acks":26,"memories":45}
def count(value):return {k:len(value[k]) for k in POST_COUNTS}
def project_pilot2(value):
    """Validate exact full 271 state, remove only independently timed pilot delta,
    then require exact 267 D2 pin. Never accepts a caller-supplied pin."""
    value=stable_snapshot(value)
    require(count(value)==POST_COUNTS and digest(value)==PILOT2_PIN
        and value["old_receipt_count"]==77 and all(s["closed"] is True for s in value["sessions"]))
    def window(r):
        observed=datetime.fromisoformat(r["recorded_at"])
        require(observed.utcoffset() is not None)
        return START<=observed<=END
    delta=[r for r in value["receipts"] if window(r)]
    require(len(delta)==4 and Counter(r["action"] for r in delta)=={"open":1,"put_memory":2,"close":1}
        and all(r["generation"]==2 and r["repeated"] is False for r in delta)
        and len({r["receipt_id"] for r in delta})==4 and len({r["request_sha256"] for r in delta})==4
        and len({r["session_id"] for r in delta})==1 and len({r["agent_id"] for r in delta})==1)
    actor=delta[0]["agent_id"];session=delta[0]["session_id"]
    require(all(r["subject"]==session for r in delta if r["action"] in ("open","close")))
    subjects={r["subject"] for r in delta if r["action"]=="put_memory"}
    require(len(subjects)==2)
    match=[re.fullmatch(r"d3scope\.([0-9a-f]{64})\.forrageiras",s) for s in subjects]
    scopes=[m.group(1) for m in match if m is not None]
    require(len(scopes)==1 and subjects=={"d3scope."+scopes[0]+".forrageiras","d3result."+scopes[0]+".forrageiras"})
    sessions=[s for s in value["sessions"] if s["session_id"]==session]
    memories=[m for m in value["memories"] if m["agent_id"]==actor and m["key"] in subjects]
    require(sessions==[{"session_id":session,"agent_id":actor,"closed":True}]
        and len(memories)==2 and {m["key"] for m in memories}==subjects
        and all(type(m["version"]) is int and m["version"]==1 and re.fullmatch("sha256:[0-9a-f]{64}",m["ref"]) for m in memories))
    ids={r["receipt_id"] for r in delta}
    old={**value,"sessions":[s for s in value["sessions"] if s["session_id"]!=session],
         "receipts":[r for r in value["receipts"] if r["receipt_id"] not in ids],
         "memories":[m for m in value["memories"] if not(m["agent_id"]==actor and m["key"] in subjects)]}
    old=stable_snapshot(old)
    require(count(old)==D2_COUNTS and digest(old)==D2_PIN)
    return old
