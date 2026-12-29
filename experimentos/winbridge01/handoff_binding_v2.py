"""Inactive bridge between #98 handoff and #145 receipt context.
No database, transport, host admission, key provisioning or dispatch here.
A trusted caller must independently bind the producer and recovery public
keys, expected checkpoint digest and run context. A fixture is not a binding.
"""
from hashlib import sha256
from scripts import general26_handoff_lab as handoff
from contract import request

def need(value):
    if not value:
        raise PermissionError("HANDOFF_BINDING_DENIED")

def checkpoint_job(folder, ctx, expected, producer_public):
    need(type(producer_public) is bytes and len(producer_public)==32 and producer_public!=bytes(32))
    need(type(expected) is str and handoff.re.fullmatch("[0-9a-f]{64}",expected))
    obj,stamp=handoff.verify(folder,"checkpoint")
    handoff.validate_checkpoint(obj,ctx,handoff.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ"))
    need(stamp==expected and obj["key"]==sha256(producer_public).hexdigest())
    return request("g26-handoff-"+stamp,"independent_canary")

def verify_ack(folder,out,ctx,expected,producer_public,recovery_public,job):
    need(job==checkpoint_job(folder,ctx,expected,producer_public))
    need(type(recovery_public) is bytes and len(recovery_public)==32
         and recovery_public!=bytes(32) and recovery_public!=producer_public)
    ack,stamp=handoff.verify(out,"ack")
    need(ack["key"]==sha256(recovery_public).hexdigest())
    need(stamp==handoff.verify_pair(folder,out,ctx,expected))
    return stamp
