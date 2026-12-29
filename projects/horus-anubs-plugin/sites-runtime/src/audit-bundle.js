// Cross-source read-only provenance synthesis; inactive LAB candidate.
// Triangulates PubMed, ClinicalTrials.gov, and synthetic RefSNP with SHA-256 digests.
import { fetchPubMedById, fetchPubMedEvidence } from "./pubmed-metadata.js";
import { fetchTrialMetadata } from "./trial-metadata.js";
import { fetchRefSnpMetadata } from "./refsnp-metadata.js";

export async function sha256Hex(value) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  const bytes = new TextEncoder().encode(text);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
}

export async function buildAuditBundle(input, fetchImpl = globalThis.fetch) {
  const { pmid, pubmed_query, nct_id, trial_query, rsid, data_classification } = input || {};
  if (!pmid && !pubmed_query && !nct_id && !trial_query && !rsid) {
    throw new Error("AUDIT_BUNDLE_EMPTY_INPUT");
  }
  if (rsid && data_classification !== "synthetic") {
    throw new Error("HÓRUS v0.2-lab is SANDBOX_ONLY. Real genomic data are blocked; set data_classification='synthetic' for synthetic rsIDs.");
  }

  const auditFlags = new Set(["NO_CLINICAL_INTERPRETATION"]);
  const sourceDigests = {};
  let bibliographicEvidence = null;
  let registryEvidence = null;
  let referenceVariants = null;

  if (pmid) {
    bibliographicEvidence = await fetchPubMedById(pmid, fetchImpl);
  } else if (pubmed_query) {
    bibliographicEvidence = await fetchPubMedEvidence(pubmed_query, 3, fetchImpl);
  }
  if (bibliographicEvidence) {
    sourceDigests.pubmed_sha256 = await sha256Hex(bibliographicEvidence.articles);
    for (const a of bibliographicEvidence.articles) {
      if (a.editorial_status === "RETRACTED") auditFlags.add("RETRACTION_DETECTED");
      if (a.editorial_status === "EXPRESSION_OF_CONCERN") auditFlags.add("EXPRESSION_OF_CONCERN_DETECTED");
      if (a.editorial_status === "HAS_ERRATUM") auditFlags.add("ERRATUM_DETECTED");
      if (a.authors_truncated === true) auditFlags.add("AUTHORS_TRUNCATED_AT_CAP");
    }
  }

  if (nct_id || trial_query) {
    registryEvidence = await fetchTrialMetadata({ nct_id, query: trial_query, page_size: 3 }, fetchImpl);
    sourceDigests.clinicaltrials_sha256 = await sha256Hex(registryEvidence.studies);
    for (const s of registryEvidence.studies) {
      if (s.overall_status === "COMPLETED" && s.has_results === false) {
        auditFlags.add("COMPLETED_TRIAL_WITHOUT_RESULTS");
      }
    }
  }

  if (rsid) {
    const rec = await fetchRefSnpMetadata(rsid, fetchImpl);
    referenceVariants = [rec];
    sourceDigests.refsnp_sha256 = await sha256Hex(referenceVariants);
    if (Array.isArray(rec.assemblies_observed) && rec.assemblies_observed.length > 1) {
      auditFlags.add("MULTIPLE_GENOME_ASSEMBLIES_PRESENT");
    }
  }

  return {
    mode: "SANDBOX_ONLY",
    stored: false,
    bibliographic_evidence: bibliographicEvidence,
    registry_evidence: registryEvidence,
    reference_variants: referenceVariants,
    audit_flags: [...auditFlags],
    source_digests: sourceDigests,
    provenance: {
      source: "HÓRUS ANUBS Cross-Source Provenance Engine",
      retrieved_at: new Date().toISOString(),
      method: "parallel read-only public metadata triangulation with SHA-256 source digests",
      version: "0.2.0-lab.1"
    },
    confidence: "public_metadata_provenance_only"
  };
}
