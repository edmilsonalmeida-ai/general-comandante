#!/usr/bin/env python3
"""SUPERLAB G7: comparison of host evolution, viral host switching and transposon co-option.
PUBLIC SCIENCE ONLY. No clinical/genomic personal input. No viral sequences or wet-lab methods.
One authorized batch: two DeepSeek-V4-Pro calls at most; fail-closed on sources and cost.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

API = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-pro"
PRICE_INPUT = 1.32 / 1_000_000
PRICE_OUTPUT = 3.96 / 1_000_000
MAX_TOKENS = 4096
BUDGET_USD = 0.20
AUTH = "HORUS_GENERAL_PUBLIC_COMPARISON_20261102_ONCE"
REPO = "edmilsonalmeida-ai/general-comandante"
SOURCES = [
    ("10.1073/pnas.2116630118", "PMC8670482", "Suwa2021", "canine_fossils"),
    ("10.1016/j.chom.2013.06.002", "PMC3733229", "Etienne2013", "siv_gene_loss"),
    ("10.1016/j.chom.2009.10.004", "PMC2779047", "Sauter2009", "viral_host_switch"),
    ("10.1371/journal.pgen.1006380", "PMC5065162", "Nishihara2016", "transposable_palate"),
    ("10.7554/eLife.93316", "PMC12077880", "Warren2025", "host_cd4_selection"),
    ("10.1128/JVI.01905-17", "PMC5790958", "Sato2018", "host_switch_model"),
]
REQUIRED = {"Nishihara2016", "Warren2025"}  # only OA full text verified in GH hosted G7 run; other 4 remain PENDING
QUESTION = (
    "Hipotese: o processo que transformou a denticao canina homininea usou o mesmo "
    "padrao ou mecanismo especifico que permitiu a passagem SIV de primatas nao humanos "
    "para humanos? Compare tres graus: analogia evolutiva geral, identidade "
    "molecular e contribuicao de retroelementos ancestrais. "
    "Nao confunda perda de vpx em SIVcpz (macaco para chimpanze) com "
    "adaptacao de Vpu/tetherin em HIV-1 grupo M (chimpanze para humano), "
    "nem TE no palato com ERV no dente. Fossil ~4,4 Ma versus HIV-1 ~seculo XX. "
    "Nao afirme um gene/mutacao de canino ancestral identificado. "
    "Em artigo de infeccao, 'canine cell' pode significar celula de cachorro, nao dente. "
    "Nao sugerir intervencoes, experimentos com virus nem estrategia de infeccao."
)
SYS = (
    "Voce e cientista revisor. Saida APENAS um JSON compacto, portugues, "
    "chaves verdict (ANALOGIA_APENAS / IDENTIDADE_DEMONSTRADA / NAO_VERIFICADO), "
    "evidence (lista <=5), counterevidence (lista <=5), "
    "falsifiable_predictions (lista <=4 conceituais, SEM instrucoes de laboratorio), "
     "missing_data (lista <=4), source_do_is (lista de DOI). "
    "Verifique minuciosamente os trechos originais recebidos; nao alegue "
    "ter visto figuras/suplementos quando nao enviados. "
    "Em 250 palavras ou menos. Nao invente dados, resultados nem causalidade. "
    "Um resultado experimental nao pode ser negado sem avaliar o metodo. "
    "Exemplo: {\"verdict\":\"ANALOGIA_APENAS\",\"evidence\":[],"
    "\"counterevidence\":[],\"falsifiable_predictions\":[],"
    "\"missing_data\":[],\"source_do_is\":[]}."
)
BLOCKED = ("cpf:", "paciente:", "senha:", "secret", "api_key", "dados_brutos",
           "genotipo pessoal", "prontuario", "c:\\users\\", "/mnt/data/",
           "coordia", "omega_escolar")
def tag(el):
    return el.tag.rsplit("}", 1)[-1]
def extract(root, headings):
    passages = []
    for section in root.iter():
        if tag(section) != "sec":
            continue
        titles = " ".join("".join(x.itertext()) for x in section if tag(x) == "title").lower()
        if not any(h in titles for h in headings):
            continue
        texts = [" ".join("".join(p.itertext()).split()) for p in section.iter()
                 if tag(p) == "p"]
        if texts:
            passages.append(" ".join(texts)[:480])
    return passages[:1]
def source(urlopen, doi, pmcid, label, domain):
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
    base = {"doi": doi, "pmcid": pmcid, "label": label, "domain": domain,
            "url": url, "access": "PENDENTE_VERIFICACAO_PRIMARIA",
            "supplements_checked": False}
    try:
        with urlopen(url, timeout=25) as resp:
            raw = resp.read(2_000_001)
        if len(raw) > 2_000_000:
            return base
        root = ET.fromstring(raw)
        observed = [(x.text or "").strip().lower() for x in root.iter()
                    if tag(x) == "article-id" and x.attrib.get("pub-id-type") == "doi"]
        if doi.lower() not in observed:
            base["mismatch"] = True
            return base
        methods = extract(root, ("method", "material", "experimental procedure", "study design"))
        results = extract(root, ("result", "finding"))
        base["sha256_original_xml"] = hashlib.sha256(raw).hexdigest()
        base["methods_excerpt"] = methods
        base["results_excerpt"] = results
        if methods and results:
            base["access"] = "METHODS_RESULTS_READABLE"
        return base
    except (ValueError, ET.ParseError, OSError) as err:
        base["error_type"] = type(err).__name__
        return base
def packet(urlopen=urllib.request.urlopen):
    p = [source(urlopen, *q) for q in SOURCES]
    valid = {x["label"] for x in p if x["access"] == "METHODS_RESULTS_READABLE"}
    return {"schema": "HORUS_G7_PRIMARY_1", "domain": "GENERAL_HORUS_ONLY",
            "public_only": True, "sources": p, "valid_count": len(valid),
            "required_access": sorted(REQUIRED), "pending_fulltext": sorted({x["label"] for x in p if x["access"] != "METHODS_RESULTS_READABLE"}), "ready_for_paid": REQUIRED <= valid,
            "scientific_homologation": False}
def safe_json(v):
    s = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    if len(s.encode("utf-8")) > 14000 or any(z in s.lower() for z in BLOCKED):
        raise ValueError("NO_GO_INPUT")
    return s
def check_review(v):
    if not isinstance(v, dict) or v.get("verdict") not in (
            "ANALOGIA_APENAS", "IDENTIDADE_DEMONSTRADA", "NAO_VERIFICADO"):
        raise ValueError("NO_GO_SCHEMA")
    for k in ("evidence", "counterevidence", "falsifiable_predictions",
              "missing_data", "source_do_is"):
        if not isinstance(v.get(k), list) or any(not isinstance(x, str) for x in v[k]):
            raise ValueError("NO_GO_SCHEMA")
    return v
def estimated_reserve(s):
    # Upper-bound reserve: 1 UTF-8 byte = 1 input token, plus all output tokens.
    return len(s.encode("utf-8")) * PRICE_INPUT + MAX_TOKENS * PRICE_OUTPUT
def messages(p, first=None):
    compact = [{k: x[k] for k in (
        "doi", "label", "domain", "access", "methods_excerpt", "results_excerpt")
        if k in x} for x in p["sources"]]
    user = {"question": QUESTION, "primary_studies": compact,
            "limitations": "The snippets exclude raw figures and supplementary files."}
    if first is not None:
        user["other_agent_review"] = first
        user["assignment"] = "B: detecte falhas do agente A e contrarie identificacoes moleculares sem evidencia."
    else:
        user["assignment"] = "A: investigue analogia e sequencia evolutiva com as evidencias originais."
    return {"model": MODEL, "reasoning_effort": "low",
            "max_tokens": MAX_TOKENS, "response_format": {"type": "json_object"},
            "stream": False, "messages": [{"role": "system", "content": SYS},
                                          {"role": "user", "content": safe_json(user)}]}
def run_review(p, request=None):
    verified = {x.get("label") for x in p.get("sources", [])
                if x.get("access") == "METHODS_RESULTS_READABLE"
                and isinstance(x.get("sha256_original_xml"), str)
                and len(x["sha256_original_xml"]) == 64}
    if (not p.get("ready_for_paid") or p.get("domain") != "GENERAL_HORUS_ONLY"
            or not REQUIRED <= verified):
        raise ValueError("NO_GO_PRIMARY_ACCESS")
    if os.getenv("HORUS_G7_AUTH") != AUTH or os.getenv("GITHUB_REPOSITORY") != REPO:
        raise ValueError("NO_GO_AUTH")
    if os.getenv("DEEPSEEK_PRICE_REVALIDATED") != "2026-11-02":
        raise ValueError("NO_GO_PRICE_DATE")
    key = os.getenv("GENERAL_DEEPSEEK_API_KEY", "")
    if not key:
        raise ValueError("NO_GO_NO_API_KEY")
    reviews, reserve, usage = [], 0., []
    for i in range(2):
        first = reviews[0]["review"] if i else None
        body = messages(p, first)
        raw = safe_json(body).encode()
        projected = estimated_reserve(raw.decode())
        if reserve + projected > BUDGET_USD:
            raise ValueError("NO_GO_COST_CAP")
        reserve += projected
        req = urllib.request.Request(API, raw, method="POST",
            headers={"Authorization": "Bearer "+key, "Content-Type": "application/json"})
        requester = request or urllib.request.urlopen
        with requester(req, timeout=120) as resp:
            data = resp.read(200_001)
        if len(data) > 200_000:
            raise ValueError("NO_GO_RESPONSE_TOO_LARGE")
        reply = json.loads(data)
        text = reply["choices"][0]["message"]["content"]
        doc = check_review(json.loads(text))
        if doc["verdict"] == "IDENTIDADE_DEMONSTRADA":
            # No agent can auto-homologate causal molecular identity.
            doc["verdict"] = "NAO_VERIFICADO"
            doc["identity_assertion_blocked"] = True
        reviews.append({"role": "A" if i == 0 else "B", "review": doc,
                       "response_sha256": hashlib.sha256(text.encode()).hexdigest()})
        u = reply.get("usage", {})
        usage.append({"total_tokens": u.get("total_tokens"),
                      "model": reply.get("model"), "attempts": 1})
        print(f"HORUS_G7_MODEL_PASS role={i+1} tokens={u.get('total_tokens','unknown')}")
    return {"status": "G7_LAB_REVIEWS_COMPLETED", "primary_access_limit": "TWO_OPEN_ACCESS_PRIMARY_TEXTS_OTHER_FOUR_NOT_RETRIEVED", "source_hashes": [
        {"doi": x["doi"], "sha256": x.get("sha256_original_xml"),
         "access": x["access"]} for x in p["sources"]],
        "studies_verified_fulltext_sections": p["valid_count"], "model_calls": 2,
        "estimated_budget_reservation_usd": round(reserve, 5), "usage": usage,
        "reviews": reviews, "scientific_homologation": False,
        "claim_of_identical_causal_mutation": "NOT_DEMONSTRATED",
        "data_classification": "PUBLIC_ONLY", "project": "GENERAL_HORUS_ONLY"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--out", default="horus_g7_public_packet.json")
    ap.add_argument("--sources", default="horus_g7_primary_sources.json")
    args = ap.parse_args()
    if not args.fetch and not args.execute:
        print(json.dumps({"status": "G7_DRY_RUN", "calls": 0, "sources": len(SOURCES),
                          "budget_cap_usd": BUDGET_USD}))
        return 0
    p = packet() if args.fetch else json.loads(Path(args.sources).read_text(encoding="utf-8"))
    if args.fetch:
        Path(args.sources).write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": "G7_PUBLIC_SOURCES_FETCH", "valid": p["valid_count"],
                          "ready_for_paid": p["ready_for_paid"], "calls": 0}))
    if args.execute:
        result = run_review(p)
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("HORUS_G7_DONE model_calls=2 scientific_homologation=false")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("HORUS_G7_NO_GO", type(error).__name__)
        sys.exit(3)
