// Offline contract tests for HÓRUS ANUBS v0.2-lab revolution (4 leaps).
// Zero external network calls; zero clinical/personal data.
import assert from "node:assert/strict";
import { test } from "node:test";
import { summarizePubMedArticle } from "../src/pubmed-metadata.js";
import { summarizeRefSnpRecord, fetchRefSnpMetadata } from "../src/refsnp-metadata.js";
import { buildAuditBundle } from "../src/audit-bundle.js";
import { mcpBoundaryResponse, healthPayload, hasGatewayIdentity } from "../src/gateway-boundary.js";

globalThis.fetch = () => { throw new Error("NETWORK_DISABLED_TEST"); };

function makeJsonResponse(url, obj, opts = {}) {
  const response = new Response(opts.body ?? JSON.stringify(obj), {
    status: opts.status ?? 200,
    headers: opts.headers ?? { "content-type": "application/json; charset=utf-8" }
  });
  return {
    status: opts.status ?? 200,
    redirected: opts.redirected ?? false,
    url: opts.otherUrl ?? url,
    headers: response.headers,
    body: response.body
  };
}

test("Leap 1: PubMed detects Erratum in ESummary references[] (PMID 34446261 -> 34955441)", () => {
  const a = summarizePubMedArticle("34446261", {
    uid: "34446261",
    title: "The PRISMA 2020 statement: synthetic fixture.",
    authors: Array.from({ length: 26 }, (_, i) => ({ name: `Author ${i}` })),
    lastauthor: "Moher D",
    pubdate: "2021 Sep",
    epubdate: "",
    fulljournalname: "Revista espanola de cardiologia (English ed.)",
    pubtype: ["Guideline", "Journal Article"],
    articleids: [{ idtype: "doi", value: "10.1016/j.rec.2021.07.010" }],
    references: [{ reftype: "Erratum in", pmid: 34955441, refsource: "Rev Esp Cardiol (Engl Ed). 2022 Feb;75(2):192." }]
  });
  assert.equal(a.editorial_status, "HAS_ERRATUM");
  assert.equal(a.editorial_notices.length, 1);
  assert.equal(a.editorial_notices[0].pmid, "34955441");
  assert.equal(a.editorial_notices[0].url, "https://pubmed.ncbi.nlm.nih.gov/34955441/");
  assert.equal(a.last_author, "Moher D");
  assert.equal(a.authors_total_in_esummary, 26);
  assert.equal(a.authors_truncated, true);
  assert.equal(a.corrections_status, "NOT_VERIFIED");
});

test("Leap 1: Retraction takes precedence over Erratum and malformed reference fails closed", () => {
  const a = summarizePubMedArticle("123456", {
    uid: "123456",
    title: "Fixture article",
    references: [
      { reftype: "Erratum in", pmid: 222222, refsource: "Journal Erratum" },
      { reftype: "Retraction in", pmid: "333333", refsource: "Journal Retraction" }
    ]
  });
  assert.equal(a.editorial_status, "RETRACTED");
  assert.equal(a.editorial_notices.length, 2);
  const clean = summarizePubMedArticle("123456", { uid: "123456", title: "No refs", references: [] });
  assert.equal(clean.editorial_status, "NONE_REPORTED_IN_ESUMMARY");
  assert.throws(
    () => summarizePubMedArticle("123456", { uid: "123456", title: "Bad ref", references: [{ reftype: "Erratum in", pmid: "not-a-pmid" }] }),
    /PUBMED_REFERENCE_PMID_INVALID/
  );
});

const refsnpFixture = {
  refsnp_id: "1801133",
  last_update_build_id: "157",
  last_update_date: "2024-11-2T16:03Z",
  dbsnp1_merges: [{ merged_rsid: "4134713" }],
  primary_snapshot_data: {
    placements_with_allele: [
      {
        is_ptlp: false,
        seq_id: "NC_000001.10",
        placement_annot: { seq_id_traits_by_assembly: [{ assembly_name: "GRCh37.p13", assembly_accession: "GCF_000001405.25" }] },
        alleles: [{ allele: { spdi: { seq_id: "NC_000001.10", position: 11856377, deleted_sequence: "G", inserted_sequence: "A" } } }]
      },
      {
        is_ptlp: true,
        seq_id: "NC_000001.11",
        placement_annot: { seq_id_traits_by_assembly: [{ assembly_name: "GRCh38.p14", assembly_accession: "GCF_000001405.40" }] },
        alleles: [{ allele: { spdi: { seq_id: "NC_000001.11", position: 11796320, deleted_sequence: "G", inserted_sequence: "A" } } }]
      }
    ]
  }
};

test("Leap 2: RefSNP extracts explicit GRCh38 and GRCh37 placements + SPDI and blocks redirects", async () => {
  const rec = summarizeRefSnpRecord("1801133", refsnpFixture);
  assert.equal(rec.assembly_name, "GRCh38.p14");
  assert.equal(rec.position_zero_based, 11796320);
  assert.equal(rec.position_one_based, 11796321);
  assert.equal(rec.spdi, "NC_000001.11:11796320:G:A");
  assert.deepEqual(rec.assemblies_observed, ["GRCh38.p14", "GRCh37.p13"]);
  assert.deepEqual(rec.merged_rsids, ["rs4134713"]);
  assert.equal(rec.clinical_interpretation, "NOT_PROVIDED");
  await assert.rejects(
    fetchRefSnpMetadata("rs1801133", async url => makeJsonResponse(url, refsnpFixture, { redirected: true })),
    /REFSNP_HTTP_OR_REDIRECT/
  );
  await assert.rejects(fetchRefSnpMetadata("rs0", async () => { throw new Error("no call"); }), /REFSNP_INPUT/);
  const missing = await fetchRefSnpMetadata("rs999999999", async url => makeJsonResponse(url, {}, { status: 404 }));
  assert.equal(missing.ncbi_found, false);
  assert.equal(missing.http_status, 404);
});

test("Leap 3: buildAuditBundle triangulates PubMed + ClinicalTrials + synthetic RefSNP with SHA-256 digests", async () => {
  const fakeFetch = async url => {
    if (url.includes("esummary.fcgi")) {
      return makeJsonResponse(url, {
        result: {
          uids: ["34446261"],
          "34446261": {
            uid: "34446261",
            title: "PRISMA 2020 fixture",
            authors: Array.from({ length: 15 }, (_, i) => ({ name: `A${i}` })),
            references: [{ reftype: "Erratum in", pmid: 34955441, refsource: "Erratum ref" }]
          }
        }
      });
    }
    if (url.includes("clinicaltrials.gov")) {
      return makeJsonResponse(url, {
        protocolSection: {
          identificationModule: { nctId: "NCT04383314", briefTitle: "Validation fixture" },
          statusModule: { overallStatus: "COMPLETED" },
          designModule: { studyType: "OBSERVATIONAL", enrollmentInfo: { count: 100, type: "ACTUAL" } }
        },
        hasResults: false
      });
    }
    if (url.includes("variation/v0/refsnp/1801133")) {
      return makeJsonResponse(url, refsnpFixture);
    }
    throw new Error("UNEXPECTED_URL");
  };
  const bundle = await buildAuditBundle({ pmid: "34446261", nct_id: "NCT04383314", rsid: "rs1801133", data_classification: "synthetic" }, fakeFetch);
  assert.equal(bundle.mode, "SANDBOX_ONLY");
  assert.equal(bundle.stored, false);
  assert.match(bundle.source_digests.pubmed_sha256, /^[0-9a-f]{64}$/);
  assert.match(bundle.source_digests.clinicaltrials_sha256, /^[0-9a-f]{64}$/);
  assert.match(bundle.source_digests.refsnp_sha256, /^[0-9a-f]{64}$/);
  for (const flag of ["NO_CLINICAL_INTERPRETATION", "ERRATUM_DETECTED", "AUTHORS_TRUNCATED_AT_CAP", "COMPLETED_TRIAL_WITHOUT_RESULTS", "MULTIPLE_GENOME_ASSEMBLIES_PRESENT"]) {
    assert.ok(bundle.audit_flags.includes(flag), `Missing expected audit flag: ${flag}`);
  }
  await assert.rejects(buildAuditBundle({}, fakeFetch), /AUDIT_BUNDLE_EMPTY_INPUT/);
  await assert.rejects(buildAuditBundle({ rsid: "rs1801133" }, fakeFetch), /SANDBOX_ONLY/);
});

test("Leap 4: /mcp gateway identity boundary enforced only when HORUS_REQUIRE_GATEWAY_IDENTITY=true", async () => {
  const mk = headers => new Request("https://horus.invalid/mcp", { method: "POST", headers: { "content-type": "application/json", ...headers }, body: "{}" });
  const enforced = { HORUS_REQUIRE_GATEWAY_IDENTITY: "true" };
  const blocked = mcpBoundaryResponse(mk({}), enforced);
  assert.equal(blocked.status, 401);
  assert.equal(blocked.headers.get("x-content-type-options"), "nosniff");
  assert.equal(blocked.headers.get("referrer-policy"), "no-referrer");
  assert.deepEqual(await blocked.json(), { error: "authenticated_gateway_identity_required" });
  assert.equal(mcpBoundaryResponse(mk({ "oai-authenticated-user-id": "synthetic-subject" }), enforced).status, 401);
  const ok = mk({ "oai-authenticated-user-id": "synthetic-subject", "oai-authenticated-user-email": "synthetic@example.invalid" });
  assert.equal(hasGatewayIdentity(ok), true);
  assert.equal(mcpBoundaryResponse(ok, enforced), null);
  assert.equal(mcpBoundaryResponse(mk({}), {}), null);
  assert.equal(mcpBoundaryResponse(mk({}), undefined), null);
  assert.equal(healthPayload(enforced).mcp_gateway_boundary_enforced, true);
  assert.equal(healthPayload({}).mcp_gateway_boundary_enforced, false);
  assert.equal(healthPayload({}).version, "0.2.0-lab.1");
});
