"""Inactive D3 item7 actor protocol. Broker-mediated public evidence only.

No native approval anchor, direct plugin grant, GET, provider, installer, key
loading or generic signing endpoint. Caller is a future reviewed root launcher,
not an actor-controlled API. Host must prove durable admission and readback.
"""
from dataclasses import asdict,dataclass
from datetime import datetime,timezone
from hashlib import sha256
import json,re,time
from core import d3_public_scope35 as scope
from core.colony_postgres_broker import Broker,MAX_TTL,canonical,sign
from core.micelio_ledger import token
from core.ring9_runtime import recv_frame,send_frame,unique
from general_executor import connectors_ibge44 as ibge
from general_executor.public_get44 import RawResponse

RAW_MAX=4096
def require(ok):
    if not ok:raise PermissionError("D3_ACTOR_STOP_RECONCILE")
@dataclass(frozen=True)
class LaunchBinding:
    """Trusted root launcher input, independently derived from own UID/key,
    broker-bound registry, approved plan/code and native policy. This module
    cannot authenticate that launcher or install an owner approval.
    """
    role:str;actor:str;runtime:str;session:str;public:str
    seal:str;manifest:str;epoch:str;plan_id:str;code_pin:str
    mode:str="fixture" # protected future host may use live_http only after approval

def plan_from_body(body):
    require(type(body) is dict and type(body.get("tasks")) is list and len(body["tasks"])==7)
    tasks=[]
    for row,role in zip(body["tasks"],scope.ASSIGNMENTS):
        require(type(row) is dict and row.keys()=={"role","actor","runtime","actor_public","session","operation","operands","nonce"}
                and row["role"]==role and type(row["operands"]) is dict and row["operands"].keys()=={"municipality"})
        code=row["operands"]["municipality"]
        require(type(code) is int and (row["operation"],code)==scope.ASSIGNMENTS[role])
        require(type(row["actor"]) is str and token(row["actor"])==row["actor"])
        scope.pin(row["runtime"]);scope.pin(row["actor_public"]);scope.uid(row["session"])
        require(type(row["nonce"]) is str and scope.NONCE.fullmatch(row["nonce"]))
        tasks.append(scope.Task(role,row["actor"],row["runtime"],row["actor_public"],row["session"],row["operation"],code,row["nonce"]))
    for field in ("actor","runtime","actor_public","session","nonce"):
        require(len({getattr(t,field) for t in tasks})==7)
    for key in ("seal","manifest","epoch","code_pin"):scope.pin(body.get(key))
    require(type(body.get("issued")) is int and type(body.get("expires")) is int
            and 0<body["expires"]-body["issued"]<=scope.MAX_PLAN_TTL)
    p=scope.Plan(body["seal"],body["manifest"],body["epoch"],body["issued"],body["expires"],body["code_pin"],tuple(tasks))
    require(canonical(p.body)==canonical(body))
    return p
def bind(body,binding,signer,now):
    require(type(binding) is LaunchBinding and binding.role in scope.ASSIGNMENTS
            and binding.mode in ("fixture","live_http") and type(now) is int)
    p=plan_from_body(body);t=p.task(binding.role)
    require(p.issued<=now<p.expires and p.id==binding.plan_id and p.code_pin==binding.code_pin
            and (p.seal,p.manifest,p.epoch)==(binding.seal,binding.manifest,binding.epoch)
            and (t.actor,t.runtime,t.session,t.actor_public)==(binding.actor,binding.runtime,binding.session,binding.public)
            and signer.public_key().public_bytes_raw().hex()==binding.public)
    return p,t

def check_receipt(signed,result,actor,session,now):
    require(type(result) is dict and result.keys()=={"receipt","data","result_text"})
    f=signed["frame"];r=result["receipt"];raw=result["result_text"]
    Broker._check_receipt(r,actor,2)
    require(type(raw) is str and len(raw.encode())<=16384 and sha256(raw.encode()).hexdigest()==r["result_sha256"]
            and canonical(json.loads(raw,object_pairs_hook=unique))==canonical(result["data"])
            and r["session_id"]==session and r["action"]==f["action"]
            and r["subject"]==f["args"].get("key",session) and r["request_sha256"]==scope.hash_obj(f)
            and r["repeated"] is False)
    stamp=datetime.fromisoformat(r["recorded_at"])
    require(stamp.utcoffset() is not None and f["issued"]<=int(stamp.timestamp())<f["expires"] and int(stamp.timestamp())<=now)
    if f["action"] in ("open","close"):require(result["data"]==session)
    else:require(f["action"]=="put_memory" and canonical(result["data"])==canonical({"key":f["args"]["key"],"version":1}))
    return r,stamp

def checked_evidence(p,t,binding,reservation_receipt,packet,last,now):
    """Verify exact original bounded raw bytes; never issue another GET."""
    require(type(packet) is dict and packet.keys()=={"plan_id","role","actor","session","operation","municipality","code_pin",
           "reservation_request_sha256","reservation_receipt_id","raw_hex","content_type","value","evidence"})
    require((packet["plan_id"],packet["role"],packet["actor"],packet["session"],packet["operation"],packet["municipality"],packet["code_pin"])==
            (p.id,t.role,t.actor,t.session,t.operation,t.municipality,p.code_pin)
            and type(packet["municipality"]) is int
            and packet["reservation_request_sha256"]==reservation_receipt["request_sha256"]
            and packet["reservation_receipt_id"]==reservation_receipt["receipt_id"])
    h=packet["raw_hex"];require(type(h) is str and len(h)%2==0 and 2<=len(h)<=2*RAW_MAX and re.fullmatch("[a-f0-9]+",h))
    raw=bytes.fromhex(h)
    if t.operation=="ibge_municipality_get":
        url=ibge.LOCAL+str(t.municipality);operation="ibge.municipality.get";normalize=ibge._municipality_value
    else:
        require(t.operation=="sidra_population_2022_get")
        url=ibge.SIDRA+str(t.municipality)+ibge.SIDRA_END;operation="sidra.population_2022.get";normalize=ibge._population_value
    ev=packet["evidence"]
    require(type(ev) is dict and ev.keys()==set(ibge.Evidence.__dataclass_fields__))
    obj=ibge._parse(url,RawResponse(url,200,packet["content_type"],raw,"identity"))
    value=asdict(normalize(obj,t.municipality))
    require(canonical(packet["value"])==canonical(value))
    expected={"adapter_version":ibge.VERSION,"operation":operation,"source_url":url,
        "status_code":200,"transport":binding.mode,"request_sha256":ibge._digest({"operation":operation,"municipality":t.municipality,
          "url":url,"version":ibge.VERSION,"validation_context":None}),"raw_sha256":sha256(raw).hexdigest(),
        "normalized_sha256":ibge._digest(value),"raw_bytes":len(raw),
        "cost_mode":"fixture_no_charge" if binding.mode=="fixture" else "unmetered_public_get"}
    require(canonical({k:v for k,v in ev.items() if k!="captured_at_utc"})==canonical(expected))
    stamp=datetime.fromisoformat(ev["captured_at_utc"])
    require(stamp.utcoffset() is not None and last<=stamp and int(stamp.timestamp())<=now and int(stamp.timestamp())<p.expires)
    # Only a reference to the checked public evidence, bound to actor and
    # reservation receipt, is eligible for broker memory. No plaintext stored.
    ref=scope.hash_obj([scope.DOMAIN,"checked-result-v1",p.id,t.obj(),
          reservation_receipt["request_sha256"],reservation_receipt["receipt_id"],ev])
    return {"key":"d3result."+p.id+"."+t.role,"version":1,"value":"sha256:"+ref}

def serve(body,binding,signer,receive,send,*,clock=lambda:int(time.time())):
    p,t=bind(body,binding,signer,clock())
    require(recv_frame(receive)=={"mode":"D3_BROKER_MEDIATED_PUBLIC","plan_id":p.id,"role":t.role,"session":t.session})
    last=None
    def execute(phase,op,args):
        nonlocal last
        # Host must finish pre-sign lease, custody and snapshot checks first.
        require(recv_frame(receive)=={"mode":"G4_READY_TO_SIGN","plan_id":p.id,"session":t.session,"phase":phase})
        now=clock();require(p.issued<=now<p.expires)
        req=sign(signer,p.seal,t.actor,t.session,op,args,ttl=min(MAX_TTL,p.expires-now))
        require(p.issued<=req["frame"]["issued"]<req["frame"]["expires"]<=p.expires)
        send_frame(send,{"request":req})
        receipt,stamp=check_receipt(req,recv_frame(receive),t.actor,t.session,clock())
        require(last is None or stamp>=last);last=stamp
        return receipt
    execute("open","open",{})
    res=execute("reserve","put_memory",scope.reservation(p,t.role))
    # Unknown, malformed, denied or failed source terminates immediately.
    # No retry, redispatch or automatic close on an ambiguous reservation.
    packet=recv_frame(receive)
    args=checked_evidence(p,t,binding,res,packet,last,clock())
    execute("result","put_memory",args)
    execute("close","close",{})
    send_frame(send,{"state":"D3_ACTOR_EVIDENCE_CHECKED","input_source_mode_claim":binding.mode,
                    "native_source_proven":False,"native_host_attestation_proven":False,
                    "native_plugin_grant":False,"native_owner_approval_proven":False,"durable_fence_proven":False,
                    "semantic_learning_proven":False})
