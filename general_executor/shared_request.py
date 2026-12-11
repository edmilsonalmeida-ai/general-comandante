"""Offline request contract; never dispatches or executes arbitrary commands."""
import hashlib
import json
import re

def validate(request):
    if type(request) is not dict or set(request) != {"id","origin","operation","scope"}:
        raise ValueError("invalid fields")
    if not isinstance(request["id"],str) or not re.fullmatch(r"GENERAL-LOCAL-L4-[0-9]{3}",request["id"]):
        raise ValueError("invalid id")
    if (request["origin"], request["scope"]) != ("general", "LAB") or request["operation"] not in (
        "synthetic_roundtrip", "synthetic_l4_models_v1"
    ):
        raise ValueError("operation not allowed")
    return hashlib.sha256(json.dumps(request,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def prepare(request):
    return {"request":request.copy(),"sha256":validate(request),"status":"PENDING_APPROVAL","provider_calls":0}
