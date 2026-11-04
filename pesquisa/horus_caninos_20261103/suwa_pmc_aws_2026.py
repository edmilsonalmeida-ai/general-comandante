"""HÓRUS — Download auditado dos quatro datasets Suwa et al. PNAS 2021.
Fonte oficial: PMC Article Datasets on AWS, vigente desde 26/08/2026.
https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/
Somente literatura e dados publicados, sem pacientes/credenciais/GitHub institucional escolar.
O script nunca inventa dados; 4/4 só se todos forem XLSX íntegros.
"""
from __future__ import annotations
import hashlib, io, json, pathlib, urllib.error, urllib.parse, urllib.request, zipfile, xml.etree.ElementTree as ET
from datetime import datetime, timezone

PMCID = "PMC8670482"
DOI = "10.1073/pnas.2116630118"
AWS = "https://pmc-oa-opendata.s3.amazonaws.com"
FILES = [f"pnas.2116630118.sd0{i}.xlsx" for i in range(1,5)]
DEST = pathlib.Path("suwa_s3_2026")
DEST.mkdir(parents=True, exist_ok=True)
LOG = {"pmcid":PMCID,"doi":DOI,"method":"official-pmc-aws-2026",
       "timestamp_utc":datetime.now(timezone.utc).isoformat(),
       "expected_files":FILES,"discoveries":[],"files":{},"status":"NOT_STARTED",
       "data_privacy":"PUBLISHED_PUBLIC_SCIENCE_ONLY"}

def download(url, maximum=12_000_000, timeout=14):
    req=urllib.request.Request(url,headers={"User-Agent":"HORUS-Causal-Supertest/2026 (public research)","Accept":"*/*"})
    try:
        with urllib.request.urlopen(req,timeout=timeout) as r:
            dat=r.read(maximum+1)
            if len(dat)>maximum: return None,"FILE_TOO_LARGE"
            return dat,None
    except Exception as e:
        return None,type(e).__name__+":"+str(e)[:180]

def paths_from_listing(prefix):
    query=urllib.parse.urlencode({"list-type":"2","prefix":prefix,"max-keys":"300"})
    b,err=download(AWS+"/?"+query,maximum=350_000)
    if err:return [],err
    try:
        root=ET.fromstring(b)
        return [x.text for x in root.iter() if x.tag.split("}")[-1]=="Key" and x.text],None
    except Exception as e:return [],"LIST_XML:"+type(e).__name__

def validate_xlsx(data):
    if not data or not zipfile.is_zipfile(io.BytesIO(data)):return None
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=set(z.namelist())
        if not {"xl/workbook.xml","[Content_Types].xml"}.issubset(names):return None
        sheets={}
        for name in sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")):
            rt=ET.fromstring(z.read(name))
            rows=rt.findall(".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheetData/{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row")
            sheets[name]={"row_elements":len(rows),
                          "cell_elements":sum(len(r.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c")) for r in rows)}
        return sheets

# List objects by official PMC version prefix. No older FTP/OA API used.
keys,err=paths_from_listing(PMCID+".")
LOG["discoveries"].append({"step":"S3_LIST","number_of_keys":len(keys),"error":err})
versions=sorted({key.split("/")[0] for key in keys if key.startswith(PMCID+".") and "/" in key})
if not versions:versions=[PMCID+".1",PMCID+".2",PMCID+".3"]
LOG["versions_checked"]=versions
urls={}
for ver in versions:
    for key in [f"metadata/{ver}.json",f"{ver}/{ver}.json"]:
        b,error=download(AWS+"/"+key,maximum=1_200_000)
        if error:
            LOG["discoveries"].append({"step":"METADATA","key":key,"error":error})
            continue
        try:
            j=json.loads(b)
        except Exception as e:
            LOG["discoveries"].append({"step":"METADATA","key":key,"error":"NOT_JSON"})
            continue
        LOG["discoveries"].append({"step":"METADATA","key":key,"license_code":j.get("license_code"),"is_pmc_openaccess":j.get("is_pmc_openaccess"),"is_manuscript":j.get("is_manuscript"),"media_urls_count":len(j.get("media_urls") or [])})
        for val in j.get("media_urls") or []:
            u=val if isinstance(val,str) else (val.get("url") if isinstance(val,dict) else None)
            if u:
                base=urllib.parse.unquote(urllib.parse.urlparse(u).path).split("/")[-1].lower()
                urls.setdefault(base,[]).append(u)
    for key in keys:
        if key.startswith(ver+"/"):
            base=urllib.parse.unquote(key.split("/")[-1]).lower()
            urls.setdefault(base,[]).append(AWS+"/"+urllib.parse.quote(key,safe="/"))

for fn in FILES:
    lname=fn.lower()
    candidates=urls.get(lname,[])[:]
    for ver in versions:
        candidates.append(f"{AWS}/{ver}/{fn}")
    unique=list(dict.fromkeys(candidates))
    attempts=[]; saved=False
    for u in unique:
        b,err=download(u)
        if err:
            attempts.append({"url":u.split("?")[0],"status":err});continue
        info=validate_xlsx(b)
        if info is None:
            attempts.append({"url":u.split("?")[0],"status":"NON_XLSX_CONTENT","bytes":len(b),"signature":b[:8].hex()});continue
        path=DEST/fn
        path.write_bytes(b)
        LOG["files"][fn]={"status":"VALID_XLSX","bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"sheets":info,"source":u.split("?")[0],"attempts":len(attempts)+1}
        saved=True
        break
    if not saved:LOG["files"][fn]={"status":"NOT_RETRIEVED","attempts":attempts}
    print("HORUS_SUWA_S3",fn,LOG["files"][fn]["status"],flush=True)

LOG["status"]="COMPLETE_4_OF_4" if all(LOG["files"][f]["status"]=="VALID_XLSX" for f in FILES) else "INCOMPLETE"
(DEST/"manifest_aws.json").write_text(json.dumps(LOG,ensure_ascii=False,indent=2),encoding="utf-8")
print("HORUS_SUWA_S3_STATUS",LOG["status"],"versions",versions,"keys",len(keys),flush=True)
# Fail closed: incompleteness is explicit nonzero, never overall scientific success.
if LOG["status"]!="COMPLETE_4_OF_4":raise SystemExit(31)
