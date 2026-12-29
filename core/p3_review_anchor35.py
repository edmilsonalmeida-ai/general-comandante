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
