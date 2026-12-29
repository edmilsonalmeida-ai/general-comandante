"""Read-only P3 anchor: exact final G4 state back to exact prior PILOT2.
No DB, authority, private output, grants or dispatch.
"""
from datetime import datetime,timezone
from collections import Counter
import re
from core.p2_coordinator35 import stable_snapshot
from core.ring9_runtime import require,digest
FINAL="beb33cac5cfe48fdd6b422c0f548cc78cfe7adb0cd5ea70183b1bad764cdb70e"
PILOT2="364625eb55377777d83c61cb1f6761cc97caa9ee31ef1cb142b0dc99d7e1a691"
START=datetime(2026,12,29,2,54,24,tzinfo=timezone.utc)
END=datetime(2026,12,29,4,30,53,tzinfo=timezone.utc)
ROLES=("engenharia","ciencias","operacoes","governanca","vigia","conselho")
COUNTS=dict(sessions=52,receipts=295,messages=26,acks=26,memories=59)
PRIOR=dict(sessions=46,receipts=271,messages=26,acks=26,memories=47)
def project_ring6(value):
    value=stable_snapshot(value)
    require(digest(value)==FINAL and {k:len(value[k]) for k in COUNTS}==COUNTS
        and value["old_receipt_count"]==77 and all(s["closed"] is True for s in value["sessions"]))
    def window(row):
        stamp=datetime.fromisoformat(row["recorded_at"]);require(stamp.utcoffset() is not None)
        return START<=stamp<=END
    rows=[r for r in value["receipts"] if window(r)]
    require(len(rows)==24 and len({r["receipt_id"] for r in rows})==24
        and len({r["request_sha256"] for r in rows})==24
        and all(r["generation"]==2 and r["repeated"] is False for r in rows))
    ids=set();actors=set();memory_keys=set()
    for role in ROLES:
        pattern=re.compile(r"d3scope\.([a-f0-9]{64})\."+role)
        found=[r for r in rows if r["action"]=="put_memory" and pattern.fullmatch(r["subject"])]
        require(len(found)==1);r=found[0];plan=pattern.fullmatch(r["subject"]).group(1);aid=r["agent_id"];sid=r["session_id"]
        require(aid not in actors and sid not in ids);actors.add(aid);ids.add(sid)
        grouped=[x for x in rows if x["session_id"]==sid and x["agent_id"]==aid]
        require(len(grouped)==4 and Counter(x["action"] for x in grouped)=={"open":1,"put_memory":2,"close":1})
        keys={"d3scope."+plan+"."+role,"d3result."+plan+"."+role}
        require({x["subject"] for x in grouped if x["action"]=="put_memory"}==keys
            and all(x["subject"]==sid for x in grouped if x["action"] in ("open","close")))
        require([x for x in value["sessions"] if x["session_id"]==sid]==[{"session_id":sid,"agent_id":aid,"closed":True}])
        mem=[x for x in value["memories"] if x["agent_id"]==aid and x["key"] in keys]
        require(len(mem)==2 and {x["key"] for x in mem}==keys
            and all(type(x["version"]) is int and x["version"]==1 and re.fullmatch("sha256:[a-f0-9]{64}",x["ref"]) for x in mem))
        memory_keys|={(aid,k) for k in keys}
    require(len(ids)==len(actors)==6 and len(memory_keys)==12)
    rid={r["receipt_id"] for r in rows}
    old=stable_snapshot({**value,"sessions":[x for x in value["sessions"] if x["session_id"] not in ids],
        "receipts":[x for x in value["receipts"] if x["receipt_id"] not in rid],
        "memories":[x for x in value["memories"] if (x["agent_id"],x["key"]) not in memory_keys]})
    require({k:len(old[k]) for k in PRIOR}==PRIOR and digest(old)==PILOT2)
    return old

def review_bundle(value,broker,ring):
    """Only exact pre-review 295 snapshot, held lease supplied by caller.
    No actor IDs, session IDs, subjects, nonces or payloads leave this function.
    """
    from core import p3_public_review35 as marker,p3_receipt_review35 as evidence
    from core.colony_postgres_broker import Broker
    from core.ring9_runtime import Ring,check_binding
    require(type(broker) is Broker and type(ring) is Ring)
    check_binding(broker,ring)
    value=stable_snapshot(value);project_ring6(value)
    rows=[r for r in value["receipts"] if START<=datetime.fromisoformat(r["recorded_at"])<=END]
    groups=[];seen=set();sessions=set();requests=set()
    for role in evidence.ROLES:
        aid=ring.member(role);require(broker.registry.get(aid).role==role and broker.bindings[aid].role=="general35_"+role)
        pattern=re.compile(r"d3scope\.([a-f0-9]{64})\."+role)
        found=[r for r in rows if r["agent_id"]==aid and r["action"]=="put_memory" and pattern.fullmatch(r["subject"])]
        require(len(found)==1)
        sid=found[0]["session_id"];plan=pattern.fullmatch(found[0]["subject"]).group(1)
        require(sid not in sessions);sessions.add(sid)
        selected=[r for r in rows if r["agent_id"]==aid and r["session_id"]==sid]
        require(len(selected)==4 and [x for x in value["sessions"] if x["session_id"]==sid]==[{"session_id":sid,"agent_id":aid,"closed":True}])
        subjects=(sid,"d3scope."+plan+"."+role,"d3result."+plan+"."+role,sid)
        projected=[];last=None
        for (kind,action),subject in zip(evidence.STEPS,subjects):
            match=[r for r in selected if r["action"]==action and r["subject"]==subject]
            require(len(match)==1);r=match[0];stamp=datetime.fromisoformat(r["recorded_at"])
            require(stamp.utcoffset() is not None and (last is None or last<=stamp)
                and r["receipt_id"] not in seen and r["request_sha256"] not in requests
                and type(r["generation"]) is int and r["generation"]==2 and r["repeated"] is False)
            seen.add(r["receipt_id"]);requests.add(r["request_sha256"]);last=stamp
            req,res=r["request_sha256"],r["result_sha256"]
            projected.append(dict(kind=kind,action=action,generation=2,repeated=False,request_sha256=req,result_sha256=res,
                commitment_sha256=evidence.commitment(role,kind,action,req,res)))
        groups.append({"role":role,"receipts":projected})
    require(len(seen)==len(requests)==16 and len(sessions)==4)
    bundle={"public":marker.public_manifest(),"snapshot_sha256":FINAL,"roles":groups}
    evidence.assess(bundle)
    return bundle
