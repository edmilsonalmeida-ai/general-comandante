#!/usr/bin/env python3
"""HÓRUS | Micélio G0: acesso verificável a artigos experimentais PRIMÁRIOS.
Somente literatura pública; registry fixo; não busca documentos pessoais.
Não interpreta automaticamente um ensaio como verdadeiro/falso.

MELHORIA FUTURA (2026-11-03):
- Adicionar cache local opcional (.cache/jats_<pmcid>.xml) com hash verificado
  quando o fetch XML funcionar, para reduzir dependência de disponibilidade
  momentânea da API Europe PMC.
- Fallback controlado para PMC HTML público quando XML falhar, registrando
  explicitamente o caminho e o hash do conteúdo obtido.
"""
import argparse
import hashlib
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_XML_BYTES = 2_000_000
MAX_SNIPPET_CHARS = 650
APPROVED = {
    "10.1016/j.ydbio.2009.07.015": "PMC2752344",  # Chen et al., odontogênese WNT
    "10.1038/nature08200": "PMC2872475",  # Keele et al., SIVcpz
    "10.1371/journal.ppat.1010354": "PMC8939789",  # Barbian et al., WNT HIV
    "10.1073/pnas.2116630118": "PMC8670482",  # Suwa et al., caninos fósseis
    "10.1016/j.cub.2024.11.027": "PMC11789201",  # Li et al., morfologia dental
}

def local(tag):
    return tag.rsplit("}", 1)[-1]

def sections(root, targets):
    found = []
    for sec in root.iter():
        if local(sec.tag) != "sec":
            continue
        title = " ".join("".join(t.itertext()) for t in sec if local(t.tag) == "title").lower()
        if not any(word in title for word in targets):
            continue
        paragraphs = [" ".join("".join(p.itertext()).split()) for p in sec.iter()
                      if local(p.tag) == "p"]
        material = " ".join(p for p in paragraphs if p)
        if material:
            found.append(material[:MAX_SNIPPET_CHARS])
    return found[:2]

def fetch_primary(doi, opener=None):
    if doi not in APPROVED:
        raise ValueError("DOI_NOT_ALLOWLISTED")
    pmcid = APPROVED[doi]
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/" + pmcid + "/fullTextXML"
    opener = opener or urllib.request.urlopen
    try:
        with opener(url, timeout=25) as resp:
            raw = resp.read(MAX_XML_BYTES + 1)
        if len(raw) > MAX_XML_BYTES:
            raise ValueError("SOURCE_TOO_LARGE")
        root = ET.fromstring(raw)
        observed = set()
        for el in root.iter():
            if local(el.tag) == "article-id" and el.attrib.get("pub-id-type") == "doi":
                observed.add((el.text or "").strip().lower())
        if doi.lower() not in observed:
            raise ValueError("SOURCE_DOI_MISMATCH")
        method = sections(root, ("method", "material", "experimental", "study design"))
        result = sections(root, ("result", "finding", "outcome"))
        return {
            "doi": doi, "pmcid": pmcid, "url": url,
            "retrieval": "FULL_TEXT_JATS_RETRIEVED",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "methods_excerpt": method,
            "results_excerpt": result,
            "supplement_reviewed": False,
            "source_access": "METHODS_AND_RESULTS_RETRIEVED" if method and result
                            else "FULL_TEXT_SECTIONS_INCOMPLETE",
            "is_independent_methodological_audit": False
        }
    except (OSError, ValueError, ET.ParseError):
        return {
            "doi": doi, "pmcid": pmcid, "url": url,
            "retrieval": "UNAVAILABLE",
            "source_access": "NOT_VERIFIED",
            "supplement_reviewed": False,
            "is_independent_methodological_audit": False
        }

def build_packet(dois=None, opener=None):
    dois = list(APPROVED) if dois is None else dois
    if not isinstance(dois, list) or len(dois) > len(APPROVED):
        raise ValueError("UNSAFE_SOURCE_COUNT")
    if len(set(dois)) != len(dois) or any(d not in APPROVED for d in dois):
        raise ValueError("UNSAFE_DOI")
    studies = [fetch_primary(d, opener) for d in dois]
    return {
        "schema": "horus-primary-evidence-gate-v1",
        "classification": "PUBLIC_RESEARCH_ONLY",
        "repo_isolation": "GENERAL_HORUS_ONLY",
        "sources": studies,
        "verified_fulltext_count": sum(
            s["source_access"] == "METHODS_AND_RESULTS_RETRIEVED" for s in studies),
        "scientific_homologation": False
    }

def evaluate_dispute(dispute, packet):
    """Um dado primário contestado não pode ser recusado SEM inspeção do ensaio.
    Retorna status, NUNCA interpreta automaticamente qualidade/verdade do estudo.
    """
    if not isinstance(dispute, dict) or not isinstance(packet, dict):
        raise ValueError("INVALID_DOCUMENT")
    doi = dispute.get("doi")
    if doi not in APPROVED:
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    if dispute.get("kind") == "UNSUPPORTED_EXTRAPOLATION":
        return "CRITICA_DE_EXTRAPOLACAO_NAO_REFUTA_O_ARTIGO"
    if dispute.get("kind") not in ("DENIAL_OF_PUBLISHED_RESULT", "CRITIQUE_OF_INTERPRETATION"):
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    matching = [s for s in packet.get("sources", []) if s.get("doi") == doi]
    if not matching or matching[0].get("source_access") != "METHODS_AND_RESULTS_RETRIEVED":
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    # Acesso aos métodos/resultados é condição NECESSÁRIA, nunca prova de que a crítica procede.
    if not all(isinstance(dispute.get(k), str) and len(dispute[k].strip()) >= 12
               for k in ("method_assessment", "result_assessment", "limitation_assessment")):
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    if dispute.get("kind") == "CRITIQUE_OF_INTERPRETATION":
        return "CRITICA_INTERPRETATIVA_DOCUMENTADA_AGUARDA_REVISOR"
    if not isinstance(dispute.get("counter_evidence_doi"), list):
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    # Mesmo com fonte lida, não autoriza automaticamente invalidar o estudo.
    return "CONTESTACAO_DOCUMENTADA_AGUARDA_VALIDACAO_INDEPENDENTE"

def annotate_agent_review(review, packet):
    """Preserva a opinião original do modelo, nunca a converte em refutação validada."""
    out = {"raw_model_status": review.get("status"), "paper_disputes": [],
           "independent_scientific_validation": False}
    disputes = review.get("paper_disputes", [])
    if not isinstance(disputes, list):
        disputes = []
    for d in disputes[:20]:
        out["paper_disputes"].append({
            "doi": d.get("doi"), "gate_status": evaluate_dispute(d, packet)
        })
    if review.get("status") == "REFUSE" and not disputes:
        out["refusal_meaning"] = "RECUSA_DE_ACEITAR_INFERENCIA_NAO_REFUTACAO_DE_ARTIGO"
    return out

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--out", default="primary_sources_public.json")
    a = p.parse_args()
    if not a.fetch:
        print(json.dumps({"status": "NO_NETWORK_DRY_RUN", "approved_sources": len(APPROVED)}))
        return 0
    packet = build_packet()
    Path(a.out).write_text(json.dumps(packet, indent=2, ensure_ascii=False),
                           encoding="utf-8")
    print(json.dumps({"status": "PRIMARY_SOURCE_PACKET_CREATED",
        "sources": len(packet["sources"]), "verified": packet["verified_fulltext_count"],
        "not_verified": len(packet["sources"]) - packet["verified_fulltext_count"],
        "scientific_homologation": False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
