"""D3 V5 deterministic structured-task route, public DEV only.

No model or learned inference. Controlled phrase parsing is the V4 rule baseline;
V2 strict checks and exact arithmetic are reused. The caller's trusted bundle
SHA is only an integrity anchor, not proof of publisher authenticity.
"""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PINS={
    "hybrid_d3_dev.py":"1204205e1eeb2c2f39b5cbb7fe42ab1061f7439cbb56a9bd6664d3780493a501",
    "separated_d3_dev.py":"416a8e69ae63b34642468eeaaa159ef2d779d36dea30fc11c4635288666bd25c",
    "span_d3_dev.py":"3e08440dbfba31a82205941ba751f636c02f6a53d93f03c386d807d5425518e6",
}

def verify_code():
    for name,h in PINS.items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=h:
            raise ValueError("DEPENDENCY_PIN")

verify_code()
import hybrid_d3_dev as v2
import separated_d3_dev as v3
import span_d3_dev as v4

def need(ok,reason):
    if not ok: raise ValueError(reason)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),
                      allow_nan=False).encode("utf-8")

def active_exact(records, role, scope):
    matches=[r for r in records.values() if r.active and r.role==role and r.scope==scope]
    need(len(matches)==1,"MISSING_OR_AMBIGUOUS_ACTIVE")
    return matches[0]

def run(bundle_raw, *, trusted_bundle_sha256):
    actual=digest(bundle_raw) if type(bundle_raw) is bytes else None
    try:
        verify_code()
        target,capacity_unit,claims,records=v2._bundle(bundle_raw,trusted_bundle_sha256)
        quantity=active_exact(records,"quantity",target)
        capacity_scope=(target[0],target[1],capacity_unit,target[3])
        capacity=active_exact(records,"capacity",capacity_scope)
        rows=[];seen=set()
        for claim_id,prose in claims:
            axis,span,literal=v4.rule_parse(prose)
            need(axis not in seen,"CLAIM_AXIS_DUPLICATE")
            seen.add(axis)
            rows.append(dict(id=claim_id,axis=axis,literal=literal,quote=span,
                             evidence_id=quantity.id))
        need(seen==set(v2.AXES),"CLAIM_AXIS_SET")
        plan=canonical(dict(schema="d3-hybrid-plan-v2",bundle_sha256=trusted_bundle_sha256,
             claims=rows,operation=dict(name="ceil_coverage",quantity_id=quantity.id,
                                        capacity_id=capacity.id)))
        out=v2.run(bundle_raw,plan,bundle_sha256=trusted_bundle_sha256)
        need(out["status"]=="DEV_TYPED_EXECUTION_ONLY","V2_"+out.get("reason","STOP"))
        out.update(status="RULE_BASED_ONLY",raw_input_sha256=actual,
                   typed_rule_plan_sha256=digest(plan),
                   rule_code_sha256=PINS["span_d3_dev.py"],
                   strict_validator_sha256=PINS["hybrid_d3_dev.py"],
                   model_calls=0,provider_calls=0,rule_based_quality_only=True,
                   model_only_semantic_merit_proven=False,
                   semantic_learning_proven=False,operational_go=False,
                   global_homologation=False)
        return out
    except (ValueError,v2.Refused,v3.Refused) as error:
        return dict(status="ABSTAIN_RULE_BASED_ONLY",reason=str(error),
                    raw_input_sha256=actual,model_calls=0,provider_calls=0,
                    rule_based_quality_only=True,semantic_learning_proven=False,
                    model_only_semantic_merit_proven=False,operational_go=False,
                    global_homologation=False)
