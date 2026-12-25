"""Incremental C9 host-only staging; preserves C2--C8.

No upstream requests, credentials, grants, enrollment, messages or learning.
The pinned bytes are a sanitized plugin receipt, not raw Crossref HTTP bytes;
the separate SciELO editorial web cross-check is not a plugin observation.
"""
from hashlib import sha256
from pathlib import Path
import json
from core.micelio_fontes_stage35 import _read_host, _require, _stores

MISSION = "GENERAL-FONTES-MICELIO-20261225-C9"
DOC = "micelio-fontes-public-observations-20261225-c9"
DIGEST = "46ba6759c3202eb7242e107dc69879f89e319294da0e4ac7d052f309787f3a45"
COUNT = 1
SIZE = 2988
REF = "sha256:" + DIGEST
DOI = "10.1590/es.288714"
PREPRINT = "10.1590/SciELOPreprints.11423"


def verify_c9(raw):
    _require(type(raw) is bytes and len(raw) == SIZE
             and sha256(raw).hexdigest() == DIGEST)
    row = json.loads(raw)
    _require(type(row) is dict and set(row) == {
        "schema","mission","scope","executor","classification","bound",
        "independent_review","paid_model_calls","observations","editorial_crosscheck","limitations"}
        and row["schema"] == "general.fontes.observation.v1")
    _require(row["mission"] == MISSION and row["scope"] == "GENERAL_LAB_ONLY"
             and row["classification"] == "OBSERVATION_UNVERIFIED_BY_HOST"
             and row["executor"] == "CHATGPT_PLUGIN_TEMPORARIO"
             and row["bound"] is False and row["independent_review"] is False
             and type(row["paid_model_calls"]) is int and row["paid_model_calls"] == 0
             and type(row["observations"]) is list and len(row["observations"]) == COUNT)
    obs = row["observations"][0]
    _require(type(obs) is dict and set(obs) == {
        "tool","source","observed_at","http_status","reported_sha256",
        "raw_http_sha256_recomputed","result"})
    result = obs["result"]
    _require(type(result) is dict and set(result) == {
        "ok","scope","bytes","doi","title","journal_raw","type","year","authors",
        "authors_provenance","fulltext_verified","retraction_status","license_status"})
    _require(obs["tool"] == "crossref_doi"
             and obs["source"] == "https://api.crossref.org/works/10.1590%2Fes.288714"
             and obs["observed_at"] == "2026-12-25T16:34:10.058Z"
             and type(obs["http_status"]) is int and obs["http_status"] == 200
             and obs["reported_sha256"] == "b616d96ad2142e6049617e4576f845b24f82818a03594dec98e96c5235d1a604"
             and obs["raw_http_sha256_recomputed"] is False
             and result["ok"] is True and result["scope"] == "public_metadata_only"
             and type(result["bytes"]) is int and result["bytes"] == 17057
             and result["doi"] == DOI and result["type"] == "journal-article"
             and type(result["year"]) is int and result["year"] == 2025
             and result["title"] == "EDUCAÇÃO DIGITAL E RECONFIGURAÇÃO DO TRABALHO DOCENTE"
             and result["journal_raw"] == "Educação &amp; Sociedade"
             and result["authors"] == [{"given": "Allan Kenji", "family": "Seki"}]
             and result["authors_provenance"] == "Crossref plugin metadata observation"
             and result["fulltext_verified"] is False
             and result["retraction_status"] == "not_determined"
             and result["license_status"] == "not_determined_from_plugin_observation")
    editorial = row["editorial_crosscheck"]
    _require(type(editorial) is dict and set(editorial) == {
        "kind","source","source_record","counted_as_plugin_observation",
        "http_status","reported_sha256","raw_bytes","doi","journal_display",
        "authors_display","authors_provenance","year","volume","publication_date",
        "license_editorial_claim","license_verified","fulltext_verified","related_preprint"})
    related = editorial["related_preprint"]
    _require(type(related) is dict and set(related) == {
        "doi","date","relationship","counted_as_plugin_observation","counted_as_independent_study"})
    _require(editorial["kind"] == "prior_web_editorial_metadata_crosscheck"
             and editorial["source_record"] == "https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-8069519991"
             and editorial["source"] == "https://new.scielo.br/j/es/a/7Vdn3TMZFLWvyPZBdWBPn6z/?format=html&ilang=pt_BR&lang=pt"
             and editorial["counted_as_plugin_observation"] is False
             and all(editorial[k] is None for k in ("http_status","reported_sha256","raw_bytes"))
             and editorial["doi"] == DOI and editorial["journal_display"] == "Educação & Sociedade"
             and editorial["authors_display"] == ["Allan Kenji Seki"]
             and editorial["authors_provenance"] == "prior SciELO editorial web metadata noted in source_record"
             and type(editorial["year"]) is int and editorial["year"] == 2025
             and type(editorial["volume"]) is int and editorial["volume"] == 46
             and editorial["publication_date"] == "2025-11-14"
             and editorial["license_editorial_claim"] == "CC Attribution stated on editorial page; not inferred from Crossref or independently verified"
             and editorial["license_verified"] is False and editorial["fulltext_verified"] is False
             and related["doi"] == PREPRINT and related["doi"].lower() != DOI
             and related["date"] == "2025-03-17"
             and related["relationship"] == "distinct preprint identifier reported by editorial page"
             and related["counted_as_plugin_observation"] is False
             and related["counted_as_independent_study"] is False)
    limits = row["limitations"]
    _require(type(limits) is dict and set(limits) == {
        "plugin_observation_count","editorial_crosscheck_count","fulltext_verified",
        "retraction_status","crossref_raw_http_hash_reported_only",
        "editorial_raw_http_evidence_available","metadata_is_not_study_eligibility_or_effectiveness_evidence",
        "preprint_not_independent_study","host_stage_does_not_establish_binding_delivery_learning_or_review"})
    _require(type(limits["plugin_observation_count"]) is int
             and limits["plugin_observation_count"] == COUNT
             and type(limits["editorial_crosscheck_count"]) is int
             and limits["editorial_crosscheck_count"] == 1
             and limits["fulltext_verified"] is False
             and limits["retraction_status"] == "not_determined"
             and limits["crossref_raw_http_hash_reported_only"] is True
             and limits["editorial_raw_http_evidence_available"] is False
             and limits["metadata_is_not_study_eligibility_or_effectiveness_evidence"] is True
             and limits["preprint_not_independent_study"] is True
             and limits["host_stage_does_not_establish_binding_delivery_learning_or_review"] is True)
    return {"mission_id": MISSION, "scope": "GENERAL_LAB_ONLY",
            "sha256": DIGEST, "reference": REF, "observations": COUNT,
            "editorial_crosschecks": 1, "editorial_counted_as_plugin_observation": False,
            "raw_http_sha256_recomputed": False, "fulltext_verified": False,
            "retraction_status": "not_determined", "license_verified": False,
            "preprint_counted_as_independent_study": False,
            "content_integrity": True, "historical_identity_bound": False,
            "delivery_verified": False, "learning_verified": False,
            "independent_review": False, "provider_calls": 0}


def stage_c9(store, checkpoint, receipt_path):
    _stores(store, checkpoint)
    with Path(receipt_path).open("rb") as f:
        raw = f.read(SIZE + 1)
    verify_c9(raw)
    _require(store.put(raw) == REF and _read_host(store, REF) == raw)
    _require(checkpoint.record_verified(DOC, DIGEST, 1, COUNT, raw) == DIGEST)
    return recover_c9(store, checkpoint)


def recover_c9(store, checkpoint):
    _stores(store, checkpoint)
    raw = _read_host(store, REF)
    result = verify_c9(raw)
    _require(checkpoint.verify_receipt(DOC, DIGEST, 1, COUNT, raw))
    return dict(result, host_recovery_verified=True)
