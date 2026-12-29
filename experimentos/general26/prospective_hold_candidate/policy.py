"""E-LEGACY-HOLD prospective policy anchor; offline, no transport or grant.
This is an immutable budget carry-forward record for the existing future
atomic journal, not a new ledger, reservation engine or replacement for T2.
Never reads the legacy store, credentials, provider exports or private data.
"""
from hashlib import sha256
import json,re

DOMAIN="general26-prospective-hold-v1"
CAP_MICRO=2_000_000
LEGACY_HOLD_MICRO=210_000
CANARY_LIMIT_MICRO=10_000
POLICY_REF="https://github.com/edmilsonalmeida-ai/general-comandante/issues/26#issuecomment-8157428729"
ACCOUNT_RO_REF="https://github.com/edmilsonalmeida-ai/general-comandante/issues/26#issuecomment-8184100406"
# No individual legacy attribution is established. The internal 957 micro
# estimate is already covered by the aggregate hold, not added again.
def need(ok,code="PROSPECTIVE_POLICY_REFUSED"):
    if not ok:raise PermissionError(code)
def pin(value):
    need(type(value) is str and re.fullmatch("[a-f0-9]{64}",value) and value!="0"*64);return value
def amount(value,maximum=CAP_MICRO):
    need(type(value) is int and 0<=value<=maximum);return value
def canonical(value):
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(",",":")).encode("ascii")
    need(0<len(raw)<=16384)
    return raw
def digest(value):return sha256(canonical(value)).hexdigest()

def build(*,store_identity_sha256,inventory_sha256,commitments,unresolved_inventory):
    """The caller must independently prove exact private store and inventory.
    No caller bool can create custody, credential or dispatch authority.
    commitments are only amounts OUTSIDE the aggregate legacy hold.
    Uncertain/admitted reservations are counted in full; never release here.
    """
    pin(store_identity_sha256);pin(inventory_sha256)
    need(type(unresolved_inventory) is bool and type(commitments) is list and len(commitments)<=128)
    keys=set();rows=[]
    for row in commitments:
        need(type(row) is dict and set(row)=={"commitment_sha256","scope","state","exposure_micro"})
        key=pin(row["commitment_sha256"]);need(key not in keys);keys.add(key)
        need(row["scope"] in ("prospective","separate_other") and type(row["scope"]) is str)
        need(row["state"] in ("settled","reserved","uncertain") and type(row["state"]) is str)
        value=amount(row["exposure_micro"]);need(value>0)
        rows.append(dict(row))
    rows.sort(key=lambda r:r["commitment_sha256"])
    exposure=sum(r["exposure_micro"] for r in rows)
    upper=max(0,CAP_MICRO-LEGACY_HOLD_MICRO-exposure)
    return {"domain":DOMAIN,"policy_ref":POLICY_REF,"account_ro_ref":ACCOUNT_RO_REF,
        "legacy_state":"E-LEGACY-HOLD","legacy_hold_micro":LEGACY_HOLD_MICRO,"aggregate_cap_micro":CAP_MICRO,
        "store_identity_sha256":store_identity_sha256,"inventory_sha256":inventory_sha256,
        "unresolved_inventory":unresolved_inventory,"commitments":rows,
        "new_exposure_micro":exposure,"residual_upper_bound_micro":upper,
        "bounded_projection_micro":0 if unresolved_inventory else upper,
        "legacy_billing_reconciled":False,"credential_binding_proven":False,
        "custody_verified":False,"live_authorized":False,"provider_calls":0}

def verify_readback(raw,*,expected_sha256,expected_store_identity_sha256,expected_inventory_sha256):
    """Strict canonical readback of a policy record from the existing future
    journal. External trusted pins are mandatory; this is content-only.
    """
    pin(expected_sha256);pin(expected_store_identity_sha256);pin(expected_inventory_sha256)
    need(type(raw) is bytes and 0<len(raw)<=16384 and sha256(raw).hexdigest()==expected_sha256)
    def pairs(items):
        out=dict(items);need(len(out)==len(items));return out
    try:doc=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
    except (ValueError,TypeError,UnicodeError):raise PermissionError("PROSPECTIVE_POLICY_REFUSED") from None
    need(type(doc) is dict and doc.get("store_identity_sha256")==expected_store_identity_sha256
        and doc.get("inventory_sha256")==expected_inventory_sha256)
    want=build(store_identity_sha256=expected_store_identity_sha256,inventory_sha256=expected_inventory_sha256,
        commitments=doc.get("commitments"),unresolved_inventory=doc.get("unresolved_inventory"))
    need(canonical(want)==raw)
    return want

def project_canary(record,*,upper_cost_micro):
    """A necessary arithmetic bound, never a reservation or dispatch permit.
    upper_cost_micro must be supplied by a separately authenticated tariff/
    tokenizer bound. This module cannot prove that bound or authorize spend.
    """
    amount(upper_cost_micro);need(upper_cost_micro>0)
    want=build(store_identity_sha256=record.get("store_identity_sha256"),
        inventory_sha256=record.get("inventory_sha256"),commitments=record.get("commitments"),
        unresolved_inventory=record.get("unresolved_inventory"))
    need(canonical(record)==canonical(want))
    within=(not want["unresolved_inventory"] and upper_cost_micro<=CANARY_LIMIT_MICRO
        and upper_cost_micro<=want["bounded_projection_micro"])
    return {"status":"ARITHMETIC_BOUND_ONLY" if within else "BOUND_REFUSED",
        "candidate_upper_cost_micro":upper_cost_micro,"projection_sha256":digest(want),
        "legacy_billing_reconciled":False,"credential_binding_proven":False,"custody_verified":False,
        "reservation_committed":False,"live_authorized":False,"provider_calls":0}
