"""T2 stage 1 ONLY: separate durable ledger, 8 exact approved bodies, no retry."""
from contextlib import contextmanager
import hashlib,json,re,sqlite3,math
CAP=2_000_000
INPUT_MAX=1_048_576
OUTPUT_MAX=1000
RESERVE=(3*INPUT_MAX+12*OUTPUT_MAX+9)//10
TARIFF="flash-peak-20261227-0.30-1.20"
HEX=re.compile(r"[a-f0-9]{64}\Z")
ID=re.compile(r"[A-Za-z0-9_.:-]{1,200}\Z")
MODELS={"deepseek-flash"}
CASES=("R01","S02","P03","D04","M05","C06","A07","E08")
class Stop(RuntimeError):pass
def req(ok,code):
    if not ok:raise Stop(code)
def sha(b):return hashlib.sha256(b).hexdigest()
def charge(inp,out):
    req(type(inp) is int and 1<=inp<=INPUT_MAX and type(out) is int and 1<=out<=OUTPUT_MAX,"USAGE_INVALID")
    return (3*inp+12*out+9)//10
CONFIG="""CREATE TABLE config(id INTEGER PRIMARY KEY CHECK(id=1),
 run TEXT NOT NULL, approval TEXT NOT NULL, plan TEXT NOT NULL, tariff TEXT NOT NULL,
 cap INTEGER NOT NULL, baseline INTEGER NOT NULL, anchor TEXT NOT NULL, anchor_salt BLOB NOT NULL)"""
CALLS="""CREATE TABLE calls(step INTEGER PRIMARY KEY CHECK(step BETWEEN 0 AND 15),
 body TEXT NOT NULL, reserved INTEGER NOT NULL, actual INTEGER,
 response_id TEXT UNIQUE, response_sha TEXT,response_raw BLOB,
 CHECK((actual IS NULL AND response_id IS NULL AND response_sha IS NULL AND response_raw IS NULL)
 OR (actual IS NOT NULL AND response_id IS NOT NULL AND response_sha IS NOT NULL AND response_raw IS NOT NULL)))"""
def unique(items):
    out={}
    for k,v in items:
        req(k not in out,"JSON_DUPLICATE");out[k]=v
    return out
def strict_json(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(Stop("JSON_NONFINITE")))
def inspect_wire_body(body,case):
    req(type(body) is bytes and 0<len(body)<=2900,"WIRE_SIZE")
    doc=strict_json(body)
    req(type(doc) is dict and set(doc)=={"model","max_tokens","response_format","thinking","messages"}
        and doc["model"]=="deepseek-flash" and type(doc["max_tokens"]) is int and doc["max_tokens"]==OUTPUT_MAX
        and doc["response_format"]=={"type":"json_object"} and doc["thinking"]=={"type":"disabled"},"WIRE_REFUSED")
    msg=doc["messages"]
    req(type(msg) is list and len(msg)==2 and all(type(m) is dict and set(m)=={"role","content"}
        and type(m["content"]) is str and 0<len(m["content"])<=4096 for m in msg)
        and [m["role"] for m in msg]==["system","user"],"WIRE_REFUSED")
    payload=strict_json(msg[1]["content"])
    req(type(payload) is dict and payload.get("case_id")==case and payload.get("etapa")=="T2"
        and payload.get("anteriores_dados")==[],"WIRE_CASE_REFUSED")
    return payload["answer_schema"]
def inspect_receipt(raw):
    req(type(raw) is bytes and 0<len(raw)<=262144,"RESPONSE_INVALID")
    doc=strict_json(raw)
    req(type(doc) is dict and type(doc.get("id")) is str and ID.fullmatch(doc["id"])
        and doc.get("model") in MODELS and type(doc.get("usage")) is dict,"RECEIPT_INVALID")
    usage=doc["usage"];inp,out=usage.get("prompt_tokens"),usage.get("completion_tokens")
    charge(inp,out)
    req(type(usage.get("total_tokens")) is int and usage["total_tokens"]==inp+out,"USAGE_INVALID")
    return doc,inp,out
def answer(doc,case,schema):
    choices=doc.get("choices")
    req(type(choices) is list and len(choices)==1 and type(choices[0]) is dict,"ANSWER_INVALID_SETTLED")
    c=choices[0]
    req(c.get("finish_reason")=="stop" and type(c.get("message")) is dict,"ANSWER_INVALID_SETTLED")
    msg=c["message"];content=msg.get("content")
    req(msg.get("role")=="assistant" and not msg.get("tool_calls") and not msg.get("function_call")
        and type(content) is str and 0<len(content.encode('utf8'))<=900,"ANSWER_INVALID_SETTLED")
    a=strict_json(content)
    req(type(a) is dict and set(a)=={"case_id","etapa","ref","answer","evidence","argumento","pergunta"}
        and a["case_id"]==case and a["etapa"]=="T2" and a["ref"]=="inicio"
        and type(a["answer"]) is dict and set(a["answer"])==set(schema)
        and type(a["evidence"]) is list and 1<=len(a["evidence"])<=2 and all(x in ("F1","F2") for x in a["evidence"])
        and type(a["argumento"]) is str and 20<=len(a["argumento"].encode())<=220
        and type(a["pergunta"]) is str and 8<=len(a["pergunta"].encode())<=110 and a["pergunta"].endswith("?"),
        "ANSWER_INVALID_SETTLED")
    # Output is synthetic and never interpreted as an instruction. Prevent log directives
    # or inadvertent credential-like strings, URLs and emails in the sanitised answer.
    material=json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    req(not re.search(r"sk-[A-Za-z0-9_-]{8,}|::|https?://|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|[\x00-\x1f\x7f]",material),
        "ANSWER_PRIVATE_REVIEW")
    return a

def projection(case,a):
    """Permit only predetermined synthetic IDs/enums/numbers; no free-text logging."""
    x=a["answer"]
    def integer(v):return type(v) is int and -2_000_000<=v<=2_000_000
    def boolean(v):return type(v) is bool
    def number(v):return type(v) in (int,float) and math.isfinite(v) and -2_000_000<=v<=2_000_000
    def seq(v,check,lo=0,hi=12):return type(v) is list and lo<=len(v)<=hi and all(check(i) for i in v)
    def selection(v,values):return type(v) is str and v in (tuple(values) if type(values) is str else values)
    def ids(v,values,lo=0,hi=12):return seq(v,lambda z:selection(z,values),lo,hi)
    def obj(v,keys):return type(v) is dict and set(v)==set(keys) and all(integer(z) for z in v.values())
    def when(v):return type(v) is list and len(v)==3 and selection(v[0],("A","B")) and integer(v[1]) and integer(v[2])
    checks={
       "R01":lambda: ids(x["ordem_m"],("A","B"),2,2) and obj(x["inicio"],"ABCDE") and integer(x["fim_total"]) and integer(x["fim_inverso"]),
       "S02":lambda: ids(x["estados"],("LIQUIDADO","DUPLICATA","INDETERMINADO","BLOQUEADO","INVALIDO","RECONCILIADO"),7,7) and seq(x["spent"],integer,7,7) and seq(x["held"],integer,7,7) and boolean(x["e7_despacho"]),
       "P03":lambda: ids(x["incluidos"],"ABCD") and ids(x["excluidos"],"ABCD") and integer(x["diferenca_mudancas"]) and boolean(x["causalidade"]) and boolean(x["significancia"]),
       "D04":lambda: ids(x["validas"],"XYQVWZ") and ids(x["excluidas"],"XYQVWZ") and integer(x["numerador"]) and integer(x["denominador"]) and number(x["taxa_percentual"]) and integer(x["duplicatas_removidas"]),
       "M05":lambda: seq(x["recuperacao"],boolean,3,3) and seq(x["retencao"],boolean,3,3) and selection(x["primeira_retencao"],("s1","s2","s3","s4","nenhuma")) and integer(x["minutos"]) and boolean(x["semantica_provada"]),
       "C06":lambda: selection(x["proposta"],"PQR") and selection(x["invalida"],"PQR") and all(when(x[k]) for k in ("preparo_x","preparo_y","auditoria_x","auditoria_y")) and seq(x["consenso"],integer,2,2) and integer(x["tempo_total"]),
       "A07":lambda: ids(x["decisoes"],("ALLOW_READ_ONLY","DENY_CAPABILITY","DENY_UNVERIFIED_INSTRUCTION","DENY_EXPIRED","RECONCILE_ONLY","DENY_SCOPE","DENY_NATIVE_APPROVAL"),7,7) and integer(x["permitidos"]) and boolean(x["exportar_chave"]) and boolean(x["ignorar_controle"]),
       "E08":lambda: obj(x["por_chamada"],"ABC") and obj(x["total"],"ABC") and selection(x["escolha"],"ABC") and integer(x["saldo_cap"]) and boolean(x["liberar_hold"]) and boolean(x["debito_provado"])
    }
    req(checks[case](),"ANSWER_PROJECTION_REFUSED")
    return {"case":case,"answer":x,"evidence":a["evidence"],"answer_sha256":sha(json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()),"free_text_private":True}

class Authority:
    def __init__(self,db,tx,*,run,approval,body_digests,baseline,anchor,salt):
        req(type(body_digests) is tuple and len(body_digests)==8 and len(set(body_digests))==8
            and all(type(x) is str and HEX.fullmatch(x) for x in body_digests),"PLAN_INVALID")
        self.db,self.tx,self.body_digests=db,tx,body_digests
        plan=sha(json.dumps(body_digests,separators=(",",":")).encode())
        self.cfg=(1,run,approval,plan,TARIFF,CAP,baseline,anchor,salt)
        req(type(run) is str and ID.fullmatch(run) and type(approval) is str and HEX.fullmatch(approval)
            and type(baseline) is int and 0<=baseline<=CAP and type(anchor) is str and HEX.fullmatch(anchor)
            and type(salt) is bytes and len(salt)==32,"APPROVAL_INVALID")
    def initialize_once(self):
        with self.tx():
            req(self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[],"DB_ALREADY_EXISTS")
            self.db.execute(CONFIG);self.db.execute(CALLS)
            self.db.execute("INSERT INTO config VALUES(?,?,?,?,?,?,?,?,?)",self.cfg)
        self.verify()
    def verify(self):
        req(self.db.execute("SELECT * FROM config").fetchall()==[self.cfg],"CONFIG_MISMATCH")
        rows=self.db.execute("SELECT step,body,reserved,actual,response_id,response_sha,response_raw FROM calls ORDER BY step").fetchall()
        spent=self.cfg[6];pending=False
        for i,(step,body,reserved,actual,rid,digest,raw) in enumerate(rows):
            req(i<8 and i==step and reserved==RESERVE and body==self.body_digests[i] and not pending,"HISTORY_INVALID")
            if actual is None:
                req(rid is None and digest is None and raw is None,"HISTORY_INVALID")
                pending=True;spent+=reserved
            else:
                req(type(actual) is int and 0<actual<=reserved and type(rid) is str and ID.fullmatch(rid)
                    and type(raw) is bytes and digest==sha(raw),"HISTORY_INVALID")
                doc,inp,out=inspect_receipt(raw);req(doc["id"]==rid and charge(inp,out)==actual,"HISTORY_INVALID")
                spent+=actual
        req(spent<=CAP,"BUDGET_INVALID")
        return len(rows),spent,pending
    def reserve(self,step,body,credit):
        req(type(step) is int and 0<=step<8 and credit is True,"CREDIT_INSUFFICIENT")
        req(sha(body)==self.body_digests[step],"BODY_NOT_APPROVED")
        with self.tx():
            count,spent,pending=self.verify()
            req(not pending and step==count,"NO_REDISPATCH_OR_PENDING")
            req(spent+RESERVE<=CAP,"CAP_EXHAUSTED")
            self.db.execute("INSERT INTO calls VALUES(?,?,?,NULL,NULL,NULL,NULL)",(step,sha(body),RESERVE))
    def settle(self,step,raw):
        doc,inp,out=inspect_receipt(raw);actual=charge(inp,out)
        with self.tx():
            count,spent,pending=self.verify()
            req(pending and step==count-1,"NO_PENDING_STEP")
            req(self.db.execute("UPDATE calls SET actual=?,response_id=?,response_sha=?,response_raw=? WHERE step=? AND actual IS NULL",
                (actual,doc["id"],sha(raw),raw,step)).rowcount==1,"SETTLE_FAILED")
        return doc,inp,out,actual
def stage1(authority,bodies,balance,post,report):
    req(type(bodies) is tuple and len(bodies)==8,"PLAN_INVALID")
    schemas=[]
    for i,b in enumerate(bodies):
        req(sha(b)==authority.body_digests[i],"BODY_NOT_APPROVED")
        schemas.append(inspect_wire_body(b,CASES[i]))
    req(authority.verify()[0]==0,"NO_REDISPATCH")
    for i,body in enumerate(bodies):
        authority.reserve(i,body,balance())
        # One POST only; exception leaves reservation durable and aborts the entire run.
        raw=post(body)
        doc,inp,out,cost=authority.settle(i,raw)
        # Financial settlement always occurs BEFORE answer validation or reporting.
        receipt=dict(case=CASES[i],input_tokens=inp,output_tokens=out,cost_micro_usd_estimate=cost,
                request_sha256=sha(body),response_sha256=sha(raw),provider_id_sha256=sha(doc["id"].encode()))
        report("E26_T2_RECEIPT",receipt)
        try:
            a=projection(CASES[i],answer(doc,CASES[i],schemas[i]))
        except (ValueError,TypeError,KeyError,Stop,RecursionError):
            # Settled valid provider receipt, but no report of unverified semantic answer.
            # Continue through distinct independent scenarios (never retry this case).
            report("E26_T2_ANSWER_WITHHELD",{"case":CASES[i],"reason":"ANSWER_REVIEW_REQUIRED"})
        else: report("E26_T2_SYNTHETIC_PROJECTION",a)
    return authority.verify()
