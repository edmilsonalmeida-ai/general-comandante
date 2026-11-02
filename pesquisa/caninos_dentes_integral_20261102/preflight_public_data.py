#!/usr/bin/env python3
"""PRE-FLIGHT somente metadados: dentes caninos, BioProject PRJNA643853.
Nao baixa FASTQ nem executa IA; nao usa amostragem de registros.
"""
import csv
import hashlib
import io
import json
import os
import shutil
import socket
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROJECT = "PRJNA643853"
FIELDS = ["run_accession","experiment_accession","sample_accession","library_layout",
          "scientific_name","fastq_ftp","fastq_md5","fastq_bytes","read_count","base_count"]
API = "https://www.ebi.ac.uk/ena/portal/api/filereport"
OUT = Path("pesquisa/caninos_dentes_integral_20261102")
OUT.mkdir(parents=True,exist_ok=True)
def stop(msg):
    print("PREFLIGHT_FAIL_CLOSED:", msg, flush=True)
    sys.exit(2)
def size_gib(path):
    return round(shutil.disk_usage(path).free / (1024 ** 3), 2)
def urlread(url):
    req = urllib.request.Request(url, headers={"User-Agent":"CanineToothOpenResearch/1.0; public-metadata-only"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        raw = resp.read()
    if not raw or len(raw) > 10_000_000:
        stop("Resposta vazia/grande demais")
    return raw
print("DATA_UTC",datetime.now(timezone.utc).isoformat(),flush=True)
print("HOST",socket.gethostname(),"OS",os.name, "PYTHON",sys.version.split()[0],flush=True)
print("DISK_FREE_GIB",size_gib(Path.cwd()),flush=True)
url=API+"?"+urllib.parse.urlencode(
    {"accession": PROJECT,"result":"read_run","fields":",".join(FIELDS),"format":"tsv"})
try:
    raw=urlread(url)
except Exception as exc:
    stop("ENA indisponivel: "+type(exc).__name__+": "+str(exc))
rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),delimiter="\t"))
if not rows or any(not r.get("run_accession") for r in rows):
    stop("ENA nao retornou todos os campos obrigatorios")
runs=[r["run_accession"] for r in rows]
exps={r["experiment_accession"] for r in rows}
if len(runs)!=len(set(runs)) or not all(exps):
    stop("Run duplicado ou experimento sem identificacao")
if len(exps)!=9:
    stop("Divergencia no numero de bibliotecas, esperado 9, encontrado "+str(len(exps)))
files=[]; total_bytes=0
for r in rows:
    loc=r.get("fastq_ftp","").split(";")
    hashes=r.get("fastq_md5","").split(";")
    sizes=r.get("fastq_bytes","").split(";")
    if len(loc)!=len(hashes) or len(loc)!=len(sizes) or not all(loc+hashes+sizes):
        stop("Campo FASTQ/MD5/tamanho incompleto para "+r["run_accession"])
    for link,md5,b in zip(loc,hashes,sizes):
        try: total_bytes+=int(b)
        except ValueError: stop("Numero de bytes invalido")
        if len(md5)!=32: stop("MD5 invalido")
        files.append((r["run_accession"],link,md5,b))
summary={"date_utc":datetime.now(timezone.utc).isoformat(),
         "project":PROJECT,"experiment_count":len(exps),"run_count":len(runs),
         "fastq_file_count":len(files),"fastq_bytes_expected":total_bytes,
         "fastq_gib_expected":round(total_bytes/1024**3,3),
         "machine_free_gib":size_gib(Path.cwd()),
         "fastq_downloaded":False,"genome_analyzed":False,
         "genomic_completion":False,"sampling_used":False}
rawpath=OUT/"ena_runs.tsv";rawpath.write_bytes(raw)
(OUT/"manifest_sha256.txt").write_text(hashlib.sha256(raw).hexdigest()+"  ena_runs.tsv\n",encoding="utf-8")
(OUT/"preflight_report.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
print("PREFLIGHT_METADATA_100_PERCENT_PASS", json.dumps(summary,ensure_ascii=False),flush=True)
print("NOT_GENOMIC_COMPARISON: metadata-only. NAO marcar DNA/RNA-seq como concluido.",flush=True)
