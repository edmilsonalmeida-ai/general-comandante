#!/usr/bin/env python3
"""Code-only HORUS supplement reviewer. Health data and outputs stay on private Windows disk."""
import argparse,datetime,hashlib,json,os,pathlib,subprocess,sys,urllib.request,urllib.error
ROOT=pathlib.Path(os.environ.get("LOCALAPPDATA",""))/"HORUS_ANUBS_GENERAL_PRIVADO"
DATA=ROOT/"privado"/"SUPLEMENTOS_MINIMIZADOS.json"
OUT=ROOT/"resultados_confidenciais"/"SUPERTEST_SUPLEMENTOS"
KEY=ROOT/"segredos"/"deepseek.dpapi"
def log(s): print("HORUS_SUPL "+s,flush=True)
def validate(d):
    if not isinstance(d,dict) or not isinstance(d.get("suplemento"),dict) or not d.get("tratamento"): return False
    if any(k in d for k in ("cpf","nome_completo","data_nascimento","endereco","email")):return False
    a=d["suplemento"].get("ingredientes",[])
    return isinstance(a,list) and 1<=len(a)<=50 and all(isinstance(x,dict) and isinstance(x.get("nome"),str) and x.get("nome") and isinstance(x.get("quantidade"),(float,int)) and x["quantidade"]>0 and isinstance(x.get("unidade"),str) and x["unidade"] for x in a)
def key_windows():
    cmd=("$ErrorActionPreference='Stop';"
         "$p=Join-Path $env:LOCALAPPDATA 'HORUS_ANUBS_GENERAL_PRIVADO\\segredos\\deepseek.dpapi';"
         "$s=(Get-Content -LiteralPath $p -Raw -Encoding ASCII).Trim() | ConvertTo-SecureString;"
         "$b=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s);"
         "try{[Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b);$s.Dispose()}")
    proc=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],capture_output=True,text=True,timeout=35)
    if proc.returncode or len(proc.stdout.strip())<12: raise RuntimeError("DPAPI_CREDENTIAL_UNAVAILABLE")
    return proc.stdout.strip()
def invoke(key,role,system,prompt):
    req=urllib.request.Request("https://api.deepseek.com/chat/completions",
        data=json.dumps({"model":"deepseek-v4-pro","temperature":0.2,"max_tokens":3000,
            "stream":False,"thinking":{"type":"disabled"},
            "messages":[{"role":"system","content":system},{"role":"user","content":prompt}]},
            ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type":"application/json","Authorization":"Bearer "+key},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=180) as resp:r=json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:raise RuntimeError("API_HTTP_"+str(e.code)) from None
    except urllib.error.URLError:raise RuntimeError("API_NETWORK_ERROR") from None
    answer=r.get("choices",[{}])[0].get("message",{}).get("content","")
    if not answer.strip():raise RuntimeError("API_EMPTY")
    return {"text":answer,"usage":r.get("usage",{}),"model":r.get("model"),"response_id":r.get("id")}
def main():
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True)
    for x in ("preflight","offline","send"):g.add_argument("--"+x,action="store_true")
    a=p.parse_args()
    if a.preflight:
        log("private_install="+str((ROOT/"MANIFESTO_INTEGRIDADE.json").exists()).lower())
        log("data_local="+str(DATA.exists()).lower())
        log("dpapi_present="+str(KEY.exists()).lower())
        log("api_calls=0")
        return 0
    if not DATA.is_file():log("status=BLOCKED reason=LOCAL_DATA_NOT_FOUND");return 2
    raw=DATA.read_bytes()
    try:data=json.loads(raw.decode("utf-8"))
    except ValueError:log("status=BLOCKED reason=JSON_INVALID");return 3
    if not validate(data):log("status=BLOCKED reason=LOCAL_DATA_INVALID");return 4
    log("OFFLINE_PASS ingredients="+str(len(data["suplemento"]["ingredientes"]))+" api_calls=0")
    if a.offline:return 0
    OUT.mkdir(parents=True,exist_ok=True)
    h=hashlib.sha256(raw).hexdigest()
    ck=OUT/("SUPERTEST_"+h[:16]+".json")
    if ck.exists():
        old=json.loads(ck.read_text(encoding="utf-8"))
        if old.get("status")=="COMPLETE" and len(old.get("roles",{}))==3:
            log("REUSED_CHECKPOINT api_calls=0");return 0
        log("status=BLOCKED reason=PARTIAL_CHECKPOINT_NO_AUTORETRY");return 5
    key=key_windows()
    system=("Voce e um revisor tecnico independente de suplementos. Sem prescrever. "
      "Use somente os dados fornecidos. Compare RDA/AI/UL, dose elementar, dieta, "
      "beneficio com grau de evidencia, interacoes farmacologicas e contexto clinico. "
      "Nunca modificar TARV. Separar fatos e hipoteses. Responder em portugues.")
    tasks=[("FARMACOLOGIA","Revise seguranca, doses, interacoes, horario, rins e exames laboratoriais."),
           ("NUTRICAO","Compare cada dose com recomendacoes, necessidades e limites, proponha simplificacoes condicionais."),
           ("AUDITORIA","Confronte os dois pareceres, detecte contradicoes, exageros e pontos a confirmar com medico.")]
    state={"status":"PARTIAL","sha256":h,"roles":{},"started_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
    for role,task in tasks:
        user=json.dumps(data,ensure_ascii=False,indent=2)+"\nTAREFA: "+task
        if role=="AUDITORIA":user+="\nPARECERES:\n"+state["roles"]["FARMACOLOGIA"]["text"]+"\n"+state["roles"]["NUTRICAO"]["text"]
        try:
            state["roles"][role]=invoke(key,role,system,user)
            ck.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            log("AGENT_PASS role="+role)
        except Exception as e:
            ck.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            log("status=PARTIAL reason="+str(e))
            return 6
    state["status"]="COMPLETE"
    ck.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"PARECER_3_AGENTES_SUPLEMENTOS.md").write_text(
      "# HÓRUS — suplementos, CONFIDENCIAL\n\nRevisao tecnica, nao laudo.\n\n"+
      "\n\n".join("## "+k+"\n\n"+v["text"] for k,v in state["roles"].items()),encoding="utf-8")
    log("RECEIPT status=COMPLETE roles=3 report_private=true");return 0
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:
        log("status=BLOCKED reason="+str(e).split(":")[0][:64])
        sys.exit(10)
