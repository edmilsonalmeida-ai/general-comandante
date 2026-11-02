#!/usr/bin/env python3
"""Matriz verificavel P0-P6. Nao usa IA paga e nao inventa achados.
Apenas evidencia fisica e completa recebe PASS; testes sintéticos nao contam.
"""
import argparse, json, sys
from pathlib import Path
from datetime import datetime, timezone

CENTRAL="Quais alteracoes ancestrais contribuiram para a origem e diferenciacao dos dentes caninos, em qual ramo e com que evidencia causal?"
QUESTIONS=[
 ("P1","Integridade de todos os dados do universo PRJNA643853","CURADOR+AUDITOR"),
 ("P2","Genes e vias da odontogenese, comparando todos os genes nas 9 bibliotecas","ODONTOGENESE+ESTATISTICA"),
 ("P3","Ortologia e elementos reguladores entre genomas completos do universo declarado","GENOMICA_COMPARATIVA+ORTOLOGIA"),
 ("P4","Reconstrucao ancestral, homologias dentarias e contraprovas fosseis","FILOGENIA+PALEONTOLOGIA"),
 ("P5","Causalidade vs correlacao, perturbacoes funcionais e hipoteses alternativas","CAUSALIDADE+EXPERIMENTACAO"),
 ("P6","Reproducao independente com arquivos e hashes verificaveis","REVISOR_ADVERSARIAL")]
SUBAGENTS={
 "AUDITOR_INTEGRIDADE":"Ativar se download, hash, pareamento ou manifestos divergirem",
 "EMBRIOLOGIA":"Ativar se classe dentaria, idade/estagio ou identidade do embriao estiver ambigua",
 "ESTATISTICA":"Ativar se o desenho contrastar dente com efeito de lote ou embriao",
 "ORTOLOGIA":"Ativar se houver paralogia, perdas ou comparabilidade duvidosa",
 "PALEONTOLOGIA":"Ativar se houver ambiguidade entre canino homologo e dente caniniforme",
 "ADVERSARIAL_EXTRA":"Ativar se alguem inferir causa apenas com RNA-seq"
}
def evaluate(meta,audit):
    r=[]
    manifest_ok = (meta.get("project")=="PRJNA643853" and meta.get("experiment_count")==9 and
                   meta.get("run_count")==9 and meta.get("fastq_file_count")==18)
    files=audit.get("files",{})
    raw_ok=(manifest_ok and audit.get("project")=="PRJNA643853" and
            audit.get("run_count")==9 and audit.get("expected_files")==18 and
            audit.get("completed") is True and len(files)==18 and
            all(isinstance(v,dict) and v.get("verified") is True and
                v.get("bytes",0)>0 and v.get("reads",0)>0 for v in files.values()))
    for key,question,agent in QUESTIONS:
        if key=="P1":
            status="PASS" if raw_ok else ("MANIFEST_COMPLETE_RAW_PENDING" if manifest_ok else "BLOCKED")
            evidence="audit_progress.json (18/18 full-scan verified)" if raw_ok else "preflight_report.json (9 bibliotecas, 18 arquivos)"
        else:
            status="BLOCKED_UPSTREAM" if not raw_ok else "AWAITING_PRIMARY_ANALYSIS"
            evidence="Nenhum artefato completo nem contraprova disponivel"
        r.append({"test_question":key,"question":question,"agents":agent,
                  "status":status,"evidence":evidence})
    return {"utc":datetime.now(timezone.utc).isoformat(),"question_central":CENTRAL,
            "method":"frozen public dataset no downsampling; no patient data",
            "source_universe":"PRJNA643853; ENA metadata snapshot",
            "hypothesis":"evento unico nao pressuposto",
            "questions":r,"conditional_subagents":SUBAGENTS,
            "ancestral_causal_event_identified":False,
            "scientific_conclusion":"NAO_DEMONSTRADA",
            "all_data_read":raw_ok,
            "public_fastq_sampled":False}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--meta",type=Path,required=True)
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    meta=json.loads(a.meta.read_text(encoding="utf-8")) if a.meta.exists() else {}
    audit=json.loads(a.audit.read_text(encoding="utf-8")) if a.audit.exists() else {}
    obj=evaluate(meta,audit)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    for q in obj["questions"]:print("TRACE",q["test_question"],q["status"],q["agents"],flush=True)
    print("MAIN_P0",obj["scientific_conclusion"],"ALL_READ",obj["all_data_read"],flush=True)
if __name__=="__main__":main()
