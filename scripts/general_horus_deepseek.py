#!/usr/bin/env python3
"""GENERAL/HORUS: three genuine DeepSeek API agents, synthetic-only by design."""
import hashlib,json,os,sys,urllib.request,urllib.error
API="https://api.deepseek.com/chat/completions"
MODEL="deepseek-v4-pro"
ROLES={
 "CIENCIA":"Analyze the synthetic example. Require provenance, discuss alternative hypotheses and do not invent biomedical sources.",
 "ENGENHARIA":"Audit reproducibility, data governance, privacy, no transfers between GENERAL and OTHER_REALM. Propose falsification tests.",
 "AUDITORIA":"Independent skeptical check: identify unsupported claims; require NO_GO on clinical decisions and real data transfer."
}
FIXTURE={"classification":"SYNTHETIC","origin":"invented software test, not a patient",
 "data":[{"date":"2024-01-01","value":100,"unit":"u-demo","source":"fixture-A"},
         {"date":"2025-01-01","value":120,"unit":"u-demo","source":"fixture-B"}]}
MAX_CALLS=3
MAX_TOKENS=1400

def privacy_gate(serialized):
 for s in ("edmilson","cpf","hiv","lamivudina","dados_brutos",".pdf","/mnt/data","C:\\","COORDIA"):
  if s.lower() in serialized.lower():raise ValueError("OUTBOUND_PRIVACY_BLOCK")
 return serialized

def invoke(role,prior,key):
 if role not in ROLES:raise ValueError("unsupported role")
 prompt={"role":role,"task":ROLES[role],"fixture":FIXTURE,"prior_synthetic_results":prior}
 body={"model":MODEL,"reasoning_effort":"high","max_tokens":MAX_TOKENS,
       "response_format":{"type":"json_object"},"stream":False,
       "messages":[{"role":"system","content":"Reply ONLY as a JSON object with fields status, findings, objections, caveats. This is a synthetic software test. No clinical diagnosis, no fabricated citations."},
                   {"role":"user","content":json.dumps(prompt,ensure_ascii=True)}]}
 data=privacy_gate(json.dumps(body,separators=(',',':'),ensure_ascii=True)).encode()
 req=urllib.request.Request(API,data=data,
      headers={"Content-Type":"application/json","Authorization":"Bearer "+key},method="POST")
 with urllib.request.urlopen(req,timeout=120) as stream:raw=stream.read(200000)
 reply=json.loads(raw)
 answer=json.loads(reply["choices"][0]["message"]["content"])
 if not isinstance(answer,dict) or not {"status","findings","objections","caveats"} <= set(answer):
  raise ValueError("invalid agent response")
 return {"role":role,"answer":answer,"sha256":hashlib.sha256(raw).hexdigest(),
         "tokens":reply.get("usage",{}).get("total_tokens",None)}

def main():
 if os.environ.get("GITHUB_REPOSITORY") not in (None,"","edmilsonalmeida-ai/general-comandante"):
  print("NO_GO_FOREIGN_REPOSITORY");return 3
 if os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_NAME")!="GENERAL-LAB-WINDOWS":
  print("NO_GO_FOREIGN_RUNNER");return 3
 key=os.environ.get("GENERAL_DEEPSEEK_API_KEY","")
 if not key:
  print("NO_GO_MISSING_GENERAL_KEY: no external call made");return 4
 results=[]
 for role in ROLES:
  prior=[{"role":v["role"],"status":v["answer"]["status"],"objections":v["answer"]["objections"]} for v in results]
  out=invoke(role,prior,key);results.append(out)
  print("DEEPSEEK_AGENT_OK",role,"tokens",out["tokens"])
 receipt={"environment":"GENERAL_ONLY","classification":"SYNTHETIC",
  "agent_calls":len(results),"roles":list(ROLES),"model":MODEL,
  "usage_tokens_total":sum(r["tokens"] or 0 for r in results),
  "response_sha256":[r["sha256"] for r in results],"real_data_transmitted":False,
  "operational_go":False}
 print("RECEIPT",json.dumps(receipt,separators=(',',':')))
 return 0

if __name__=="__main__":
 try:sys.exit(main())
 except (ValueError,KeyError,TimeoutError,urllib.error.URLError) as e:
  print("NO_GO_AGENT_API",type(e).__name__);sys.exit(5)
