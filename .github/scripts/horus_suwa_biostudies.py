"""HÓRUS SuperLAB — tentar espelho EMBL-EBI BioStudies para Suwa 2021.
Sem dados privados. Reconhecimento só de metadados públicos. Sem atribuir 4/4 sem XLSX íntegros.
"""
import json, urllib.request,urllib.parse,io,zipfile,pathlib,hashlib
ROOT=pathlib.Path("suwa_biostudies")
ROOT.mkdir(exist_ok=True)
ACC="S-EPMC8670482"
BASE="https://www.ebi.ac.uk/biostudies"
FILES=[f"pnas.2116630118.sd0{k}.xlsx" for k in range(1,5)]
urls=[
 f"{BASE}/api/v1/studies/{ACC}",
 f"{BASE}/api/v1/studies/{ACC}/info",
 f"{BASE}/studies/{ACC}",
 "https://www.omicsdi.org/dataset/biostudies-literature/S-EPMC8670482"
]
result={"source":ACC,"targets":FILES,"endpoints":{},"matches":[],"retrieved":{},"conclusion":"INCOMPLETE","purpose":"Independent source discovery, not genotyping or causal proof"}
def get(url,maxsize=1500000):
 try:
  r=urllib.request.Request(url,headers={"User-Agent":"Horus-scientific-public/1.0","Accept":"application/json,text/plain,*/*"})
  with urllib.request.urlopen(r,timeout=13) as f:
   data=f.read(maxsize+1)
   return {"code":f.status,"ct":f.headers.get("Content-Type",""),"len":len(data),"data":data if len(data)<=maxsize else None}
 except Exception as e:return {"error":type(e).__name__+": "+str(e)[:160]}
for u in urls:
 v=get(u)
 result["endpoints"][u]={k:vv for k,vv in v.items() if k!="data"}
 if v.get("data"):
  try:
   x=json.loads(v["data"])
   if u.endswith("/info"):
    result["info_relPath"]=x.get("relPath")
   if u.endswith("/"+ACC):
    def walk(obj):
     if isinstance(obj,dict):
      for k,vv in obj.items():
       if k in ("path","fileName","name","url","ftpPath","filePath") and isinstance(vv,str) and any(f.lower() in vv.lower() for f in FILES):
        result["matches"].append({"key":k,"value":vv})
       walk(vv)
     elif isinstance(obj,list):
      for vv in obj:walk(vv)
    walk(x)
  except ValueError:pass
print("HORUS_BIOSTUDIES_SOURCE_SUMMARY",json.dumps({k:v for k,v in result.items() if k!="endpoints"},ensure_ascii=False))
print("HORUS_BIOSTUDIES_ENDPOINTS",json.dumps(result["endpoints"],ensure_ascii=False))
(ROOT/"metadata_probe.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
# We only download files when a verified URI is discoverable in metadata from legitimate EBI host
for item in result["matches"]:
 v=item["value"]
 if not (v.startswith("https://www.ebi.ac.uk/biostudies") or v.startswith("https://ftp.ebi.ac.uk")):continue
 fname=next((f for f in FILES if f in v),None)
 if fname is None:continue
 r=get(v,maxsize=500000)
 data=r.get("data")
 if not data or not zipfile.is_zipfile(io.BytesIO(data)):continue
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  if not {"xl/workbook.xml","[Content_Types].xml"}.issubset(z.namelist()):continue
 (ROOT/fname).write_bytes(data)
 result["retrieved"][fname]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
result["conclusion"]="COMPLETE_4_OF_4" if len(result["retrieved"])==4 else "INCOMPLETE"
(ROOT/"metadata_probe.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
print("HORUS_BIOSTUDIES_FINAL",result["conclusion"],len(result["retrieved"]))
