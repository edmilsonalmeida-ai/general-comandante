"""Fetch all FOUR Suwa 2021 supplementary XLSX files; record failures honestly.
Only publicly published files. No personal/clinical/biological intervention data.
"""
from pathlib import Path
import hashlib, io, json, urllib.request, zipfile
import xml.etree.ElementTree as ET

EXPECTED=[f"pnas.2116630118.sd0{i}.xlsx" for i in range(1,5)]
ROOT=Path("suwa_supplements")
ROOT.mkdir(exist_ok=True)
URLS=[
 "https://pmc.ncbi.nlm.nih.gov/articles/PMC8670482/bin/{filename}",
 "https://www.pnas.org/doi/suppl/10.1073/pnas.2116630118/suppl_file/{filename}",
 "https://pmc.ncbi.nlm.nih.gov/articles/instance/PMC8670482/bin/{filename}",
 "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8670482/bin/{filename}",
]
manifest={"source_doi":"10.1073/pnas.2116630118","pmcid":"PMC8670482","status":"NOT_RUN","files":{},"data_class":"published_science_only"}
def try_get(url):
 try:
  request=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; HORUS-published-data-audit/1.0)","Accept":"application/octet-stream,*/*"})
  with urllib.request.urlopen(request,timeout=11) as r:
   body=r.read(12_000_000)
   ct=r.headers.get("Content-Type","unknown")
  return body,ct,None
 except Exception as e:
  return None,None,type(e).__name__+":"+str(e)[:140]
def inspect_xlsx(data):
 if not data or not zipfile.is_zipfile(io.BytesIO(data)):return None
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  names=set(z.namelist())
  if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:return None
  s={}
  for name in sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")):
   root=ET.fromstring(z.read(name))
   rows=root.findall(".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheetData/{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row")
   s[name]={"row_elements":len(rows),"cell_elements":sum(len(r.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c")) for r in rows)}
  return s
for fn in EXPECTED:
 tries=[];got=None;metadata=None
 for pattern in URLS:
  url=pattern.format(filename=fn)
  body,ct,err=try_get(url)
  if err:
   tries.append({"url":url,"error":err});continue
  sheets=inspect_xlsx(body)
  if sheets is None:
   tries.append({"url":url,"error":"INVALID_XLSX_RESPONSE","content_type":ct,"bytes":len(body),"prefix":body[:40].decode("ascii","replace")});continue
  got=body;metadata={"url":url,"sha256":hashlib.sha256(body).hexdigest(),"bytes":len(body),"sheets":sheets};break
 if got is None:
  manifest["files"][fn]={"status":"NOT_FETCHED","attempts":tries}
  print("HORUS_SUWA_FILE_NOT_FETCHED",fn, "try_count",len(tries),[(t.get("error"),t.get("content_type")) for t in tries])
 else:
  (ROOT/fn).write_bytes(got)
  manifest["files"][fn]={"status":"VALID_XLSX","metadata":metadata,"attempts_count":len(tries)+1}
  print("HORUS_SUWA_FILE_VALID",fn,metadata["bytes"],metadata["sha256"],metadata["sheets"])
manifest["status"]="COMPLETE_4_OF_4" if all(manifest["files"][fn]["status"]=="VALID_XLSX" for fn in EXPECTED) else "INCOMPLETE_4_OF_4"
(ROOT/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True),encoding="utf-8")
print("HORUS_SUWA_SUPPLEMENT_STATUS",manifest["status"])
if manifest["status"]!="COMPLETE_4_OF_4":raise SystemExit(27)
