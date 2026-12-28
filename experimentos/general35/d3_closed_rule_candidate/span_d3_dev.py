"""D3 DEV03 candidate: literal-span extraction + independent controlled parser.

Model output is measured separately. The rule parser is deliberately limited
to explicitly supported public Portuguese sentence forms. It is not a general
language interpreter and never repairs a wrong model span. No oracle, external
data, signing, provider or live agent execution.
"""
import json
import re
import unicodedata
from pathlib import Path
import separated_d3_dev as v3
import hybrid_d3_dev as v2

AXES = v3.AXES
Refused = v3.Refused
need, digest, pin, canonical, parse, fields = (
    v3.need, v3.digest, v3.pin, v3.canonical, v3.parse, v3.fields)
V3_PIN = "416a8e69ae63b34642468eeaaa159ef2d779d36dea30fc11c4635288666bd25c"

# Exact full-sentence forms: this is a transparent rule baseline, not source
# facts or an answer key. Unknown wording is refused. The captured span is
# never silently replaced when the observed model selects a different span.
PATTERNS = {
    "variavel": ("A variável descreve ", "O indicador mede "),
    "unidade": ("A unidade contada é ", "A unidade de medida é "),
    "territorio": ("O território é ", "O local é ", "A área considerada é "),
    "periodo": ("O período é o ", "A contagem corresponde ao "),
}
ORDINALS = {"primeiro":1,"segundo":2,"terceiro":3,"quarto":4}
# Disjunction/coordinated or qualified claims lie outside this DEV grammar.
AMBIGUOUS = frozenset(("e","ou","nao","talvez","aproximadamente","possivelmente",
                       "exceto","inclusive","entre","ate","desde","mas","alem"))


def normalize(axis, span):
    need(axis in AXES, "AXIS_UNKNOWN")
    v3.text(span,maximum=200)
    if axis=="periodo":
        m=re.fullmatch(r"(primeiro|segundo|terceiro|quarto) trimestre de ([1-9][0-9]{3})",span)
        need(m is not None,"UNSUPPORTED_PERIOD")
        return f"{m[2]}-Q{ORDINALS[m[1]]}"
    # Disallow punctuation or special symbols; no arbitrary transliteration,
    # mapping through a fact lookup, or inference of missing words.
    need(all(ch.isalpha() or ch in "0123456789 -" for ch in span),"UNSUPPORTED_SPAN_CHARS")
    ascii_text="".join(ch for ch in unicodedata.normalize("NFKD",span)
                       if not unicodedata.combining(ch)).lower()
    need(re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+)*",ascii_text) is not None,
         "UNSUPPORTED_SPAN_STRUCTURE")
    need(not (set(re.split("[- ]",ascii_text)) & AMBIGUOUS),"AMBIGUOUS_SPAN")
    slug=ascii_text.replace(" ","-")
    return v3.token(slug)


def rule_parse(prose):
    v3.text(prose)
    matched=[]
    for axis,prefixes in PATTERNS.items():
        for pre in prefixes:
            if prose.startswith(pre) and prose.endswith("."):
                span=prose[len(pre):-1]
                # Full exact captured span and unique occurrence; unknown
                # qualification, repeated literal or punctuation refuses.
                if span and prose.count(span)==1:
                    matched.append((axis,span,normalize(axis,span)))
    need(len(matched)==1,"UNSUPPORTED_OR_AMBIGUOUS_FORM")
    return matched[0]


def a_prompt(claims_raw, claims_sha):
    v3.claim_packet(claims_raw,claims_sha)
    prompt=(
        "Etapa A: leia somente as quatro afirmações fictícias. Não recebe a fonte. "
        "Selecione id e axis (exatamente periodo, territorio, unidade ou variavel). "
        "Para span, copie o trecho literal COMPLETO e CONTÍGUO do valor afirmado, "
        "sem o prefixo da frase nem a pontuação final. Copie todas as palavras constitutivas do valor. "
        "Não traduza, não normalize, não abrevie e não decida se é verdadeiro. "
        "Mantenha a ordem dos IDs. A saída é apenas JSON.\nAfirmações: "+
        claims_raw.decode("utf-8")+"\nUse schema d3-span-a-v4, claim_packet_sha256 "+
        claims_sha+" e claims (quatro objetos de id,axis,span). "
        "Se não conseguir, schema d3-span-abstain-v4, claim_packet_sha256 igual e reason ambiguous.\n")
    return prompt.encode("utf-8")


def check_a(claims_raw, claims_sha, actual_a_prompt, a_prompt_sha, raw_a,a_raw_sha):
    expected=v3.claim_packet(claims_raw,claims_sha)
    pin(actual_a_prompt,a_prompt_sha,"A_PROMPT_PIN")
    need(actual_a_prompt==a_prompt(claims_raw,claims_sha),"A_PROMPT_DRIFT")
    a,frame=v3.unframe(raw_a,a_raw_sha)
    if a.get("schema")=="d3-span-abstain-v4":
        fields(a,("schema","claim_packet_sha256","reason"))
        need(a["claim_packet_sha256"]==claims_sha and a["reason"] in
             ("ambiguous","missing","unsupported"),"A_ABSTAIN_BINDING")
        raise Refused("A_MODEL_ABSTAIN")
    fields(a,("schema","claim_packet_sha256","claims"))
    need(a["schema"]=="d3-span-a-v4" and a["claim_packet_sha256"]==claims_sha and
         type(a["claims"]) is list and len(a["claims"])==4,"A_BINDING")
    rows=[]; seen=set()
    for observed,(expected_id,prose) in zip(a["claims"],expected):
        fields(observed,("id","axis","span"))
        need(v3.token(observed["id"])==expected_id,"A_CLAIM_ORDER_ID")
        axis=v3.token(observed["axis"]); span=v3.text(observed["span"],maximum=200)
        need(axis in AXES and axis not in seen,"A_AXIS_UNKNOWN_OR_DUP")
        seen.add(axis)
        rule_axis,rule_span,literal=rule_parse(prose)
        need(axis==rule_axis,"A_RULE_AXIS_DISAGREEMENT")
        need(span==rule_span and prose.count(span)==1,"A_RULE_FULL_SPAN_DISAGREEMENT")
        rows.append({"id":expected_id,"axis":axis,"quote":span,"literal":literal})
    projection={"schema":"d3-span-projection-v4","claim_packet_sha256":claims_sha,"claims":rows}
    return projection,frame


def b_prompt(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha,
             bundle_raw,bundle_sha):
    projection,fr=check_a(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha)
    v3._source(bundle_raw,bundle_sha,claims_raw,claims_sha)
    pd=digest(canonical(projection))
    prompt=("Etapa B: selecione evidência para as extrações congeladas. "
            "Não altere, nem forneça id/eixo/literal/quote fora de selections(id,evidence_id). "
            "Use apenas a quantidade ativa em escopo compatível. Escolha quantity_id e capacity_id "
            "compatíveis para ceil_coverage. Não calcule. Apenas JSON.\n"
            "Extrações: "+canonical(projection).decode("utf-8")+"\nFonte: "+
            bundle_raw.decode("utf-8")+"\nUse schema d3-span-b-v4; claim_packet_sha256 "+
            claims_sha+"; bundle_sha256 "+bundle_sha+"; a_raw_sha256 "+fr["raw_sha256"]+
            "; a_json_sha256 "+fr["json_sha256"]+"; a_projection_sha256 "+pd+
            "; selections (quatro objetos id,evidence_id em ordem); operation {name,quantity_id,capacity_id}. "
            "Se impossível use schema d3-span-b-abstain-v4, os mesmos cinco hashes e reason ambiguous.\n")
    return prompt.encode("utf-8")


def evaluate(*,claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha,
             bundle_raw,bundle_sha,actual_b_prompt,b_prompt_sha,raw_b,b_raw_sha):
    need(digest(Path(v3.__file__).read_bytes())==V3_PIN and
         digest(Path(v2.__file__).read_bytes())==v3.V2_PIN,"REUSED_CODE_PIN_DRIFT")
    a,af=check_a(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,a_raw_sha)
    pd=digest(canonical(a))
    pin(actual_b_prompt,b_prompt_sha,"B_PROMPT_PIN")
    need(actual_b_prompt==b_prompt(claims_raw,claims_sha,actual_a_prompt,a_prompt_sha,raw_a,
                                  a_raw_sha,bundle_raw,bundle_sha),"B_PROMPT_DRIFT")
    b,bf=v3.unframe(raw_b,b_raw_sha)
    common=("schema","claim_packet_sha256","bundle_sha256","a_raw_sha256",
            "a_json_sha256","a_projection_sha256")
    if b.get("schema")=="d3-span-b-abstain-v4":
        fields(b,(*common,"reason")); v3._binding(b,claims_sha,bundle_sha,af)
        need(b["a_projection_sha256"]==pd and b["reason"] in
             ("ambiguous","missing","conflict","unsupported"),"B_ABSTAIN_BINDING")
        raise Refused("B_MODEL_ABSTAIN")
    fields(b,(*common,"selections","operation"))
    need(b["schema"]=="d3-span-b-v4","B_SCHEMA");v3._binding(b,claims_sha,bundle_sha,af)
    need(b["a_projection_sha256"]==pd,"B_PROJECTION_PIN")
    need(type(b["selections"]) is list and len(b["selections"])==4,"B_SELECTION_COUNT")
    merged=[]
    for ca,cb in zip(a["claims"],b["selections"]):
        fields(cb,("id","evidence_id")); need(cb["id"]==ca["id"],"B_SELECTION_ID")
        merged.append({**ca,"evidence_id":v3.token(cb["evidence_id"])})
    plan=canonical({"schema":"d3-hybrid-plan-v2","bundle_sha256":bundle_sha,
                   "claims":merged,"operation":b["operation"]})
    out=v2.run(bundle_raw,plan,bundle_sha256=bundle_sha)
    need(out["status"]=="DEV_TYPED_EXECUTION_ONLY","V2_"+out.get("reason","STOP"))
    out.update(status="DEV_RULE_GROUNDED_EXECUTION_ONLY",claim_packet_sha256=claims_sha,
               a_prompt_sha256=a_prompt_sha,b_prompt_sha256=b_prompt_sha,
               a_capture=af,b_capture=bf,a_projection_sha256=pd,
               merged_plan_sha256=digest(plan),rule_based_quality_only=True,
               model_only_semantic_merit_proven=False)
    return out
