"""HÓRUS public-source retrieval via EMBL-EBI BioStudies study S-EPMC8670482.
Do not assert dataset completeness without valid original XLSX files, hash and workbook ZIP integrity.
"""
import io,json,urllib.request,urllib.parse,zipfile,hashlib,pathlib,xml.etree.ElementTree as ET
DEST=pathlib.Path("suwa_biostudies");DEST.mkdir(exist_ok=True)
ACC="S-EPMC8670482"
BASE="https://www.ebi.ac.uk/biostudies"
FILES=[f"pnas.2116630118.sd0{k}.xlsx" for k in range(1,5)]
manifest={"accession":ACC,"doi":"10.1073/pnas.2116630118","files":{},"discovery":{},"status":"NOT_RUN","scope":"public peer-reviewed fossil morphometrics"}
def get(url,limit=900000,timeout=16):
 try:
  req=urllib.request.Request(url,headers={"User-Agent":"HORUS-SuperLAB-scientific-review/1.0","Accept":"*/*"})
  with urllib.request.urlopen(req,timeout=timeout) as r:
   data=r.read(limit+1)
   if len(data)>limit:raise ValueError("DOWNLOAD_SIZE_LIMIT")
   return data,None,str(r.geturl())
 except Exception as e:return None,type(e).__name__+": "+str(e)[:170],None
data,err,_=get(f"{BASE}/api/v1/studies/{ACC}/info")
if err:raise RuntimeError("Cannot get BioStudies study info "+err)
info=json.loads(data)
manifest["discovery"]={"relPath":info.get("relPath"),"ftpLink":info.get("ftpLink"),"httpLink":info.get("httpLink")}
data,err,_=get(f"{BASE}/api/v1/studies/{ACC}")
if err:raise RuntimeError("Cannot get study data "+err)
study=json.loads(data)
paths=set()
def walk(o):
 if isinstance(o,dict):
  if isinstance(o.get("path"),str):paths.add(o["path"])
  for v in o.values():walk(v)
 elif isinstance(o,list):
  for v in o:walk(v)
walk(study)
manifest["discovery"]["matched_filenames"]=sorted(p for p in paths if any(f in p for f in FILES))
print("HORUS_EBI_DISCOVERY",json.dumps(manifest["discovery"],ensure_ascii=False),flush=True)
for fn in FILES:
 urls=[f"{BASE}/files/{ACC}/{fn}"]
 link=info.get("httpLink") or ""
 if link.startswith("http"):urls.extend([link.rstrip("/")+"/Files/"+fn,link.rstrip("/")+"/"+fn])
 ftp=info.get("ftpLink") or ""
 if ftp.startswith("ftp://"):urls.append(ftp.replace("ftp://","https://",1).rstrip("/")+"/Files/"+fn)
 rel=info.get("relPath")
 if rel:
  for mode in ("fire","nfs"):
   urls.append(f"https://ftp.ebi.ac.uk/biostudies/{mode}/{rel}/Files/{fn}")
 attempts=[];ok=False
 for url in dict.fromkeys(urls):
  body,why,redirect=get(url)
  if why:
   attempts.append({"url":url,"error":why});continue
  if not zipfile.is_zipfile(io.BytesIO(body)):
   attempts.append({"url":url,"error":"NOT_ZIP","bytes":len(body),"prefix":body[:12].hex()});continue
  with zipfile.ZipFile(io.BytesIO(body)) as archive:
   parts=archive.namelist()
   if not ("xl/workbook.xml" in parts and "[Content_Types].xml" in parts):
    attempts.append({"url":url,"error":"NOT_VALID_XLSX"});continue
   sheets={}
   for p in sorted(x for x in parts if x.startswith("xl/worksheets/sheet") and x.endswith(".xml")):
    tree=ET.fromstring(archive.read(p))
    rows=tree.findall(".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheetData/{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row")
    sheets[p]={"rows":len(rows),"cells":sum(len(row.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c")) for row in rows)}
  (DEST/fn).write_bytes(body)
  manifest["files"][fn]={"status":"VALID_XLSX","bytes":len(body),"sha256":hashlib.sha256(body).hexdigest(),"url":url,"redirect":redirect,"sheets":sheets}
  ok=True;break
 if not ok:manifest["files"][fn]={"status":"BLOCKED","attempts":attempts}
 print("HORUS_EBI_FILE",fn,manifest["files"][fn]["status"],manifest["files"][fn].get("bytes",""),flush=True)
manifest["status"]="COMPLETE_4_OF_4" if all(manifest["files"][fn]["status"]=="VALID_XLSX" for fn in FILES) else "INCOMPLETE"
(DEST/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
print("HORUS_EBI_STATUS",manifest["status"],flush=True)
# This is independent data ingestion, not causal biology.
