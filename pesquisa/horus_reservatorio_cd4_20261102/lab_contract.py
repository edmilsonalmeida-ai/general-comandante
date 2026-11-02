#!/usr/bin/env python3
"""HÓRUS SUPERTEST L4: regras puras para planejar pesquisa sobre reservatório CD4.
Não analisa biologia de sequências virais nem usa dados reais ou rede.
"""
import hashlib
import json
import os
from collections import Counter

REPOSITORY = "edmilsonalmeida-ai/general-comandante"
SCHEMA = "horus-reservoir-cd4-synthetic-v1"
STUDIES = {
 "MAN2025": {"doi": "10.1371/journal.ppat.1012822", "geo": "GSE260588", "class": "peer_reviewed", "scope": "abortive_or_elongated_RNA"},
 "FERREIRA2026": {"doi": "10.1038/s41586-026-10298-w", "geo": "GSE303197", "class": "peer_reviewed", "scope": "reservoir_clones"},
 "BUTTA2026": {"doi": "10.1038/s41467-026-74551-6", "geo": "GSE309709", "class": "peer_reviewed", "scope": "nonproductive_model"},
 "LI2025": {"doi": "10.1016/j.cub.2024.11.027", "geo": None, "class": "peer_reviewed", "scope": "dental_analogy_only"},
}
INFECTION = {"intact_confirmed", "defective_confirmed", "no_evidence_detected", "unresolved"}
TRANSCRIPTION = {"abortive", "elongated", "undetected", "not_assayed"}
SUBTYPE = {"TSCM", "TCM", "TEM", "OTHER_CD4"}
PROVIRUS = {"intact", "defective", "no_evidence", "not_measured"}
FIELDS = {"study", "donor", "cell", "subtype", "infection", "transcription", "provirus"}
SENSITIVE = ("cpf", "patient", "paciente", "senha", "token", "clinical_history",
             "medical_record", "genotype", "dna_raw", "real_name", "school_record")
class Blocked(ValueError):
    pass

def validate_environment(repo=None):
    r = repo if repo is not None else os.environ.get("GITHUB_REPOSITORY", "")
    if r not in ("", REPOSITORY):
        raise Blocked("NO_GO_CROSS_REPOSITORY")
    return "GENERAL_ONLY"

def validate_rows(rows):
    if not isinstance(rows, list) or len(rows) > 1000:
        raise Blocked("INVALID_DATASET")
    seen = set()
    clean = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise Blocked("FIELD_SCHEMA_OR_PII")
        raw = json.dumps(row, sort_keys=True)
        if any(b in raw.lower() for b in SENSITIVE):
            raise Blocked("SENSITIVE_DATA")
        study, donor, cell = row["study"], row["donor"], row["cell"]
        if study not in STUDIES or not all(isinstance(v, str) and
                v.startswith("SYN-") and 5 <= len(v) <= 48 and
                v.replace("-", "").replace("_", "").isalnum()
                for v in (donor, cell)):
            raise Blocked("NOT_SYNTHETIC")
        if any(row[k] not in allowed for k, allowed in (
            ("subtype", SUBTYPE), ("infection", INFECTION),
            ("transcription", TRANSCRIPTION), ("provirus", PROVIRUS))):
            raise Blocked("INVALID_PHENOTYPE")
        if row["infection"] == "intact_confirmed" and row["provirus"] != "intact":
            raise Blocked("INFERRED_INTACT_WITHOUT_ASSAY")
        if row["infection"] == "defective_confirmed" and row["provirus"] != "defective":
            raise Blocked("INFERRED_DEFECTIVE_WITHOUT_ASSAY")
        if row["infection"] == "no_evidence_detected" and row["provirus"] != "no_evidence":
            raise Blocked("NEGATIVE_ASSAY_NOT_EQUAL_NOT_INFECTED")
        if row["infection"] == "unresolved" and row["provirus"] in ("intact", "defective"):
            raise Blocked("UNRESOLVED_CANNOT_CONTRADICT_MEASURED_PROVIRUS")
        ident = (study, donor, cell)
        if ident in seen:
            raise Blocked("DUPLICATED_CELL")
        seen.add(ident)
        clean.append(dict(row))
    return clean

def split_provenance(train, validation):
    train = validate_rows(train)
    validation = validate_rows(validation)
    if not train or not validation:
        raise Blocked("EMPTY_PARTITION")
    donor_train = {(x["study"], x["donor"]) for x in train}
    donor_val = {(x["study"], x["donor"]) for x in validation}
    if donor_train & donor_val:
        raise Blocked("SAME_DONOR_LEAKAGE")
    cell_train = {(x["study"], x["cell"]) for x in train}
    cell_val = {(x["study"], x["cell"]) for x in validation}
    if cell_train & cell_val:
        raise Blocked("SAME_CELL_LEAKAGE")
    if {x["study"] for x in train} & {x["study"] for x in validation}:
        # Transparently name donor-held-out versus study-held-out.
        return "DONOR_HELD_OUT_NOT_EXTERNAL_STUDY"
    return "INDEPENDENT_STUDY_HELD_OUT"

def source_gate(doi, reviewed_methods=False, reviewed_results=False,
                supplementary_examined=False, counterevidence=None, repudiates=False):
    if not isinstance(doi, str) or doi not in {v["doi"] for v in STUDIES.values()}:
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    if not (reviewed_methods and reviewed_results):
        return "PENDENTE_VERIFICACAO_PRIMARIA"
    if repudiates:
        if not isinstance(counterevidence, list) or not counterevidence:
            return "PENDENTE_CONTRAPROVA"
        return "CONTESTACAO_DOCUMENTADA_AGUARDA_VALIDACAO_INDEPENDENTE"
    if not supplementary_examined:
        return "RESULTADO_PRIMARIO_LIDO_SUPLEMENTO_PENDENTE"
    return "RESULTADO_PRIMARIO_LIDO_NAO_HOMOLOGADO"

def receipt(rows):
    validate_environment()
    clean = validate_rows(rows)
    counts = dict(sorted(Counter(x["infection"] for x in clean).items()))
    safe = json.dumps(clean, sort_keys=True, separators=(",", ":"))
    return {
        "schema": SCHEMA, "environment": "GENERAL_ONLY",
        "classification": "SYNTHETIC_ONLY", "rows": len(clean),
        "labels": counts, "dataset_sha256": hashlib.sha256(safe.encode()).hexdigest(),
        "safe_for_clinical_decisions": False, "scientific_homologation": False,
        "no_primary_assay_performed": True, "no_cross_project_data": True
    }

def main():
    demo = [
        {"study":"MAN2025","donor":"SYN-D01","cell":"SYN-C01",
         "subtype":"TCM","infection":"unresolved","transcription":"abortive",
         "provirus":"not_measured"},
        {"study":"FERREIRA2026","donor":"SYN-D02","cell":"SYN-C02",
         "subtype":"TEM","infection":"intact_confirmed","transcription":"undetected",
         "provirus":"intact"},
        {"study":"BUTTA2026","donor":"SYN-D03","cell":"SYN-C03",
         "subtype":"TSCM","infection":"no_evidence_detected","transcription":"undetected",
         "provirus":"no_evidence"}
    ]
    print(json.dumps({"status":"HORUS_RESEARCH_CONTRACT_PASS", "receipt":receipt(demo)},
                     ensure_ascii=False, sort_keys=True))
if __name__ == "__main__":
    main()
