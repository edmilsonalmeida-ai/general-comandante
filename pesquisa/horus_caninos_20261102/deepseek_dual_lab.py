#!/usr/bin/env python3
"""HÓRUS ANUBS: DeepSeek A independente, B com parecer GPT, C adversarial opcional.
Research-only. Nunca carrega exames, DNA ou dados pessoais. Dry-run por padrão.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request
from datetime import datetime, timezone

MODEL = "deepseek-flash"
URL = "https://api.deepseek.com/chat/completions"
# Preços pessimistas (pico) oficiais consultados 2026-11-02, USD / milhão tokens.
INPUT_RATE = 0.30
OUTPUT_RATE = 1.20
MAX_OUTPUT = 1800
MAX_INPUT_BYTES = 15000
BUDGET_USD = 0.50
SOURCES = [
 {"title":"Canine sexual dimorphism in Ardipithecus ramidus was nearly human-like", "doi":"10.1073/pnas.2116630118"},
 {"title":"Anterior dental evolution in Australopithecus anamensis-afarensis", "url":"https://pmc.ncbi.nlm.nih.gov/articles/PMC2981954/"},
 {"title":"PITX2 expression and Neanderthal introgression in HS3ST3A1 contribute to variation in tooth dimensions", "doi":"10.1016/j.cub.2024.11.027"},
 {"title":"β-catenin regulates HIV latency and modulates HIV reactivation", "doi":"10.1371/journal.ppat.1010354"},
 {"title":"Pharmacological suppression of GSK-3 reactivates HIV-1 via Wnt/β-catenin/TCF1", "doi":"10.1080/22221751.2022.2026198"},
 {"title":"Structural requirements of glycosaminoglycans for their interaction with HIV-1 gp120", "doi":"10.1007/s00705-013-1831-3"},
 {"title":"Origins of HIV and the AIDS Pandemic", "doi":"10.1101/cshperspect.a006841"},
 {"title":"Identification of constrained sequence elements across 239 primate genomes", "doi":"10.1038/s41586-023-06798-8"},
]
Q = ("Investigue o evento ou conjunto de eventos que rompeu o fenótipo de caninos ancestrais em hominíneos, "
     "mecanismos de expressão e desenvolvimento dentário (BMP4/MSX1, FGF4/FGF8, SHH, WNT/β-catenina, "
     "EDA/EDAR, PITX2/HS3ST3A1), herança intergeracional e fatores que mantiveram a variante na população. "
     "Em eixo independente, avalie se alguma dessas vias celulares se sobrepõe aos mecanismos do HIV/SIV. "
     "Herança/seleção de alelos NÃO é evasão imunológica. HIV-1 humano emergiu muito depois da redução dentária. "
     "Não alegar que genes dentários curam HIV. Proibir protocolos experimentais e uso de dados pessoais.")
GPT_VIEW = (
 "Síntese exploratória do GPT, NÃO uma conclusão: fóssil Ar. ramidus mostra redução precoce do dimorfismo; "
 "o momento e as variantes causais ancestrais são desconhecidos; genes dentários em camundongos e GWAS humanos "
 "modernos não provam a causa hominínea; WNT/β-catenina tem evidências de efeitos heterogêneos sobre latência "
 "HIV dependendo do contexto de célula/TCF; gp120 interage com heparan sulfato, mas não há prova de que "
 "HS3ST3A1 reduziu caninos e alterou HIV. Distinguir herança genética, seleção e imunoevasão viral."
)
SYS = ("Você é pesquisador crítico. Produza APENAS JSON válido, campos 'status','hipoteses',"
       "'contraprovas','incertezas','referencias'. Status em ACCEPT/REVISE/REFUSE. "
       "Qualquer DOI não lido diretamente é referência para conferência, não validação independente. "
       "Nenhuma recomendação clínica, edição genética ou manipulação viral. "
       "Se não conseguir acessar artigos, admita a limitação. Responda em português.")

def payload(role, previous=None):
    if role == "A":
        message = {"missao":"Revisão autônoma INDEPENDENTE da origem/persistência da mudança canina e hipóteses de ponte molecular. Não usar opinião do GPT.",
                   "questao":Q,"fontes_neutras":SOURCES}
    elif role == "B":
        message = {"missao":"Revisão CRÍTICA em colaboração documental com GPT, apontar concordâncias e divergências, sem assumir sua correção.",
                   "questao":Q, "fontes":SOURCES,"parecer_GPT":GPT_VIEW}
    elif role == "C":
        message = {"missao":"Revisor adversarial: procurar confusão cronológica, falsa causalidade, extrapolação antiviral, erros nas fontes e consenso artificial.",
                   "questao":Q,"fontes":SOURCES,"revisoes_anteriores":previous}
    else:
        raise ValueError("ROLE_NOT_ALLOWED")
    return {"model":MODEL,"max_tokens":MAX_OUTPUT,"stream":False,
            "response_format":{"type":"json_object"},
            "messages":[{"role":"system","content":SYS},
                        {"role":"user","content":json.dumps(message,ensure_ascii=False)}]}

def check_outbound(p):
    raw=json.dumps(p,ensure_ascii=False)
    if len(raw.encode("utf-8"))>MAX_INPUT_BYTES:
        raise ValueError("INPUT_TOO_LARGE")
    lowered=raw.lower()
    for forbidden in ("dados_brutos20", "dados_brutos", "cpf:", "paciente:", "lamivudina", "token=", "api_key", "c:\\users\\", "/mnt/data/"):
        if forbidden in lowered:
            raise ValueError("OUTBOUND_PRIVACY_BLOCK")
    return raw.encode("utf-8")

def worst_case_cost(data):
    # UTF-8 bytes as conservative upper bound for number of text tokens;
    # documented peak-rate pessimistic estimate, not vendor account limit.
    return len(data)*INPUT_RATE/1_000_000+MAX_OUTPUT*OUTPUT_RATE/1_000_000

def invoke(role,key,previous=None):
    data=check_outbound(payload(role,previous))
    req=urllib.request.Request(URL,data=data,method="POST",
                               headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=115) as f:
        response=json.loads(f.read(150000))
    msg=response["choices"][0]["message"]["content"]
    parsed=json.loads(msg)
    if not isinstance(parsed,dict) or parsed.get("status") not in ("ACCEPT","REVISE","REFUSE"):
        raise ValueError("INVALID_REVIEW")
    result={"role":role,"model":response.get("model",MODEL),"result":parsed,
            "usage":response.get("usage",{}),
            "response_sha256":hashlib.sha256(msg.encode()).hexdigest()}
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--third",action="store_true")
    parser.add_argument("--output",default="pareceres_publicos.json")
    args=parser.parse_args()
    roles=["A","B"]+(["C"] if args.third else [])
    estimated=sum(worst_case_cost(check_outbound(payload(role, {} if role=="C" else None)))
                  for role in roles)
    if estimated>BUDGET_USD:
        raise ValueError("NO_GO_COST_BOUND")
    if not args.execute:
        print(json.dumps({"status":"DRY_RUN_PASS","agents":roles,"requests":len(roles),
              "estimated_upper_bound_usd":round(estimated,5),"personal_data":False},ensure_ascii=False))
        return 0
    if os.getenv("HORUS_RESEARCH_AUTHORIZATION")!="AUTORIZO_SOMENTE_PESQUISA_PUBLICA_20261102":
        raise ValueError("NO_GO_AUTHORIZATION")
    if os.getenv("DEEPSEEK_PRICE_REVALIDATED")!="2026-11-02":
        raise ValueError("NO_GO_STALE_PRICE_CHECK")
    key=os.getenv("GENERAL_DEEPSEEK_API_KEY","")
    if not key:
        raise ValueError("NO_GO_MISSING_API_KEY")
    if os.getenv("GITHUB_REPOSITORY") not in ("","edmilsonalmeida-ai/general-comandante",None):
        raise ValueError("NO_GO_REPOSITORY")
    results=[]
    total_budgeted=0
    for role in roles:
        prev=[{"role":r["role"],"status":r["result"]["status"],"incertezas":r["result"].get("incertezas",[])}
              for r in results] if role=="C" else None
        data=check_outbound(payload(role,prev))
        projected=worst_case_cost(data)
        if total_budgeted+projected>BUDGET_USD:
            raise ValueError("NO_GO_BUDGET")
        # Reserve worst-case budget BEFORE the call. No retries.
        total_budgeted+=projected
        results.append(invoke(role,key,prev))
        print(json.dumps({"agent":role,"status":"API_COMPLETED",
                          "sha256":results[-1]["response_sha256"]},ensure_ascii=False))
    out=Path(args.output)
    out.write_text(json.dumps({"classification":"PUBLIC_RESEARCH_ONLY","date_utc":datetime.now(timezone.utc).isoformat(),
        "no_patients":True,"max_calls":len(roles),
        "estimated_upper_bound_usd":round(total_budgeted,5),"reviews":results},
        indent=2,ensure_ascii=False),encoding="utf-8")
    print("HORUS_DEEPSEEK_COMPLETED_PUBLIC_ARTIFACT")
    return 0

if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:
        # Fail closed; never print API credentials or potentially sensitive server errors.
        print("HORUS_DEEPSEEK_NO_GO",type(e).__name__)
        sys.exit(3)
