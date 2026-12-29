"""Inactive actor-side P3 protocol. Own enrolled signer only, no host/DB imports."""
from dataclasses import dataclass
from uuid import UUID
import re,time
from core import p3_public_review35 as review
from core.colony_postgres_broker import sign,MAX_TTL
from core.ring9_runtime import require,recv_frame,send_frame
from core.d3_public_actor35 import check_receipt

ROLES=review.REVIEWERS
MAX_PLAN=1500
FINAL_295="beb33cac5cfe48fdd6b422c0f548cc78cfe7adb0cd5ea70183b1bad764cdb70e"
FIELDS={"role","actor","public","runtime","seal","manifest","epoch","session","nonce","code","issued","expires","evidence"}
def pin(v):require(type(v) is str and re.fullmatch("[0-9a-f]{64}",v));return v
def validate(plan):
    require(type(plan) is dict and set(plan)==FIELDS and plan["role"] in ROLES
        and type(plan["actor"]) is str and re.fullmatch("new35-[0-9a-f]{32}",plan["actor"])
        and type(plan["session"]) is str and str(UUID(plan["session"]))==plan["session"]
        and type(plan["issued"]) is int and type(plan["expires"]) is int
        and 0<plan["expires"]-plan["issued"]<=MAX_PLAN)
    for k in ("public","runtime","seal","manifest","epoch","nonce","code","evidence"):pin(plan[k])
    require(plan["nonce"]!="0"*64 and plan["evidence"]==review.digest(review.public_manifest()))
    return review.digest(plan)
@dataclass(frozen=True)
class Binding:
    """Only a trusted protected launcher may construct this from enrolled UID/key and host plan digest."""
    role:str;actor:str;public:str;plan_id:str;code:str

def serve(plan,manifest,binding,signer,receive,send,*,clock=lambda:int(time.time())):
    pid=validate(plan);require(type(binding) is Binding
        and (plan["role"],plan["actor"],plan["public"],pid,plan["code"])==(binding.role,binding.actor,binding.public,binding.plan_id,binding.code)
        and signer.public_key().public_bytes_raw().hex()==binding.public and review.digest(manifest)==plan["evidence"])
    require(plan["issued"]<=clock()<plan["expires"])
    last=None
    def act(phase,op,args,verdict=None):
        nonlocal last
        require(recv_frame(receive)=={"mode":"P3_READY_TO_SIGN","plan_id":pid,"session":plan["session"],"phase":phase})
        now=clock();require(plan["issued"]<=now<plan["expires"])
        frame=sign(signer,plan["seal"],plan["actor"],plan["session"],op,args,ttl=min(MAX_TTL,plan["expires"]-now))
        require(plan["issued"]<=frame["frame"]["issued"]<frame["frame"]["expires"]<=plan["expires"])
        packet={"request":frame}
        if verdict is not None:packet["verdict"]=verdict
        send_frame(send,packet)
        receipt,stamp=check_receipt(frame,recv_frame(receive),plan["actor"],plan["session"],clock())
        require(last is None or stamp>=last);last=stamp
        return receipt
    act("open","open",{})
    verdict=review.review(manifest,plan["role"],plan["nonce"],plan["session"])
    act("review","put_memory",review.own_memory(verdict),verdict)
    act("close","close",{})
    send_frame(send,{"mode":"P3_REVIEW_COMPLETE","plan_id":pid,"verdict_sha256":review.digest(verdict)})

