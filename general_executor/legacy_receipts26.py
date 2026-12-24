"""Pure LAB validation of supplied legacy GENERAL receipt snapshots. No I/O, provider or live gate."""
import json, re
M = "GENERAL-ENG-001:manual-deepseek-codex25c1:v1"
L = "GENERAL-ENG-001:l4-chatgpt-deepseek-v1"
HEX = re.compile(r"[a-f0-9]{64}\Z")
IDENT = re.compile(r"[a-zA-Z0-9_.:-]{1,200}\Z")
MODELS = {"deepseek-flash","DeepSeek-V4.1-Flash-1017"}
MANUAL_FIELDS = {"mission","request_sha256","provider_id","model","input_tokens","output_tokens","cost_micro_usd","synthetic_reply_verified","followup_question"}
L4_FIELDS = {"id","model","answer","input_tokens","output_tokens","cost_micro_usd","etapa","transport","prompt_sha256"}
def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate")
        result[k]=v
    return result
def read(raw):
    if type(raw) != str or len(raw)>1048576: raise ValueError("size")
    return json.loads(raw, object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constant")))
def okstr(v,pat): return type(v) is str and bool(pat.fullmatch(v))
def classify(row,stage=None):
    local_id,reserved,actual,raw=row
    if type(local_id)!=str or type(actual)!=int or type(reserved)!=int or not 0<actual<=reserved<=2000000: raise ValueError("row")
    d=read(raw)
    if type(d)!=dict or type(d.get("model"))!=str or d["model"] not in MODELS: raise ValueError("model")
    if type(d.get("cost_micro_usd"))!=int or d["cost_micro_usd"]!=actual: raise ValueError("cost")
    i,o=d.get("input_tokens"),d.get("output_tokens")
    if type(i)!=int or type(o)!=int or not 1<=i<=1048576 or not 1<=o<=384 or actual!=(3*i+12*o+9)//10: raise ValueError("tariff")
    if local_id==M:
        if set(d)!=MANUAL_FIELDS or d["mission"]!=M or d["request_sha256"]!="a4f5afc257d6b7cebd1207059d6b0b4805300159e4b8f81c1c3df5218854417d" or o>128 or reserved!=(3*1048576+12*128+9)//10 or type(d["synthetic_reply_verified"])!=bool: raise ValueError("manual")
        q=d["followup_question"]
        if d["synthetic_reply_verified"]:
            if type(q)!=str or not 5<=len(q)<=240 or not q.endswith("?") or re.search(r"https?://|sk-[A-Za-z0-9]{6,}",q): raise ValueError("question")
        elif q is not None: raise ValueError("question")
        ident=d["provider_id"]
    elif local_id in (L+":1",L+":3"):
        n=int(local_id[-1]); name={1:"questionamento",3:"contestacao"}[n]
        if set(d)!=L4_FIELDS or d["etapa"]!=name or d["transport"]!="deepseek" or not okstr(d["prompt_sha256"],HEX) or reserved!=(3*1048576+12*384+9)//10: raise ValueError("l4")
        if type(stage)!=tuple or len(stage)!=6 or stage[:5]!=(L,n,d["prompt_sha256"],"deepseek","complete") or json.dumps(read(stage[5]),sort_keys=True,separators=(",",":"),ensure_ascii=True)!=json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True): raise ValueError("cross-link")
        a=d["answer"]
        if type(a)!=dict or set(a)!={"etapa","referencia_anterior","decisao","argumento","pergunta"} or any(type(v)!=str for v in a.values()) or a["etapa"]!=name or a["decisao"]!={1:"questiona",3:"contesta"}[n] or a["referencia_anterior"]!={1:"norma",3:"calculo"}[n]: raise ValueError("answer")
        arg,q=a["argumento"].strip(),a["pergunta"].strip()
        if not 20<=len(arg)<=640 or not 8<=len(q)<=240 or not q.endswith("?") or re.search(r"https?://|sk-[A-Za-z0-9_-]{10,}",arg+" "+q): raise ValueError("answer_content")
        ident=d["id"]
    else: raise ValueError("unknown")
    if not okstr(ident,IDENT): raise ValueError("identity")
    return ("deepseek",ident)

STAGE_NAMES=("norma","questionamento","calculo","contestacao","sintese")
STAGE_DECISIONS=("delimita","questiona","calcula_sem_valor","contesta","nao_demonstrado")

def validate_stage(stage):
    if type(stage)!=tuple or len(stage)!=6:
        raise ValueError("stage_shape")
    mission,n,digest,transport,state,raw=stage
    if mission!=L or type(n)!=int or not 0<=n<=4 or not okstr(digest,HEX) or state!="complete":
        raise ValueError("stage_identity")
    expected="deepseek" if n in (1,3) else "codex"
    if transport!=expected: raise ValueError("stage_transport")
    d=read(raw)
    if type(d)!=dict or set(d)!=L4_FIELDS or d["transport"]!=expected or d["etapa"]!=STAGE_NAMES[n] or d["prompt_sha256"]!=digest or not okstr(d["id"],IDENT):
        raise ValueError("stage_receipt")
    i,o=d["input_tokens"],d["output_tokens"]
    if type(i)!=int or type(o)!=int or not 1<=i<=1048576 or not 1<=o<=1048576:
        raise ValueError("stage_tokens")
    if expected=="codex":
        if d["model"]!="codex_chatgpt_login" or type(d["cost_micro_usd"])!=int or d["cost_micro_usd"]!=0:
            raise ValueError("stage_codex")
    elif type(d["model"])!=str or d["model"] not in MODELS or o>384 or type(d["cost_micro_usd"])!=int or d["cost_micro_usd"]!=(3*i+12*o+9)//10:
        raise ValueError("stage_deepseek")
    a=d["answer"]
    if type(a)!=dict or set(a)!={"etapa","referencia_anterior","decisao","argumento","pergunta"} or any(type(v)!=str for v in a.values()) or (a["etapa"],a["referencia_anterior"],a["decisao"])!=(STAGE_NAMES[n],STAGE_NAMES[n-1] if n else "inicio",STAGE_DECISIONS[n]):
        raise ValueError("stage_answer")
    arg,q=a["argumento"].strip(),a["pergunta"].strip()
    if not 20<=len(arg)<=640 or (not 8<=len(q)<=240 or not q.endswith("?") if n<4 else q.lower()!="nenhuma") or re.search(r"https?://|sk-[A-Za-z0-9_-]{10,}",arg+" "+q):
        raise ValueError("stage_content")
    if n==2 and not all(k in arg for k in ("01/05/2025","10/06/2025")):
        raise ValueError("stage_calculo")
    return d["id"]

def audit_snapshot(rows, stages):
    """Aggregate bounded in-memory rows from one external read-only snapshot.

    Unknown schemas, money inconsistencies, duplicate ids, or missing legacy
    records deny structural consistency; no output contains raw receipt data.
    Requires the five historic L4 stages, and exact links for the two paid\n    stages. No claim is made that supplied rows are complete or authentic.
    """
    report=dict(valid_settled=0,valid_holds=0,settled_micro_usd=0,
                reserved_micro_usd=0,invalid_rows=0,unclassified_receipts=0,
                duplicate_local_ids=0,duplicate_provider_ids=0,duplicate_stages=0,invalid_stages=0,duplicate_stage_receipt_ids=0,
                live_authorized=False,provider_billing_reconciled=False,
                provider_calls=0,source_authenticated=False)
    if type(rows) not in (list,tuple) or type(stages) not in (list,tuple) or len(rows)>10000 or len(stages)>10000:
        return {**report,"status":"invalid_input","internal_snapshot_consistent":False,
                "arithmetic_remaining_micro_usd":None}
    stage_index={}; stage_receipts=set()
    for stage in stages:
        try: ident=validate_stage(stage)
        except (ValueError,TypeError,RecursionError):
            report["invalid_stages"]+=1
            continue
        key=stage[:2]
        if key in stage_index: report["duplicate_stages"]+=1
        if ident in stage_receipts: report["duplicate_stage_receipt_ids"]+=1
        stage_receipts.add(ident); stage_index[key]=stage
    local_ids=set(); classified_ids=set(); provider_ids=set()
    for row in rows:
        if type(row)!=tuple or len(row)!=4:
            report["invalid_rows"]+=1
            continue
        local,reserved,actual,receipt=row
        if not okstr(local,IDENT) or type(reserved)!=int or not 0<reserved<=2000000:
            report["invalid_rows"]+=1
            continue
        if local in local_ids: report["duplicate_local_ids"]+=1
        local_ids.add(local)
        if actual is None:
            report["valid_holds"]+=1
            report["reserved_micro_usd"]+=reserved
            if receipt is not None: report["invalid_rows"]+=1
            continue
        if type(actual)!=int or not 0<=actual<=reserved:
            report["invalid_rows"]+=1
            continue
        report["settled_micro_usd"]+=actual
        report["valid_settled"]+=1
        try:
            provider=classify(row,stage_index.get((L,int(local[-1]))) if local in (L+":1",L+":3") else None)
        except (ValueError,TypeError,RecursionError):
            report["unclassified_receipts"]+=1
            continue
        if provider in provider_ids: report["duplicate_provider_ids"]+=1
        provider_ids.add(provider); classified_ids.add(local)
    exposure=report["settled_micro_usd"]+report["reserved_micro_usd"]
    missing={M,L+":1",L+":3"}-classified_ids
    missing_stages={(L,n) for n in range(5)}-stage_index.keys()
    orphan_paid_stages=sum((L,n) in stage_index and L+":"+str(n) not in classified_ids for n in (1,3))
    report.update(missing_stages=len(missing_stages),orphan_paid_stages=orphan_paid_stages)
    consistent=(not missing and not missing_stages and not any(report[k] for k in ("invalid_rows","unclassified_receipts","duplicate_local_ids","duplicate_provider_ids","duplicate_stages","invalid_stages","duplicate_stage_receipt_ids","orphan_paid_stages")) and exposure<=2000000)
    return {**report, "status":"supplied_snapshot_only","total_rows":len(rows),
            "missing_legacy_rows":len(missing),"known_exposure_micro_usd":exposure,
            "cap_exceeded":exposure>2000000,"internal_snapshot_consistent":consistent,
            "arithmetic_remaining_micro_usd":2000000-exposure if consistent else None}
