"""D3 prospective admission predicates: inactive, no native authority or I/O."""
from dataclasses import dataclass
from datetime import datetime
import re
from core import d3_github_approval_review35 as a
from core import d3_public_scope35 as scope
from core import d3_github_https_reader35 as https
from core import p2_d3_carry_anchor35 as anchor
from core import d3_file_anchor35 as files
from core.colony_postgres_broker import Broker,canonical
from core.p2_coordinator35 import stable_snapshot
from core.ring9_host_readback import OLD_RECEIPT_PIN

PREFLIGHT_RUN=52102412847
HOST="DESKTOP-17H2JDJ"
RUNNER="GENERAL-LAB-WINDOWS"
WORKFLOW_PATH=a.PATH
DOMAIN="D3_PROSPECTIVE_NATIVE_ADMISSION_V1"
class Stop(PermissionError): pass
def req(value):
    if not value: raise Stop("D3_ADMISSION_STOP_READ_ONLY")

@dataclass(frozen=True)
class ReviewWindow:
    job:a.ExpectedJob
    code_pin:str
    not_before:int
    expires:int
    def verify(self,now):
        req(type(self.job) is a.ExpectedJob and type(now) is int
            and self.job.run_id!=PREFLIGHT_RUN
            and type(self.not_before) is int and type(self.expires) is int
            and 0<self.expires-self.not_before<=900
            and self.not_before<=now<self.expires
            and type(self.code_pin) is str and re.fullmatch("[a-f0-9]{64}",self.code_pin))
        self.job.body()
        return True

def context(window,env,host,platform,now):
    """Review from native host's observations, NOT proof env values are authentic."""
    window.verify(now);j=window.job
    pinned={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch",
        "GITHUB_REPOSITORY":a.REPO,"GITHUB_REPOSITORY_ID":str(a.REPO_ID),
        "GITHUB_REPOSITORY_OWNER":a.OWNER,"GITHUB_ACTOR":a.OWNER,
        "GITHUB_ACTOR_ID":str(a.OWNER_ID),"GITHUB_TRIGGERING_ACTOR":a.OWNER,
        "GITHUB_REF":"refs/heads/main","GITHUB_SHA":j.head_sha,
        "GITHUB_WORKFLOW_SHA":j.head_sha,"GITHUB_RUN_ID":str(j.run_id),
        "GITHUB_RUN_ATTEMPT":"1","GITHUB_WORKFLOW_REF":a.REPO+"/"+WORKFLOW_PATH+"@refs/heads/main",
        "RUNNER_NAME":RUNNER,"RUNNER_OS":"Windows","RUNNER_ENVIRONMENT":"self-hosted"}
    req(platform=="win32" and host==HOST and all(env.get(k)==v for k,v in pinned.items())
        and env.get("RUNNER_DEBUG")!="1")
    return scope.hash_obj([DOMAIN,"context",j.id,window.code_pin,window.not_before,window.expires])

def readback(window,package,started,finished,now):
    """Checks already collected readback; supplied receipt is not native proof."""
    window.verify(now)
    req(all(type(x) is int for x in (started,finished))
        and window.not_before<=started<=finished<=now<window.expires
        and finished-started<=28 and now-finished<=30)
    # Pure package check binds actual exact job URLs, source and observed timestamps;
    # supplied synthetic bytes cannot establish network provenance.
    pin=https.validate_package(window.job,package,now)
    req(all(started<=row["observed"]<=finished for row in package.values()))
    return scope.hash_obj([DOMAIN,"https",window.job.id,pin,started,finished])

def review_plan(window,plan,broker,ring,env,host,platform,package,started,read_finished,now,preflight):
    """No new policy grant. Binds private plan after own-run fresh approval readback."""
    ctx_digest=context(window,env,host,platform,now)
    read_digest=readback(window,package,started,read_finished,now)
    req(type(read_finished) is int and window.not_before<=read_finished<=now
        and now-read_finished<=30 and type(plan) is scope.Plan
        and read_finished<=plan.issued<=now<plan.expires<=window.expires
        and plan.code_pin==window.code_pin and files.check_preflight(preflight))
    wanted=scope.build_plan(broker,ring,{t.role:t.session for t in plan.tasks},
            {t.role:t.nonce for t in plan.tasks},issued=plan.issued,expires=plan.expires,code_pin=plan.code_pin)
    req(canonical(wanted.body)==canonical(plan.body))
    pin=scope.hash_obj([DOMAIN,window.job.id,ctx_digest,read_digest,plan.id,
            anchor.CURRENT_PIN,files.CARRY_FILE,files.CARRY_ID])
    return {"status":"D3_PROSPECTIVE_ADMISSION_CONTRACT_MATCH","review_sha256":pin,
        "dispatch_authorized":False,"native_owner_approval_proven":False,
        "native_actor_sessions_proven":False,"durable_fence_proven":False,
        "native_host_lease_proven":False,"provider_calls":0,"writes":0}

def incremental(before,after,signed_request,raw_result,broker,plan,role,phase,now,*,expected_plan_id,expected_before_sha256,expected_result_args=None):
    """Pure exact one-effect comparison; caller must use independent HostReadback.
    Accept only this role's open/reservation/result/close; no GET permission.
    """
    req(type(broker) is Broker and type(plan) is scope.Plan and type(now) is int
        and plan.issued<=now<plan.expires)
    req(type(expected_plan_id) is str and expected_plan_id==plan.id
        and type(expected_before_sha256) is str and re.fullmatch("[a-f0-9]{64}",expected_before_sha256))
    t=plan.task(role);q=broker.prepare(signed_request)
    req(phase in ("open","reserve","result","close") and q["action"]=={"open":"open","reserve":"put_memory","result":"put_memory","close":"close"}[phase])
    req(type(q) is dict and q.get("generation")==2 and q.get("seal")==plan.seal
        and q.get("actor")==t.actor and q.get("session")==t.session
        and q.get("role")=="general35_"+role and q.get("action") in ("open","put_memory","close")
        and plan.issued<=q["issued"]<=now<q["expires"]<=plan.expires)
    result=broker.validate_result(q,raw_result)
    r=result["receipt"];Broker._check_receipt(r,t.actor,2)
    stamp=datetime.fromisoformat(r["recorded_at"])
    req(stamp.utcoffset() is not None and q["issued"]<=int(stamp.timestamp())<=now<q["expires"])
    req(r["session_id"]==t.session and r["action"]==q["action"]
        and r["request_sha256"]==q["request_sha256"] and r["repeated"] is False)
    before=stable_snapshot(before);after=stable_snapshot(after)
    req(scope.hash_obj(before)==expected_before_sha256)
    def unique_rows(value):
        for key,fields in (("sessions",("session_id",)),("receipts",("receipt_id",)),
                           ("receipts",("request_sha256",)),("messages",("message_id",)),
                           ("acks",("message_id",)),("memories",("agent_id","key","version"))):
            rows=value[key]
            req(all(type(row) is dict and all(f in row and (type(row[f]) is int and row[f]>0
                if f=="version" else type(row[f]) is str) for f in fields) for row in rows))
            keys=[canonical([row[f] for f in fields]) for row in rows]
            req(len(keys)==len(set(keys)))
    unique_rows(before);unique_rows(after)
    req(before['seal']==plan.seal and before['old_receipt_count']==77 and before['old_receipt_digest']==OLD_RECEIPT_PIN)
    want={**before,**{k:list(before[k]) for k in ("sessions","receipts","messages","acks","memories")}}
    req(not any(x["receipt_id"]==r["receipt_id"] or x["request_sha256"]==r["request_sha256"]
                for x in want["receipts"]))
    want["receipts"].append(r)
    op=q["action"];args=q["args"];sess={"session_id":t.session,"agent_id":t.actor,"closed":False}
    def exact_memory(wanted):
        req(type(wanted) is dict and set(wanted)=={"key","version","value"}
            and type(wanted["version"]) is int and wanted["version"]==1
            and type(wanted["key"]) is str and type(wanted["value"]) is str
            and re.fullmatch("sha256:[a-f0-9]{64}",wanted["value"]))
        rows=[x for x in want["memories"] if x["agent_id"]==t.actor and x["key"]==wanted["key"]]
        expected={"agent_id":t.actor,"key":wanted["key"],"version":1,"ref":wanted["value"]}
        req(len(rows)==1 and canonical(rows[0])==canonical(expected))
    reserved=scope.reservation(plan,role)
    result_key="d3result."+plan.id+"."+role
    if op=="open":
        req(args=={} and not any(x["session_id"]==t.session for x in want["sessions"]))
        want["sessions"].append(sess)
    elif op=="close":
        req(args=={} and sess in want["sessions"] and type(expected_result_args) is dict
            and expected_result_args.get("key")==result_key)
        exact_memory(reserved);exact_memory(expected_result_args)
        want["sessions"].remove(sess);want["sessions"].append({**sess,"closed":True})
    else:
        req(sess in want["sessions"] and type(args) is dict and set(args)=={"key","version","value"}
            and args["version"]==1 and type(args["version"]) is int
            and not any(x["agent_id"]==t.actor and x["key"]==args["key"] for x in want["memories"]))
        req((phase=="reserve" and canonical(args)==canonical(reserved)) or
            (phase=="result" and args["key"]==result_key and canonical(args)==canonical(expected_result_args)
             and type(args["value"]) is str and re.fullmatch("sha256:[a-f0-9]{64}",args["value"])))
        if phase=="result":exact_memory(reserved)
        want["memories"].append({"agent_id":t.actor,"key":args["key"],"version":1,"ref":args["value"]})
    req(canonical(stable_snapshot(want))==canonical(after))
    return True


# Post-commit comparison ONLY. This function is not an admission path and
# must never return a parameter for execution. Pre-dispatch Broker.prepare
# remains mandatory and SQL checks expiry after waiting on locks.
def _historical_parameter(broker,signed_request,prepared_bytes):
    import json
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from core.colony_postgres_broker import MAX_TTL
    try:
        req(type(broker) is Broker and type(prepared_bytes) is bytes and 0<len(prepared_bytes)<8192
            and type(signed_request) is dict and set(signed_request)=={"frame","signature"})
        frame=signed_request["frame"];signature=signed_request["signature"]
        req(type(frame) is dict and set(frame)=={"domain","actor","session","seal","action","args","issued","expires","nonce"}
            and type(signature) is str and re.fullmatch("[0-9a-f]{128}",signature)
            and type(frame["issued"]) is int and type(frame["expires"]) is int
            and 0<frame["expires"]-frame["issued"]<=MAX_TTL and frame["seal"]==broker.seal)
        actor=frame["actor"];entry=broker.registry.get(actor)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(broker.auth.public[actor])).verify(bytes.fromhex(signature),canonical(frame))
        expected=dict(frame,space=scope.hash_obj([entry.agent_id,entry.memory_ref]),role=broker.bindings[actor].role,
                      generation=broker.auth.generation,request_sha256=scope.hash_obj(frame))
        req(canonical(expected)==prepared_bytes)
        q=json.loads(prepared_bytes);req(type(q) is dict and canonical(q)==prepared_bytes)
        return q
    except Exception:raise Stop("D3_COMMITTED_PROOF_STOP_READ_ONLY") from None
def incremental_committed(before,after,signed_request,prepared_bytes,raw_result,broker,plan,role,phase,now,*,expected_plan_id,expected_before_sha256,expected_result_args=None):
    """Post-commit-only exact comparison. Never authorizes a dispatch; caller uses independent readback and the exact bytes previously admitted.
    Accept only this role's open/reservation/result/close; no GET permission.
    """
    req(type(broker) is Broker and type(plan) is scope.Plan and type(now) is int
        and plan.issued<=now<plan.expires)
    req(type(expected_plan_id) is str and expected_plan_id==plan.id
        and type(expected_before_sha256) is str and re.fullmatch("[a-f0-9]{64}",expected_before_sha256))
    t=plan.task(role);q=_historical_parameter(broker,signed_request,prepared_bytes)
    req(phase in ("open","reserve","result","close") and q["action"]=={"open":"open","reserve":"put_memory","result":"put_memory","close":"close"}[phase])
    req(type(q) is dict and q.get("generation")==2 and q.get("seal")==plan.seal
        and q.get("actor")==t.actor and q.get("session")==t.session
        and q.get("role")=="general35_"+role and q.get("action") in ("open","put_memory","close")
        and plan.issued<=q["issued"]<q["expires"]<=plan.expires and q["issued"]<=now)
    result=broker.validate_result(q,raw_result)
    r=result["receipt"];Broker._check_receipt(r,t.actor,2)
    stamp=datetime.fromisoformat(r["recorded_at"])
    req(stamp.utcoffset() is not None and q["issued"]<=int(stamp.timestamp())<q["expires"] and int(stamp.timestamp())<=now)
    req(r["session_id"]==t.session and r["action"]==q["action"]
        and r["request_sha256"]==q["request_sha256"] and r["repeated"] is False)
    before=stable_snapshot(before);after=stable_snapshot(after)
    req(scope.hash_obj(before)==expected_before_sha256)
    def unique_rows(value):
        for key,fields in (("sessions",("session_id",)),("receipts",("receipt_id",)),
                           ("receipts",("request_sha256",)),("messages",("message_id",)),
                           ("acks",("message_id",)),("memories",("agent_id","key","version"))):
            rows=value[key]
            req(all(type(row) is dict and all(f in row and (type(row[f]) is int and row[f]>0
                if f=="version" else type(row[f]) is str) for f in fields) for row in rows))
            keys=[canonical([row[f] for f in fields]) for row in rows]
            req(len(keys)==len(set(keys)))
    unique_rows(before);unique_rows(after)
    req(before['seal']==plan.seal and before['old_receipt_count']==77 and before['old_receipt_digest']==OLD_RECEIPT_PIN)
    want={**before,**{k:list(before[k]) for k in ("sessions","receipts","messages","acks","memories")}}
    req(not any(x["receipt_id"]==r["receipt_id"] or x["request_sha256"]==r["request_sha256"]
                for x in want["receipts"]))
    want["receipts"].append(r)
    op=q["action"];args=q["args"];sess={"session_id":t.session,"agent_id":t.actor,"closed":False}
    def exact_memory(wanted):
        req(type(wanted) is dict and set(wanted)=={"key","version","value"}
            and type(wanted["version"]) is int and wanted["version"]==1
            and type(wanted["key"]) is str and type(wanted["value"]) is str
            and re.fullmatch("sha256:[a-f0-9]{64}",wanted["value"]))
        rows=[x for x in want["memories"] if x["agent_id"]==t.actor and x["key"]==wanted["key"]]
        expected={"agent_id":t.actor,"key":wanted["key"],"version":1,"ref":wanted["value"]}
        req(len(rows)==1 and canonical(rows[0])==canonical(expected))
    reserved=scope.reservation(plan,role)
    result_key="d3result."+plan.id+"."+role
    if op=="open":
        req(args=={} and not any(x["session_id"]==t.session for x in want["sessions"]))
        want["sessions"].append(sess)
    elif op=="close":
        req(args=={} and sess in want["sessions"] and type(expected_result_args) is dict
            and expected_result_args.get("key")==result_key)
        exact_memory(reserved);exact_memory(expected_result_args)
        want["sessions"].remove(sess);want["sessions"].append({**sess,"closed":True})
    else:
        req(sess in want["sessions"] and type(args) is dict and set(args)=={"key","version","value"}
            and args["version"]==1 and type(args["version"]) is int
            and not any(x["agent_id"]==t.actor and x["key"]==args["key"] for x in want["memories"]))
        req((phase=="reserve" and canonical(args)==canonical(reserved)) or
            (phase=="result" and args["key"]==result_key and canonical(args)==canonical(expected_result_args)
             and type(args["value"]) is str and re.fullmatch("sha256:[a-f0-9]{64}",args["value"])))
        if phase=="result":exact_memory(reserved)
        want["memories"].append({"agent_id":t.actor,"key":args["key"],"version":1,"ref":args["value"]})
    req(canonical(stable_snapshot(want))==canonical(after))
    return True
