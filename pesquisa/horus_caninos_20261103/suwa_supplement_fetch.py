"""Retrieve all four published Suwa et al. 2021 XLSX supplements, no patient data.
Uses Europe PMC's official supplementary archive endpoint; no invented data.
DOI: 10.1073/pnas.2116630118; PMCID: PMC8670482.
"""
from pathlib import Path
import hashlib
import io
import json
import zipfile
import urllib.request
import xml.etree.ElementTree as ET

EXPECTED=[f"pnas.2116630118.sd0{i}.xlsx" for i in range(1,5)]
ENDPOINT="https://www.ebi.ac.uk/europepmc/webservices/rest/PMC8670482/supplementaryFiles?includeInlineImage=false"
OUT=Path("suwa_supplements")
OUT.mkdir(exist_ok=True)
manifest={"source":ENDPOINT,"expected":EXPECTED,"files":{},"status":"NOT_FETCHED","limit":"Only 2021 published XLSX; no individual genomic or medical information."}
try:
 req=urllib.request.Request(ENDPOINT,headers={"User-Agent":"HORUS-public-research/1.0 (scientific supplement provenance)"})
 with urllib.request.urlopen(req,timeout=35) as res:
  data=res.read(30_000_000)
 if not zipfile.is_zipfile(io.BytesIO(data)):
  raise ValueError("Europe PMC did not return a valid ZIP")
 with zipfile.ZipFile(io.BytesIO(data)) as archive:
  for fn in EXPECTED:
   matches=[n for n in archive.namelist() if n.split("/")[-1].lower()==fn.lower()]
   if len(matches)!=1:
    manifest["files"][fn]={"status":"NOT_FOUND","matches":len(matches)}
    continue
   payload=archive.read(matches[0])
   if not zipfile.is_zipfile(io.BytesIO(payload)):
    manifest["files"][fn]={"status":"INVALID_XLSX"}
    continue
   with zipfile.ZipFile(io.BytesIO(payload)) as workbook:
    parts=set(workbook.namelist())
    if "xl/workbook.xml" not in parts or "[Content_Types].xml" not in parts:
     manifest["files"][fn]={"status":"INVALID_WORKBOOK_PARTS"}
     continue
    sheets=sorted(n for n in parts if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
    sheet_counts={}
    for name in sheets:
     root=ET.fromstring(workbook.read(name))
     rows=root.findall(".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheetData/{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row")
     sheet_counts[name]={"rows_xml":len(rows),"cells_xml":sum(len(row.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c")) for row in rows)}
   (OUT/fn).write_bytes(payload)
   manifest["files"][fn]={"status":"DOWNLOADED_VALID_XLSX","bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),"sheets":sheet_counts}
 manifest["status"]="COMPLETE_4_OF_4" if all(manifest["files"].get(fn,{}).get("status")=="DOWNLOADED_VALID_XLSX" for fn in EXPECTED) else "INCOMPLETE"
except Exception as ex:
 manifest["status"]="DOWNLOAD_ERROR"
 manifest["error"]=type(ex).__name__+": "+str(ex)[:350]
(OUT/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True),encoding="utf-8")
print("HORUS_SUWA_SUPPLEMENT_STATUS",manifest["status"])
for fn,x in manifest["files"].items():
 print("SUPPLEMENT",fn,x["status"],x.get("bytes"),x.get("sheets"))
if manifest["status"]=="DOWNLOAD_ERROR":print("SOURCE_ERROR",manifest.get("error"))
if manifest["status"]!="COMPLETE_4_OF_4":raise SystemExit(27)
