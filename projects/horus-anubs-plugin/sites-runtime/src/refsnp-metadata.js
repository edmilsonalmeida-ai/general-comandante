// Public NCBI Variation Services RefSNP metadata only; inactive LAB candidate.
// Explicit genome assembly (GRCh38 / GRCh37) + canonical SPDI; zero clinical interpretation.
const BASE = "https://api.ncbi.nlm.nih.gov/variation/v0/refsnp/";
const MAX_BYTES = 2 * 1024 * 1024, TIMEOUT_MS = 10000, MAX_PLACEMENTS = 6, MAX_MERGES = 32;
const plain = x => x !== null && typeof x === "object" && !Array.isArray(x);
const fail = msg => { throw new Error("REFSNP_" + msg); };
function optText(x, max = 256) {
  if (x === undefined || x === null || x === "") return null;
  if (typeof x !== "string" || x.length > max || /[\u0000-\u001f\u007f]/u.test(x)) fail("FIELD_INVALID");
  return x;
}
const validRsNum = n => typeof n === "string" && /^[1-9][0-9]{0,11}$/.test(n);

function extractPlacement(p) {
  if (!plain(p)) return null;
  const seqId = optText(p.seq_id, 64);
  const alleles = Array.isArray(p.alleles) ? p.alleles : [];
  const firstSpdi = alleles.find(a => plain(a?.allele?.spdi))?.allele?.spdi ?? null;
  if (!firstSpdi || !plain(firstSpdi)) return null;
  const spdiSeq = optText(firstSpdi.seq_id, 64) || seqId;
  const pos0 = Number.isInteger(firstSpdi.position) && firstSpdi.position >= 0 ? firstSpdi.position : null;
  const delSeq = typeof firstSpdi.deleted_sequence === "string" && firstSpdi.deleted_sequence.length <= 128 ? firstSpdi.deleted_sequence : null;
  const insSeq = typeof firstSpdi.inserted_sequence === "string" && firstSpdi.inserted_sequence.length <= 128 ? firstSpdi.inserted_sequence : null;
  const traits = Array.isArray(p?.placement_annot?.seq_id_traits_by_assembly) ? p.placement_annot.seq_id_traits_by_assembly : [];
  const firstTrait = traits.find(t => plain(t) && typeof t.assembly_name === "string") ?? null;
  const assemblyName = firstTrait ? optText(firstTrait.assembly_name, 64) : null;
  const assemblyAcc = firstTrait ? optText(firstTrait.assembly_accession, 64) : null;
  const canonicalSpdi = (spdiSeq && pos0 !== null && delSeq !== null && insSeq !== null)
    ? `${spdiSeq}:${pos0}:${delSeq}:${insSeq}`
    : null;
  return {
    assembly_name: assemblyName,
    assembly_accession: assemblyAcc,
    seq_id: spdiSeq,
    is_ptlp: p.is_ptlp === true,
    position_zero_based: pos0,
    position_one_based: pos0 === null ? null : pos0 + 1,
    deleted_sequence: delSeq,
    inserted_sequence: insSeq,
    spdi: canonicalSpdi
  };
}

export function summarizeRefSnpRecord(rsNum, obj) {
  if (!validRsNum(rsNum) || !plain(obj)) fail("RECORD_MISMATCH");
  const returnedId = optText(obj.refsnp_id, 32);
  if (returnedId !== rsNum) fail("ID_MISMATCH");
  const rawPlacements = Array.isArray(obj?.primary_snapshot_data?.placements_with_allele)
    ? obj.primary_snapshot_data.placements_with_allele
    : [];
  const allExtracted = rawPlacements.map(extractPlacement).filter(Boolean);
  allExtracted.sort((a, b) => Number(b.is_ptlp) - Number(a.is_ptlp));
  const seenAssemblies = new Set();
  const placements = [];
  for (const pl of allExtracted) {
    const key = `${pl.assembly_name || "UNKNOWN"}|${pl.seq_id || ""}|${pl.position_zero_based}`;
    if (seenAssemblies.has(key)) continue;
    seenAssemblies.add(key);
    placements.push(pl);
    if (placements.length >= MAX_PLACEMENTS) break;
  }
  const primary = placements.find(p => p.is_ptlp) || placements[0] || null;
  const rawMerges = Array.isArray(obj.dbsnp1_merges) ? obj.dbsnp1_merges : [];
  const mergedRsids = [];
  for (const m of rawMerges.slice(0, MAX_MERGES)) {
    const id = optText(m?.merged_rsid, 32);
    if (id && validRsNum(id)) mergedRsids.push("rs" + id);
  }
  const assembliesObserved = [...new Set(placements.map(p => p.assembly_name).filter(Boolean))];
  return {
    ncbi_found: true,
    refsnp_id: "rs" + rsNum,
    last_update_build_id: optText(obj.last_update_build_id, 32),
    last_update_date: optText(obj.last_update_date, 64),
    assembly_name: primary?.assembly_name ?? null,
    reference_accession: primary?.seq_id ?? null,
    position_zero_based: primary?.position_zero_based ?? null,
    position_one_based: primary?.position_one_based ?? null,
    spdi: primary?.spdi ?? null,
    placements,
    assemblies_observed: assembliesObserved,
    merged_rsids: mergedRsids,
    clinical_interpretation: "NOT_PROVIDED",
    source_url: "https://www.ncbi.nlm.nih.gov/snp/rs" + rsNum
  };
}

async function boundedRefSnpJSON(rsNum, fetchImpl) {
  const url = BASE + encodeURIComponent(rsNum);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let reader, r;
  try {
    r = await fetchImpl(url, {
      method: "GET",
      redirect: "error",
      signal: controller.signal,
      headers: { Accept: "application/json", "user-agent": "horus-anubs-v0.2-lab" },
      credentials: "omit",
      cache: "no-store"
    });
    if (controller.signal.aborted) fail("TIMEOUT");
    if (r.redirected !== false || r.url !== url) fail("HTTP_OR_REDIRECT");
    if (r.status === 404) return { notFound: true, status: 404 };
    if (r.status !== 200) fail("HTTP_STATUS");
    if (!/^application\/json(?:;\s*charset=utf-8)?$/i.test(r.headers.get("content-type") || "")) fail("MEDIA");
    const length = r.headers.get("content-length");
    if (length !== null && (!/^[0-9]+$/.test(length) || Number(length) > MAX_BYTES)) fail("BODY_BOUND");
    if (!r.body || typeof r.body.getReader !== "function") fail("NO_STREAM");
    reader = r.body.getReader();
    const chunks = [];
    let size = 0;
    for (;;) {
      const { value, done } = await reader.read();
      if (controller.signal.aborted) fail("TIMEOUT");
      if (done) break;
      if (!(value instanceof Uint8Array)) fail("BODY_TYPE");
      size += value.byteLength;
      if (size > MAX_BYTES) fail("BODY_BOUND");
      chunks.push(value);
    }
    if (!size) fail("EMPTY");
    const bytes = new Uint8Array(size);
    let off = 0;
    for (const c of chunks) { bytes.set(c, off); off += c.byteLength; }
    let obj;
    try { obj = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); } catch { fail("JSON"); }
    if (!plain(obj) || obj.error !== undefined) fail("UPSTREAM_ERROR");
    return { notFound: false, obj };
  } catch (e) {
    if (controller.signal.aborted) fail("TIMEOUT");
    if (e instanceof Error && e.message.startsWith("REFSNP_")) throw e;
    fail("TRANSPORT");
  } finally {
    clearTimeout(timer);
    try {
      if (reader) void reader.cancel().catch(() => {});
      else if (r?.body && !r.body.locked) void r.body.cancel().catch(() => {});
    } catch {}
    controller.abort();
  }
}

export async function fetchRefSnpMetadata(rsid, fetchImpl = globalThis.fetch) {
  if (typeof rsid !== "string" || !/^rs[1-9][0-9]{0,11}$/i.test(rsid) || typeof fetchImpl !== "function") fail("INPUT");
  const rsNum = rsid.toLowerCase().slice(2);
  const res = await boundedRefSnpJSON(rsNum, fetchImpl);
  if (res.notFound) {
    return {
      ncbi_found: false,
      refsnp_id: "rs" + rsNum,
      http_status: 404,
      clinical_interpretation: "NOT_PROVIDED",
      source_url: "https://www.ncbi.nlm.nih.gov/snp/rs" + rsNum
    };
  }
  return summarizeRefSnpRecord(rsNum, res.obj);
}
