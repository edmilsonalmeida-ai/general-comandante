import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { fetchTrialMetadata } from "./trial-metadata.js";
import { fetchPubMedEvidence } from "./pubmed-metadata.js";
import { fetchRefSnpMetadata } from "./refsnp-metadata.js";
import { buildAuditBundle } from "./audit-bundle.js";
import { normalizeTimeline } from "../../timeline-dates.js";

const VERSION = "0.2.0-lab.1";
const NAME = "horus-anubs-workbench";
const reply = (text, structuredContent = {}) => ({ content: [{ type: "text", text }], structuredContent });
const syntheticOnly = value => {
  if (value !== "synthetic") throw new Error("HÓRUS v0.2-lab is SANDBOX_ONLY. Real clinical/genomic data are blocked until private authentication and encrypted storage exist.");
};

const provenanceSchema = z.object({
  source: z.string().optional(),
  retrieved_at: z.string().optional(),
  request_url: z.string().optional(),
  method: z.string().optional(),
  version: z.string().optional()
});

const timelineOutputSchema = {
  mode: z.literal("SANDBOX_ONLY"),
  stored: z.boolean(),
  normalized: z.array(z.record(z.any())),
  invalid_dates: z.array(z.string()),
  provenance: provenanceSchema,
  confidence: z.string()
};

const hostOutputSchema = {
  mode: z.literal("SANDBOX_ONLY"),
  stored: z.boolean(),
  results: z.array(z.record(z.any())),
  provenance: provenanceSchema,
  confidence: z.string()
};

const trialsOutputSchema = {
  studies: z.array(z.record(z.any())),
  provenance: provenanceSchema,
  interpretation_limits: z.array(z.string()),
  confidence: z.string(),
  pagination: z.object({first_page_only:z.boolean(),more_pages_reported:z.boolean().nullable(),returned:z.number().int()})
};

const evidenceOutputSchema = {
  query: z.string(),
  articles: z.array(z.record(z.any())),
  provenance: provenanceSchema,
  evidence_note: z.string().optional(),
  confidence: z.string().optional()
};

const ngsOutputSchema = {
  status: z.string(),
  accepted_real_files: z.boolean(),
  planned_inputs: z.array(z.string()),
  planned_controls: z.array(z.string())
};

const auditBundleOutputSchema = {
  mode: z.literal("SANDBOX_ONLY"),
  stored: z.boolean(),
  bibliographic_evidence: z.record(z.any()).nullable(),
  registry_evidence: z.record(z.any()).nullable(),
  reference_variants: z.array(z.record(z.any())).nullable(),
  audit_flags: z.array(z.string()),
  source_digests: z.record(z.string()),
  provenance: provenanceSchema,
  confidence: z.string()
};

export function buildServer() {
  const server = new McpServer(
    { name: NAME, version: VERSION },
    { instructions: "HÓRUS ANUBS v0.2-lab is read-only/sandbox. Do not send real clinical/genomic data to timeline/host/audit_bundle. Separate raw data, derived result, interpretation and hypothesis. Do not diagnose, declare trial eligibility, predict cure, or suggest ART interruption outside an approved supervised protocol." }
  );

  server.registerTool("horus.timeline", {
    title: "HÓRUS Timeline",
    description: "Normalize explicitly synthetic events. Accept YYYY-MM-DD or explicit-zone ISO timestamps; unsupported/invalid dates follow valid dates in input order. Date-only ordering uses UTC midnight by convention. Stores nothing. Do not send real health data.",
    inputSchema: {
      data_classification: z.literal("synthetic"),
      events: z.array(z.object({
        date: z.string().min(4), domain: z.string().min(1), event: z.string().min(1),
        result: z.string().optional(), unit: z.string().optional(), source: z.string().optional(),
        evidence_type: z.enum(["raw","original_result","derived","interpretation","hypothesis"]).default("original_result"),
        confidence: z.enum(["high","moderate","low","unknown"]).default("unknown")
      })).min(1).max(200)
    },
    outputSchema: timelineOutputSchema,
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false }
  }, async ({ data_classification, events }) => {
    syntheticOnly(data_classification);
    const normalized = normalizeTimeline(events);
    const invalid_dates = normalized.filter(e=>!e.date_valid).map(e=>e.id);
    return reply(`Normalized ${normalized.length} synthetic event(s). No data stored.`, {
      mode:"SANDBOX_ONLY", stored:false, normalized, invalid_dates,
      provenance:{method:"strict calendar validation; explicit-zone timestamps; invalid dates last; stable input order on ties",version:VERSION},
      confidence:invalid_dates.length?"moderate":"high"
    });
  });

  server.registerTool("horus.host", {
    title: "HÓRUS Host Genome",
    description: "Look up explicitly synthetic rsIDs in public NCBI Variation RefSNP metadata with explicit GRCh38/GRCh37 assembly and SPDI coordinates. No disease-risk or pharmacogenomic interpretation. Do not send real genomic data.",
    inputSchema: {
      data_classification: z.literal("synthetic"),
      variants: z.array(z.object({
        rsid:z.string().regex(/^rs[1-9]\d{0,11}$/i), genotype:z.string().min(1).max(32),
        gene:z.string().optional(), source:z.string().optional()
      })).min(1).max(20)
    },
    outputSchema: hostOutputSchema,
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true }
  }, async ({ data_classification, variants }) => {
    syntheticOnly(data_classification);
    const results=[];
    for (const v of variants) {
      try {
        const meta=await fetchRefSnpMetadata(v.rsid);
        results.push({...v,...meta});
      } catch {
        results.push({...v,ncbi_found:false,clinical_interpretation:"NOT_PROVIDED",error:"public_reference_lookup_failed"});
      }
    }
    return reply(`Checked ${results.length} synthetic variant(s) with explicit assembly/SPDI metadata. No clinical interpretation.`,{
      mode:"SANDBOX_ONLY",stored:false,results,
      provenance:{source:"NCBI Variation RefSNP API",retrieved_at:new Date().toISOString(),method:"bounded rsID metadata lookup with explicit assembly & SPDI"},
      confidence:"reference_metadata_only"
    });
  });

  server.registerTool("horus.trials", {
    title:"HÓRUS Trials",
    description:"Search public ClinicalTrials.gov bibliographic registry metadata; use a public research query or exact NCT ID, never personal data. No contacts, individual eligibility or clinical recommendations.",
    inputSchema:{
      nct_id:z.string().regex(/^NCT\d{8}$/i).optional(),
      query:z.string().min(2).max(300).optional(),
      page_size:z.number().int().min(1).max(10).default(5)
    },
    outputSchema: trialsOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
  }, async ({nct_id,query,page_size=5})=>{
    const result=await fetchTrialMetadata({nct_id,query,page_size});
    return reply(`Retrieved ${result.studies.length} registry metadata record(s).`,result);
  });

  server.registerTool("horus.evidence", {
    title:"HÓRUS Evidence",
    description:"Search PubMed via NCBI E-utilities and return bibliographic metadata including ESummary editorial notices (errata, retractions, expressions of concern).",
    inputSchema:{query:z.string().min(2).max(500),limit:z.number().int().min(1).max(10).default(5)},
    outputSchema: evidenceOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
  }, async ({query,limit=5})=>{
    const result=await fetchPubMedEvidence(query,limit);
    const n=result.articles.length;
    return reply(n?`Retrieved ${n} PubMed record(s).`:"No PubMed records found.",result);
  });

  server.registerTool("horus.audit_bundle", {
    title:"HÓRUS Cross-Source Audit Bundle",
    description:"Triangulate public PubMed (PMID or query), ClinicalTrials.gov (NCT ID or query), and optional synthetic RefSNP (rsID) into one provenance bundle with SHA-256 digests and automatic editorial/results audit flags. Strictly read-only; no clinical interpretation.",
    inputSchema:{
      pmid:z.string().regex(/^[1-9][0-9]{0,11}$/).optional(),
      pubmed_query:z.string().min(2).max(500).optional(),
      nct_id:z.string().regex(/^NCT\d{8}$/i).optional(),
      trial_query:z.string().min(2).max(300).optional(),
      rsid:z.string().regex(/^rs[1-9]\d{0,11}$/i).optional(),
      data_classification:z.literal("synthetic").optional()
    },
    outputSchema: auditBundleOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
  }, async (args)=>{
    const bundle=await buildAuditBundle(args);
    return reply(`Built cross-source audit bundle with ${bundle.audit_flags.length} flag(s). No data stored.`,bundle);
  });

  server.registerTool("horus.ngs.status", {
    title:"HÓRUS NGS Bridge Status",
    description:"Describe future NGS bridge. Real genomic files are disabled in v0.2-lab.",
    inputSchema:{},
    outputSchema: ngsOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}
  }, async()=>reply("NGS bridge scaffolded; real files disabled in v0.2-lab.",{
    status:"SCAFFOLDED_NOT_CONNECTED",accepted_real_files:false,
    planned_inputs:["FASTQ","BAM/CRAM","VCF/gVCF"],
    planned_controls:["local execution","SHA-256","tool/reference versions","QC","explicit user authorization"]
  }));

  return server;
}
