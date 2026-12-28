"""V6 closed-domain route; independently pinned vocabulary + source packet.

No open prose, model, identifier-based answer lookup or source-derived lexicon.
The trusted caller pins domain, revision, exact vocabulary and bundle bytes.
Aliases map only atomic vocabulary entries; unknown or qualified phrases refuse.
Pins establish byte integrity, not issuer authentication or actual agent merit.
"""
import hashlib,re,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PINS={"hybrid_d3_dev.py":"1204205e1eeb2c2f39b5cbb7fe42ab1061f7439cbb56a9bd6664d3780493a501",
      "separated_d3_dev.py":"416a8e69ae63b34642468eeaaa159ef2d779d36dea30fc11c4635288666bd25c",
      "span_d3_dev.py":"3e08440dbfba31a82205941ba751f636c02f6a53d93f03c386d807d5425518e6",
      "rule_route_d3.py":"9d6ab67c63b2d487e7ddbdb1c4c189b87b0108d337dfdab06e90306ea7d13d13"}
def digest(raw): return hashlib.sha256(raw).hexdigest()
def need(ok,reason):
    if not ok: raise ValueError(reason)
def verify():
    for name,h in PINS.items(): need(digest((ROOT/name).read_bytes())==h,"DEPENDENCY_PIN")
verify()
import hybrid_d3_dev as v2
import separated_d3_dev as v3
import span_d3_dev as v4
import rule_route_d3 as v5

ATOMIC_AXES=("territorio","unidade","variavel")
ATOM=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
PERIOD=re.compile(r"[1-9][0-9]{3}-Q[1-4]\Z")
FORBIDDEN=frozenset(("somente","apenas","exclusivamente","nao","quase","cerca","menos",
    "mais","aproximadamente","parcialmente","talvez","possivelmente","nenhum","nenhuma",
    "todo","toda","todos","todas","exceto","inclusive","entre","ate","desde","sem","contra",
    "e","ou","mas","alem","tambem","outra","outro","outras","outros","versus","restrito",
    "restrita","limitado","limitada"))

def atom(value):
    need(type(value) is str and 1<=len(value)<=96 and ATOM.fullmatch(value),"ATOM_SYNTAX")
    need(not set(value.split("-")) & FORBIDDEN,"QUALIFIED_OR_MULTI_INTENT")
    return value

def period(value):
    need(type(value) is str and PERIOD.fullmatch(value),"PERIOD_SYNTAX")
    return value

def fields(obj, keys):
    need(type(obj) is dict and set(obj)==set(keys),"VOCAB_SCHEMA_FIELDS")

def vocabulary(raw,*,trusted_sha256,trusted_domain,trusted_revision):
    need(type(raw) is bytes and 0<len(raw)<=32768 and digest(raw)==trusted_sha256,"VOCAB_PIN")
    obj=v2._parse(raw,32768)
    fields(obj,("schema","domain","revision","state","period","axes"))
    need(obj["schema"]=="d3-atomic-domain-v1" and
         atom(obj["domain"])==atom(trusted_domain),"VOCAB_DOMAIN")
    need(type(trusted_revision) is int and 1<=trusted_revision<=10**9 and
         type(obj["revision"]) is int and obj["revision"]==trusted_revision and
         obj["state"]=="active","VOCAB_STALE_OR_INACTIVE")
    need(obj["period"]=="YYYY-QN_1000_9999_Q1_Q4","VOCAB_PERIOD_SYNTAX")
    fields(obj["axes"],ATOMIC_AXES)
    mapping={};canonical={}
    for axis in ATOMIC_AXES:
        entries=obj["axes"][axis]
        need(type(entries) is list and 2<=len(entries)<=120,"VOCAB_ATOM_COUNT")
        lookup={};canonical[axis]=set()
        for entry in entries:
            fields(entry,("atom","aliases"))
            key=atom(entry["atom"])
            need(type(entry["aliases"]) is list and len(entry["aliases"])<=12,"VOCAB_ALIAS_COUNT")
            names=[key]+[atom(alias) for alias in entry["aliases"]]
            need(len(names)==len(set(names)) and not set(names)&set(lookup),"VOCAB_CONFLICT")
            canonical[axis].add(key)
            for name in names: lookup[name]=key
        mapping[axis]=lookup
    return mapping,canonical

def verify_scope(scope,role,canonical):
    y,t,u,v=scope
    period(y)
    need(atom(t) in canonical["territorio"] and atom(v) in canonical["variavel"],"SOURCE_UNKNOWN_ATOM")
    if role=="capacity":
        need(type(u) is str and u.endswith("/unit"),"SOURCE_CAPACITY_UNIT")
        u=u[:-5]
    need(atom(u) in canonical["unidade"],"SOURCE_UNKNOWN_ATOM")

def run(bundle_raw, vocabulary_raw,*,trusted_bundle_sha256,trusted_vocabulary_sha256,
        trusted_domain,trusted_revision):
    rawhash=digest(bundle_raw) if type(bundle_raw) is bytes else None
    vocabhash=digest(vocabulary_raw) if type(vocabulary_raw) is bytes else None
    try:
        verify()
        aliases,atoms=vocabulary(vocabulary_raw,trusted_sha256=trusted_vocabulary_sha256,
                                 trusted_domain=trusted_domain,trusted_revision=trusted_revision)
        target,capacity_unit,claims,records=v2._bundle(bundle_raw,trusted_bundle_sha256)
        verify_scope(target,"quantity",atoms)
        for record in records.values(): verify_scope(record.scope,record.role,atoms)
        quantity=v5.active_exact(records,"quantity",target)
        capacity_scope=(target[0],target[1],capacity_unit,target[3])
        capacity=v5.active_exact(records,"capacity",capacity_scope)
        rows=[];seen=set(); resolutions=[]
        for claim_id,prose in claims:
            axis,span,literal=v4.rule_parse(prose)
            need(axis not in seen,"CLAIM_AXIS_DUPLICATE");seen.add(axis)
            if axis=="periodo":
                canonical_literal=period(literal)
            else:
                key=atom(literal)
                need(key in aliases[axis],"CLAIM_UNKNOWN_ATOM")
                canonical_literal=aliases[axis][key]
            rows.append(dict(id=claim_id,axis=axis,literal=canonical_literal,quote=span,
                             evidence_id=quantity.id))
            resolutions.append(dict(id=claim_id,axis=axis,extracted_atom=literal,
                                    canonical_atom=canonical_literal))
        need(seen==set(v2.AXES),"CLAIM_AXIS_SET")
        plan=v5.canonical(dict(schema="d3-hybrid-plan-v2",bundle_sha256=trusted_bundle_sha256,
            claims=rows,operation=dict(name="ceil_coverage",quantity_id=quantity.id,
                                       capacity_id=capacity.id)))
        out=v2.run(bundle_raw,plan,bundle_sha256=trusted_bundle_sha256)
        need(out["status"]=="DEV_TYPED_EXECUTION_ONLY","V2_"+out.get("reason","STOP"))
        out.update(status="RULE_BASED_CLOSED_DOMAIN_ONLY",raw_input_sha256=rawhash,
                   vocabulary_sha256=vocabhash,vocabulary_domain=trusted_domain,
                   vocabulary_revision=trusted_revision,atomic_resolutions=resolutions,
                   typed_rule_plan_sha256=digest(plan),rule_code_sha256=PINS["span_d3_dev.py"],
                   strict_validator_sha256=PINS["hybrid_d3_dev.py"],model_calls=0,provider_calls=0,
                   rule_based_quality_only=True,model_only_semantic_merit_proven=False,
                   semantic_learning_proven=False,operational_go=False,global_homologation=False)
        return out
    except (ValueError,v2.Refused,v3.Refused) as e:
        return dict(status="ABSTAIN_CLOSED_DOMAIN_ONLY",reason=str(e),raw_input_sha256=rawhash,
                    vocabulary_sha256=vocabhash,model_calls=0,provider_calls=0,
                    rule_based_quality_only=True,semantic_learning_proven=False,
                    model_only_semantic_merit_proven=False,operational_go=False,
                    global_homologation=False)
