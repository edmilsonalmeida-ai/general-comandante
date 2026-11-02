#!/usr/bin/env python3
"""HÓRUS GENERAL | DeepSeek em contraditório científico PÚBLICO.
Somente literatura pública, sem genomas/sequências/pacientes nem desenho viral.
Reusa o cliente comprovado da missão anterior; dry run por padrão.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
P = Path(__file__).resolve().parents[1] / "horus_caninos_20261102" / "superlab_interactive_l4.py"
S = importlib.util.spec_from_file_location("horus_proven_client", P)
base = importlib.util.module_from_spec(S)
S.loader.exec_module(base)

MODEL = base.MODEL
REPO = "edmilsonalmeida-ai/general-comandante"
AUTH = "HORUS_PUBLIC_ONLY_RESEARCH_DS_APPROVED_20261102"
MAX_CALLS = 3
BUDGET_USD = 0.65
SOURCES = [
 {"doi":"10.1073/pnas.2116630118","finding":"Reduction of canine dimorphism in early hominins; causal ancestral variants unmeasured"},
 {"doi":"10.1016/j.cub.2024.11.027","finding":"Modern dental morphology associations with regulatory loci; no causal ancestral canine sequence"},
 {"doi":"10.1371/journal.ppat.1012822","finding":"Abortive vs elongated HIV RNA populations; abortive signal does not prove intact provirus"},
 {"doi":"10.1038/s41586-026-10298-w","finding":"Authentic HIV reservoir clones can transiently express antigen, show heterogeneous susceptibility to prolonged CTL pressure"},
 {"doi":"10.1038/s41467-026-74551-6","finding":"Experimental nonproductive CD4 TSCM transcriptome, 118 upregulated genes; only a subset of phenotype has intact provirus"},
 {"doi":"10.1073/pnas.2600891123","finding":"526755 CD4 cells, six participants on ART; no unique infected-cell surface immunophenotype"},
 {"doi":"10.1038/s41590-026-02637-w","finding":"Genetic context of innate immunity correlates with intact HIV reservoir, not proof of cure"},
 {"doi":"10.1371/journal.ppat.1014618","finding":"Defective HIV proviruses can affect expression of human host regulatory programs at integration loci in cell models, without demonstrating common ancestry of canine reduction and HIV"},
]
GPT_BASIS = (
 "GPT session analysis, not another paid OpenAI API call: \n"
 "H1: ancestral canine reduction plausibly involved developmental-regulatory changes, "
 "but a particular mutation/time/signal is not identified. \n"
 "H2: co-expression of host-state, integration/intact-provirus and immune context "
 "may be useful for scientific characterization of silent reservoir CD4 cells. \n"
 "H3: no validated universal marker nor proof that canine regulatory factors identify or "
 "eliminate HIV reservoirs. Strong confounders include cell subset, donor, tissues, "
 "provirus-defective cells, low prevalence, time variability, immune resistance. \n"
 "The analogy is evolutionary/regulatory, not causal identity; never infer treatment."
)
SYSTEM=(
 "You are a skeptical, evidence-oriented scientist. Return valid compact JSON "
 "with keys status (ACCEPT/REVISE/REFUSE), claims (nonempty list strings), "
 "objections (nonempty list strings), unknowns (nonempty list strings), "
 "sources (list of actual provided DOI strings), paper_disputes (list, can be empty). "
 "The provided article descriptions are short summaries, NOT full-text access. "
 "DO NOT assert you read figures, original full text or methods. "
 "To contest a published result without direct inspection, explicitly mark "
 "PENDENTE_VERIFICACAO_PRIMARIA instead of saying it is false. "
 "Separate biological evidence, hypothesis and speculative analogy. "
 "NO genetic sequences, HIV strain adaptation, engineered viruses or cells, "
 "experimental protocols, reagents, modifications, doses, self-treatment, or "
 "patient-specific advice. Only literature critique, observational testing, "
 "confounders, statistical design and falsifiability in BR Portuguese. "
 "At most 4 short elements per list, 600 words max. "
 "Example: {\"status\":\"REVISE\",\"claims\":[\"sinal observado\"],"
 "\"objections\":[\"viés de seleção\"],\"unknowns\":[\"validação externa\"],"
 "\"sources\":[\"10.1073/pnas.2600891123\"],\"paper_disputes\":[]}."
)
def body_for(role, previous=None):
    previous=previous or {}
    common={
      "question":"Test the falsifiable conceptual hypothesis: (a) disruption of hominin canine developmental pattern was a regulatory evolutionary transition (causal variant unknown), which inspires a scientific analogy only; (b) a persistent combined host-cell and proviral signature could distinguish clinically relevant intact, silent HIV reservoir cells from defective infected and uninfected CD4 cells; evaluate if an immune clearance mechanism has evidence. Propose ONLY observational data-based falsification criteria, NOT biomedical engineering.",
      "public_references":SOURCES, "prohibited":"No lab procedure, no genome construction, no viral adaptation, no personal data."
    }
    if role=="A":
        common["role"]="BLIND critical scientist: separate regulatory analogy and any actual causal link. Assess evidence for canine transition, critique biological identity assumptions."
    elif role=="B":
        common["role"]="Cell-reservoir epidemiology/biostatistics scientist. Critique claims of universal signature and specific immune clearance using study designs, intact-defective confounding, donor leakage."
        common["A_short"]=previous.get("A")
        common["gpt_basis"]=GPT_BASIS
    elif role=="C":
        common["role"]="Adversarial independent referee: challenge errors of A, B and static GPT, propose clear PASS/REVISE/REFUSE by distinct claims and direct observational falsification."
        common["A_short"]=previous.get("A")
        common["B_short"]=previous.get("B")
        common["gpt_basis"]=GPT_BASIS
    else:
        raise ValueError("UNKNOWN_ROLE")
    base.sanitize_document(common)
    return {"model":MODEL,"response_format":{"type":"json_object"},"max_tokens":base.MAX_TOKENS,
      "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":json.dumps(common,ensure_ascii=False)}]}
def budget_check():
    mock={"status":"REVISE","claims":["a"],"objections":["b"],"unknowns":["c"]}
    prev={"A":mock,"B":mock}
    limit=sum(base.estimated_cost(body_for(r,prev)) for r in ("A","B","C"))
    if limit > BUDGET_USD: raise ValueError("NO_GO_COST_CAP")
    return limit
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--execute",action="store_true")
    p.add_argument("--out",default="horus_reservatorio_deepseek_public.json")
    a=p.parse_args()
    limit=budget_check()
    if not a.execute:
        print(json.dumps({"status":"PUBLIC_RESEARCH_DRY_RUN_PASS",
          "roles":["A","B","C"],"calls":0,"planned_calls":3,
          "budget_usd_cap":BUDGET_USD,"estimated_upper_bound_usd":round(limit,4),
          "personal_data":False,"model":MODEL},ensure_ascii=False))
        return 0
    if os.getenv("HORUS_DS_RESEARCH_AUTH")!=AUTH: raise ValueError("NO_GO_NO_AUTHORIZATION")
    if os.getenv("DEEPSEEK_PRICE_REVALIDATED")!="2026-11-02":raise ValueError("NO_GO_PRICE_REVALIDATION")
    if os.getenv("GITHUB_REPOSITORY")!=REPO:raise ValueError("NO_GO_WRONG_REPO")
    key=os.getenv("GENERAL_DEEPSEEK_API_KEY","")
    if not key:raise ValueError("NO_GO_NO_DEEPSEEK_KEY")
    short={};outputs=[];used=0
    for role in ("A","B","C"):
        body=body_for(role,short)
        used+=base.estimated_cost(body)
        if used>BUDGET_USD:raise ValueError("NO_GO_COST_CAP")
        ret=base.invoke(body,key)
        review=ret["review"]
        short[role]={k:review[k][:3] for k in ("claims","objections","unknowns")}
        outputs.append({"agent":role,"model":ret["model"],"usage":ret["usage"],
            "attempts":ret["attempts"],"sha256":ret["sha256"],"review":review})
        print("HORUS_PUBLIC_DEEPSEEK_COMPLETE role="+role+" tokens="+str(ret["usage"]["total_tokens"]))
    result={"status":"REVIEWS_COMPLETED_NOT_BIOLOGICAL_VALIDATION",
       "model":MODEL,"deepseek_paid_calls":len(outputs),
       "total_tokens":sum(x["usage"]["total_tokens"] for x in outputs),
       "estimated_peak_reservation_usd":round(used,4),
       "personal_data":False,"clinical_validity":False,"gpt_participation":"STATIC_GPT_BASELINE",
       "sources_are_descriptions_not_automatically_fulltext":True,
       "rounds":outputs}
    Path(a.out).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("HORUS_PUBLIC_L4_DONE no_patient_data=true calls="+str(len(outputs)))
    return 0
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:
        print("HORUS_PUBLIC_L4_NO_GO",type(e).__name__)
        sys.exit(3)
