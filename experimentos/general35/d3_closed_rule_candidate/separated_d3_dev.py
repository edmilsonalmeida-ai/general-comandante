"""Isolated D3 DEV v3: independent extraction and evidence selection.

The trusted caller must independently observe and pin actual prompts and raw
model captures. This tool checks those pins, not runtime identity or provenance
authenticity. Model semantic fidelity still requires independent blind grading.
"""
import hashlib
import json
from pathlib import Path
import hybrid_d3_dev as v2

AXES = v2.AXES
TRAILER = b" [end of text]\n\n\n"
MAX_RAW = 8192
V2_PIN = "1204205e1eeb2c2f39b5cbb7fe42ab1061f7439cbb56a9bd6664d3780493a501"

class Refused(ValueError):
    pass

def need(ok, code):
    if not ok:
        raise Refused(code)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def pin(raw, expected, code):
    need(type(raw) is bytes and type(expected) is str and digest(raw) == expected, code)

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",",":"),
                      allow_nan=False).encode("utf-8")

def fields(obj, keys):
    need(type(obj) is dict and set(obj)==set(keys), "FIELDS")

def parse(raw, cap=MAX_RAW):
    try:
        return v2._parse(raw, cap)
    except v2.Refused as e:
        raise Refused(str(e)) from None

def token(v):
    try:
        return v2._token(v)
    except v2.Refused as e:
        raise Refused(str(e)) from None

def text(v, maximum=400):
    try:
        return v2._text(v, maximum=maximum)
    except v2.Refused as e:
        raise Refused(str(e)) from None

def unframe(raw, expected_raw_sha):
    """Read-only parse boundary: exact optional terminal marker, no other repair."""
    need(type(raw) is bytes and 0 < len(raw) <= MAX_RAW, "RAW_LIMIT")
    pin(raw, expected_raw_sha, "RAW_PIN")
    count = raw.count(TRAILER)
    if count:
        need(count == 1 and raw.endswith(TRAILER), "TRAILER_POSITION_OR_DUP")
        body = raw[:-len(TRAILER)]
    else:
        body = raw
    obj = parse(body)
    need(type(obj) is dict, "ROOT_OBJECT")
    return obj, {"raw_sha256": digest(raw), "json_sha256": digest(body),
                 "known_trailer_removed": bool(count)}

def claim_packet(raw, expected):
    pin(raw, expected, "CLAIM_PACKET_PIN")
    q = parse(raw, 8192)
    fields(q, ("schema","claims"))
    need(q["schema"]=="d3-claims-v3" and type(q["claims"]) is list and
         len(q["claims"])==4, "CLAIM_PACKET_SCHEMA")
    out=[]
    for c in q["claims"]:
        fields(c, ("id","text"))
        out.append((token(c["id"]),text(c["text"])))
    need(len({x for x,_ in out})==len({v for _,v in out})==4,"CLAIM_DUP")
    return tuple(out)

def a_prompt(claims_raw, claims_sha):
    claim_packet(claims_raw, claims_sha)
    prompt = (
        "Etapa A: extraia os significados literais de quatro afirmações fictícias. "
        "Você não recebe a fonte de evidências nesta etapa. Não invente dados e não decida se são verdadeiras. "
        "Mantenha os IDs e a ordem. Para cada afirmação extraia axis (periodo, territorio, unidade ou variavel), "
        "literal afirmado normalizado em token ASCII (minúsculas, hífen, sem acento, ou AAAA-QN para trimestre) "
        "e quote, um trecho exato daquela afirmação que sustenta a extração. Não altere literal com suposições.\n"
        "Afirmações: "+claims_raw.decode("utf-8")+"\n"
        "Responda somente JSON com schema d3-a-v3, claim_packet_sha256 "+claims_sha+
        ' e claims (quatro objetos na mesma ordem; chaves id,axis,literal,quote). '
        'Se impossível use schema d3-a-abstain-v3, claim_packet_sha256 igual e reason ambiguous.\n')
    return prompt.encode("utf-8")

def check_a(claims_raw, claims_sha, actual_a_prompt, a_prompt_sha, raw_a, a_raw_sha):
    expected = claim_packet(claims_raw, claims_sha)
    pin(actual_a_prompt, a_prompt_sha, "A_PROMPT_PIN")
    need(actual_a_prompt==a_prompt(claims_raw,claims_sha), "A_PROMPT_DRIFT")
    a, frame=unframe(raw_a,a_raw_sha)
    if a.get("schema")=="d3-a-abstain-v3":
        fields(a,("schema","claim_packet_sha256","reason"))
        need(a["claim_packet_sha256"]==claims_sha and
             a["reason"] in ("ambiguous","missing","unsupported"), "A_ABSTAIN_BINDING")
        raise Refused("A_MODEL_ABSTAIN")
    fields(a,("schema","claim_packet_sha256","claims"))
    need(a["schema"]=="d3-a-v3" and a["claim_packet_sha256"]==claims_sha and
         type(a["claims"]) is list and len(a["claims"])==4,"A_BINDING")
    seen=set()
    for c,(expected_id,prose) in zip(a["claims"], expected):
        fields(c,("id","axis","literal","quote"))
        need(token(c["id"])==expected_id,"A_CLAIM_ORDER_ID")
        axis=token(c["axis"])
        need(axis in AXES and axis not in seen,"A_AXIS_UNKNOWN_OR_DUP")
        seen.add(axis); token(c["literal"])
        quote=text(c["quote"],maximum=200)
        need(quote in prose,"A_QUOTE_NOT_IN_CLAIM")
    return a, frame

def _source(bundle_raw, bundle_sha, claims_raw, claims_sha):
    # v2 packet does not encode answers; compare trust anchors and exact prose.
    try:
        v2._bundle(bundle_raw,bundle_sha)
    except v2.Refused as e:
        raise Refused(str(e)) from None
    b = parse(bundle_raw,32768)
    q = claim_packet(claims_raw,claims_sha)
    need(tuple((c["id"],c["text"]) for c in b["claims"]) == q,"CLAIM_SOURCE_DRIFT")
    return b

def b_prompt(claims_raw, claims_sha, actual_a_prompt, a_prompt_sha, raw_a, a_raw_sha,
            bundle_raw,bundle_sha):
    a,fr=check_a(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha)
    _source(bundle_raw,bundle_sha,claims_raw,claims_sha)
    prompt = (
        "Etapa B: selecione evidências para extrações já congeladas da etapa A. "
        "Não altere id, eixo, literal ou quote: somente atribua evidence_id a cada id, "
        "na ordem da etapa A, usando a quantidade ativa cujo escopo é compatível. "
        "Selecione quantity_id e capacity_id para operação ceil_coverage; não calcule valores. "
        "Apenas JSON, nenhuma explicação.\n"
        "Extrações congeladas: "+canonical(a).decode("utf-8")+"\n"
        "Fonte: "+bundle_raw.decode("utf-8")+"\n"
        "Use schema d3-b-v3; claim_packet_sha256 "+claims_sha+
        "; bundle_sha256 "+bundle_sha+"; a_raw_sha256 "+fr["raw_sha256"]+
        "; a_json_sha256 "+fr["json_sha256"]+
        "; selections (quatro objetos {id,evidence_id} na ordem A); "
        "operation {name,quantity_id,capacity_id}. "
        "Se impossível use schema d3-b-abstain-v3, os mesmos quatro hashes e reason ambiguous.\n")
    return prompt.encode("utf-8")

def _binding(b, claims_sha,bundle_sha,af):
    need(b["claim_packet_sha256"]==claims_sha and b["bundle_sha256"]==bundle_sha and
         b["a_raw_sha256"]==af["raw_sha256"] and
         b["a_json_sha256"]==af["json_sha256"],"B_BINDING")

def evaluate(*, claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha,
             bundle_raw,bundle_sha,actual_b_prompt,b_prompt_sha,raw_b,b_raw_sha):
    a,af=check_a(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha)
    pin(actual_b_prompt,b_prompt_sha,"B_PROMPT_PIN")
    expected_bp=b_prompt(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,
                         a_raw_sha,bundle_raw,bundle_sha)
    need(actual_b_prompt==expected_bp,"B_PROMPT_DRIFT")
    b,bf=unframe(raw_b,b_raw_sha)
    common=("schema","claim_packet_sha256","bundle_sha256","a_raw_sha256","a_json_sha256")
    if b.get("schema")=="d3-b-abstain-v3":
        fields(b,(*common,"reason")); _binding(b,claims_sha,bundle_sha,af)
        need(b["reason"] in ("ambiguous","missing","conflict","unsupported"),"B_ABSTAIN_REASON")
        raise Refused("B_MODEL_ABSTAIN")
    fields(b,(*common,"selections","operation"))
    need(b["schema"]=="d3-b-v3","B_SCHEMA");_binding(b,claims_sha,bundle_sha,af)
    need(type(b["selections"]) is list and len(b["selections"])==4,"B_SELECTION_COUNT")
    merged=[]
    for ca,cb in zip(a["claims"],b["selections"]):
        fields(cb, ("id","evidence_id"))
        need(cb["id"]==ca["id"],"B_SELECTION_ID")
        merged.append({**ca,"evidence_id":token(cb["evidence_id"])})
    v2_plan=canonical({"schema":"d3-hybrid-plan-v2","bundle_sha256":bundle_sha,
                       "claims":merged,"operation":b["operation"]})
    need(digest(Path(v2.__file__).read_bytes())==V2_PIN,"V2_PIN_DRIFT")
    out=v2.run(bundle_raw,v2_plan,bundle_sha256=bundle_sha)
    need(out["status"]=="DEV_TYPED_EXECUTION_ONLY","V2_"+out.get("reason","STOP"))
    out.update(status="DEV_SEPARATED_EXECUTION_ONLY",claim_packet_sha256=claims_sha,
               a_prompt_sha256=a_prompt_sha,b_prompt_sha256=b_prompt_sha,
               a_capture=af,b_capture=bf,merged_plan_sha256=digest(v2_plan))
    return out
