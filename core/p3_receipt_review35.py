"""Inactive P3 sanitized receipt metadata review; no DB, key loading or I/O.
The host must first prove exact native G4 snapshot and enrolled role/session.
Reviewers independently validate this bounded projection, not private payloads
or the raw signatures (which are deliberately absent).
"""
from uuid import UUID
import re
from core import p3_public_review35 as marker
from core.colony_postgres_broker import canonical

DOMAIN="general35-p3-g4-receipt-evidence-v2"
FINAL="beb33cac5cfe48fdd6b422c0f548cc78cfe7adb0cd5ea70183b1bad764cdb70e"
ROLES=tuple(t[0] for t in marker.TARGETS)
STEPS=(("open","open"),("reservation","put_memory"),("result","put_memory"),("close","close"))
KEYS={"kind","action","generation","repeated","request_sha256","result_sha256","commitment_sha256"}
def need(ok):
    if not ok:raise PermissionError("P3_RECEIPT_EVIDENCE_DENIED")
def pin(v):return type(v) is str and re.fullmatch("[a-f0-9]{64}",v) is not None
def commitment(role,kind,action,request,result):
    need(role in ROLES and (kind,action) in STEPS and pin(request) and pin(result))
    return marker.digest([DOMAIN,FINAL,role,kind,action,2,False,request,result])
def assess(bundle):
    need(type(bundle) is dict and set(bundle)=={"public","snapshot_sha256","roles"} and bundle["snapshot_sha256"]==FINAL)
    pub=marker.evaluate(bundle["public"])
    rows=bundle["roles"];need(type(rows) is list and len(rows)==4)
    reqs=set();commitments=set();findings=[]
    for role,group in zip(ROLES,rows):
        need(type(group) is dict and set(group)=={"role","receipts"} and group["role"]==role
            and type(group["receipts"]) is list and len(group["receipts"])==4)
        verified=[]
        for (kind,action),r in zip(STEPS,group["receipts"]):
            need(type(r) is dict and set(r)==KEYS and r["kind"]==kind and r["action"]==action
                and type(r["generation"]) is int and r["generation"]==2 and r["repeated"] is False
                and pin(r["request_sha256"]) and pin(r["result_sha256"]) and pin(r["commitment_sha256"]))
            expected=commitment(role,kind,action,r["request_sha256"],r["result_sha256"])
            need(r["commitment_sha256"]==expected and expected not in commitments and r["request_sha256"] not in reqs)
            commitments.add(expected);reqs.add(r["request_sha256"]);verified.append(expected)
        findings.append({"role":role,"receipt_count":4,"receipt_commitments":verified,"group_sha256":marker.digest(group)})
    need(len(reqs)==len(commitments)==16)
    return {"scope":"sanitized_receipt_metadata_integrity_only","source_snapshot_sha256":FINAL,
        "public_manifest_sha256":pub["manifest_sha256"],"bundle_sha256":marker.digest(bundle),"receipt_count":16,
        "findings":findings,"raw_receipt_signatures_independently_checked":False,"semantic_learning_proven":False}
def review(bundle,role,nonce,session):
    need(type(role) is str and role in marker.REVIEWERS and pin(nonce) and nonce!="0"*64)
    need(type(session) is str and str(UUID(session))==session)
    return {"domain":DOMAIN,"reviewer":role,"nonce":nonce,"session":session,
        "verdict":"SANITIZED_RECEIPT_METADATA_CONSISTENT","technical":assess(bundle)}
def memory(bundle,verdict):
    need(type(verdict) is dict and set(verdict)=={"domain","reviewer","nonce","session","verdict","technical"})
    expected=review(bundle,verdict["reviewer"],verdict["nonce"],verdict["session"])
    need(canonical(verdict)==canonical(expected))
    return {"key":"p3review."+marker.digest([DOMAIN,verdict["reviewer"],verdict["nonce"],verdict["session"]]),
        "version":1,"value":"sha256:"+marker.digest(expected)}
