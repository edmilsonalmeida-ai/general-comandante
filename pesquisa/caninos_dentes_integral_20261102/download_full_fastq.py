#!/usr/bin/env python3
"""Aquisicao INTEGRAL PRJNA643853; 18 arquivos, sem subamostragem.
Somente Python stdlib. Reiniciavel por arquivo/.part em disco persistente.
Falha fechada, nao faz inferencia causal e nao instala ferramentas.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, os, shutil, socket, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROJECT="PRJNA643853"
FIELDS=("run_accession","experiment_accession","sample_accession","fastq_ftp","fastq_md5","fastq_bytes")
API="https://www.ebi.ac.uk/ena/portal/api/filereport"
DATA_ROOT=Path("C:/HORUS/caninos_dentes/PRJNA643853") if os.name=="nt" else Path.home()/"HORUS"/"caninos_dentes"/PROJECT
BUFFER_GIB=70
CHUNK=8*1024*1024
def utc(): return datetime.now(timezone.utc).isoformat()
def fail(message): raise RuntimeError(message)
def atomic_json(path,obj):
    temp=path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)
def sha(path,algo="md5"):
    h=hashlib.new(algo)
    with path.open("rb") as f:
        for b in iter(lambda:f.read(CHUNK),b""):h.update(b)
    return h.hexdigest()
def entries():
    url=API+"?"+urllib.parse.urlencode({"accession":PROJECT,"result":"read_run","fields":",".join(FIELDS),"format":"tsv"})
    req=urllib.request.Request(url,headers={"User-Agent":"HorusCanineToothResearch/1.0"})
    with urllib.request.urlopen(req,timeout=45) as f: raw=f.read(10_000_001)
    if len(raw)>10_000_000:fail("Manifesto acima do limite")
    from io import StringIO
    rows=list(csv.DictReader(StringIO(raw.decode("utf-8-sig")),delimiter="\t"))
    if len(rows)!=9 or len({r.get("run_accession") for r in rows})!=9 or len({r.get("experiment_accession") for r in rows})!=9:
        fail("Escopo mudou: esperado 9 bibliotecas/runs, manter FAIL-CLOSED")
    res=[]
    for r in rows:
        ll=r.get("fastq_ftp","").split(";")
        mm=r.get("fastq_md5","").split(";")
        bb=r.get("fastq_bytes","").split(";")
        if not ll or len(ll)!=2 or len(mm)!=len(ll) or len(bb)!=len(ll):
            fail("Pares ou manifesto incoerente: "+str(r.get("run_accession")))
        for u,m,b in zip(ll,mm,bb):
            address="https://"+u if not u.startswith("https://") else u
            parsed=urllib.parse.urlparse(address)
            if parsed.scheme!="https" or parsed.hostname not in ("ftp.sra.ebi.ac.uk","ftp.ebi.ac.uk"):
                fail("Host de FASTQ inesperado: "+str(parsed.hostname))
            name=Path(parsed.path).name
            if not name.endswith(".fastq.gz") and not name.endswith(".fq.gz"):
                fail("Extensao inesperada: "+name)
            if len(m)!=32 or any(v not in "0123456789abcdefABCDEF" for v in m):fail("MD5 invalido")
            try: size=int(b)
            except Exception:fail("Tamanho FASTQ invalido")
            if size<=0:fail("Tamanho nao positivo")
            res.append({"run":r["run_accession"],"url":address,"md5":m.lower(),"bytes":size,"name":name})
    if len(res)!=18 or len({(x["run"],x["name"]) for x in res})!=18:
        fail("Escopo deveria ter exatamente 18 arquivos unicos")
    return raw,res
def transfer(item,target):
    part=target.with_name(target.name+".part")
    for attempt in range(1,5):
        start=part.stat().st_size if part.exists() else 0
        if start>item["bytes"]:
            part.unlink()
            start=0
        headers={"User-Agent":"HorusCanineToothResearch/1.0"}
        if start: headers["Range"]="bytes="+str(start)+"-"
        req=urllib.request.Request(item["url"],headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=90) as resp:
                status=getattr(resp,"status",200)
                if start and status==200:
                    start=0
                    part.unlink()
                elif start and status!=206:
                    fail("Servidor nao suporta retomada de forma verificavel")
                elif start and not resp.headers.get("Content-Range","").startswith("bytes "+str(start)+"-"):
                    fail("Content-Range incorreto")
                mode="ab" if start else "wb"
                with part.open(mode) as dst:
                    transferred=start
                    last_gib=transferred//(1024**3)
                    while True:
                        chunk=resp.read(CHUNK)
                        if not chunk:break
                        dst.write(chunk)
                        transferred+=len(chunk)
                        if transferred//(1024**3)>last_gib:
                            last_gib=transferred//(1024**3)
                            print("TRANSFER_GIB",item["run"],item["name"],last_gib,flush=True)
            if part.stat().st_size!=item["bytes"]:
                raise IOError("Download incompleto: "+str(part.stat().st_size)+"/"+str(item["bytes"]))
            part.replace(target)
            return
        except Exception as exc:
            print("RETRY",item["name"],attempt,type(exc).__name__,str(exc)[:160],flush=True)
            if attempt==4:raise
            time.sleep(attempt*4)
def fastq_full_scan(path):
    n=0; bases=0
    with gzip.open(path,"rb") as f:
        while True:
            header=f.readline()
            if not header:break
            seq=f.readline();plus=f.readline();qual=f.readline()
            if not seq or not plus or not qual:fail("FASTQ truncado: "+path.name)
            if not header.startswith(b"@") or not plus.startswith(b"+"):fail("FASTQ invalido: "+path.name)
            s=seq.rstrip(b"\r\n");q=qual.rstrip(b"\r\n")
            if len(s)!=len(q):fail("Sequencia != qualidade: "+path.name)
            n+=1; bases+=len(s)
    return n,bases
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=DATA_ROOT)
    opts=parser.parse_args()
    root=opts.out
    root.mkdir(parents=True,exist_ok=True)
    raw,items=entries()
    total=sum(x["bytes"] for x in items)
    remaining=sum(x["bytes"] for x in items if not (root/"fastq"/x["run"]/x["name"]).exists())
    free=shutil.disk_usage(root).free
    print("HORUS_DOWNLOAD_PRECHECK",json.dumps({"utc":utc(),"machine":socket.gethostname(),
          "project":PROJECT,"runs":9,"files":18,"bytes_total":total,
          "gib_total":round(total/2**30,3),"gib_free":round(free/2**30,2),
          "bytes_to_download_without_preexisting_files":remaining},ensure_ascii=False),flush=True)
    if free<remaining+BUFFER_GIB*2**30:
        fail("Espaco livre insuficiente: exigir dados restantes + "+str(BUFFER_GIB)+" GiB")
    (root/"ena_runs.tsv").write_bytes(raw)
    audit={}
    log=root/"audit_progress.json"
    if log.exists():
        try:audit=json.loads(log.read_text(encoding="utf-8"))
        except Exception:audit={}
    audit["completed"]=False; audit["run_count"]=9; audit["expected_files"]=18
    audit["project"]=PROJECT; audit["files"]=audit.get("files",{})
    atomic_json(log,audit)
    for i,item in enumerate(items,1):
        dest=root/"fastq"/item["run"]/item["name"]
        dest.parent.mkdir(parents=True,exist_ok=True)
        rel=str(dest.relative_to(root)).replace("\\","/")
        print("BEGIN_FILE",i,18,rel,flush=True)
        if dest.exists() and dest.stat().st_size==item["bytes"] and sha(dest)==item["md5"]:
            print("EXISTS_MD5_OK",rel,flush=True)
        else:
            if dest.exists():dest.unlink()   # hash incorreto -> baixar novamente, jamais aceitar
            transfer(item,dest)
        if dest.stat().st_size!=item["bytes"] or sha(dest)!=item["md5"]:fail("MD5 ou bytes incorretos "+rel)
        reads,bases=fastq_full_scan(dest)
        audit["files"][rel]={"bytes":item["bytes"],"md5":item["md5"],"reads":reads,"bases":bases,"verified":True}
        atomic_json(log,audit)
        print("COMPLETE_FILE",i,18,rel,"reads",reads,"bases",bases,flush=True)
    # Pairs: cada run deve ter exatamente dois arquivos e igual numero de reads.
    for run in sorted({x["run"] for x in items}):
        reads=[audit["files"]["fastq/"+x["run"]+"/"+x["name"]]["reads"] for x in items if x["run"]==run]
        if len(reads)!=2 or reads[0]!=reads[1]:fail("Pares inconsistentes em "+run)
    if len(audit["files"])!=18 or not all(v["verified"] for v in audit["files"].values()):
        fail("Faltam arquivos; nao declarar integralidade")
    audit["completed"]=True; audit["completed_utc"]=utc()
    audit["total_reads_all_fastq_files"]=sum(v["reads"] for v in audit["files"].values())
    audit["total_bases_all_fastq_files"]=sum(v["bases"] for v in audit["files"].values())
    audit["manifest_sha256"]=hashlib.sha256(raw).hexdigest()
    atomic_json(log,audit)
    print("HORUS_FASTQ_18_OF_18_COMPLETE_WITH_MD5_FULL_SCAN",json.dumps({"reads":audit["total_reads_all_fastq_files"],"bases":audit["total_bases_all_fastq_files"]}),flush=True)
    print("NOT_ANCESTRAL_CAUSALITY_NO_GENOMES_COMPARED",flush=True)
if __name__=="__main__":
    try:main()
    except Exception as e:print("HORUS_FAIL_CLOSED",type(e).__name__,str(e),file=sys.stderr,flush=True);sys.exit(2)
