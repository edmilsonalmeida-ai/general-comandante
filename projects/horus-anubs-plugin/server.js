import { createServer } from "node:http";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";

const VERSION = "0.1.0";
const NAME = "horus-anubs-workbench";
const reply = (text, structuredContent = {}) => ({ content: [{ type: "text", text }], structuredContent });
const syntheticOnly = value => {
  if (value !== "synthetic") throw new Error("HÓRUS v0.1 is SANDBOX_ONLY. Real clinical/genomic data are blocked until private authentication and encrypted storage exist.");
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
  confidence: z.string()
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

function buildServer() {
  const server = new McpServer(
    { name: NAME, version: VERSION },
    { instructions: "HÓRUS ANUBS v0.1 is read-only/sandbox. Do not send real clinical/genomic data to timeline/host. Separate raw data, derived result, interpretation and hypothesis. Do not diagnose, declare trial eligibility, predict cure, or suggest ART interruption outside an approved supervised protocol." }
  );

  server.registerTool("horus.timeline", {
    title: "HÓRUS Timeline",
    description: "Normalize and sort explicitly synthetic longitudinal clinical events. Stores nothing. Do not send real health data in v0.1; the server cannot reliably detect mislabeled real values.",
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
    const normalized = events.map((e,i)=>({id:`synthetic-${i+1}`,...e,date_valid:!Number.isNaN(Date.parse(e.date))}))
      .sort((a,b)=>(Date.parse(a.date)||0)-(Date.parse(b.date)||0));
    const invalid_dates = normalized.filter(e=>!e.date_valid).map(e=>e.id);
    return reply(`Normalized ${normalized.length} synthetic event(s). No data stored.`, {
      mode:"SANDBOX_ONLY", stored:false, normalized, invalid_dates,
      provenance:{method:"deterministic normalization/sort",version:VERSION},
      confidence:invalid_dates.length?"moderate":"high"
    });
  });

  server.registerTool("horus.host", {
    title: "HÓRUS Host Genome",
    description: "Look up explicitly synthetic rsIDs in public NCBI RefSNP metadata. No disease-risk or pharmacogenomic interpretation. Do not send real genomic data in v0.1.",
    inputSchema: {
      data_classification: z.literal("synthetic"),
      variants: z.array(z.object({
        rsid:z.string().regex(/^rs\d+$/i), genotype:z.string().min(1).max(32),
        gene:z.string().optional(), source:z.string().optional()
      })).min(1).max(20)
    },
    outputSchema: hostOutputSchema,
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true }
  }, async ({ data_classification, variants }) => {
    syntheticOnly(data_classification);
    const results=[];
    for (const v of variants) {
      const id=v.rsid.toLowerCase().replace("rs","");
      try {
        const r=await fetch(`https://api.ncbi.nlm.nih.gov/variation/v0/beta/refsnp/${encodeURIComponent(id)}`,
          {headers:{"user-agent":"horus-anubs-v0.1 research-sandbox"}});
        if(!r.ok){results.push({...v,ncbi_found:false,http_status:r.status});continue;}
        const j=await r.json();
        const ps=j?.primary_snapshot_data?.placements_with_allele||[];
        const p=ps.find(x=>x?.is_ptlp)||ps[0]||null;
        const spdi=p?.alleles?.[0]?.allele?.spdi||null;
        results.push({...v,ncbi_found:true,refsnp_id:j?.refsnp_id?`rs${j.refsnp_id}`:v.rsid,
          reference_accession:spdi?.seq_id||null,position_zero_based:Number.isInteger(spdi?.position)?spdi.position:null,
          source_url:`https://www.ncbi.nlm.nih.gov/snp/${encodeURIComponent(v.rsid)}`});
      } catch { results.push({...v,ncbi_found:false,error:"public_reference_lookup_failed"}); }
    }
    return reply(`Checked ${results.length} synthetic variant(s). No clinical interpretation.`,{
      mode:"SANDBOX_ONLY",stored:false,results,
      provenance:{source:"NCBI Variation RefSNP API",retrieved_at:new Date().toISOString(),method:"rsID metadata lookup"},
      confidence:"reference_metadata_only"
    });
  });

  server.registerTool("horus.trials", {
    title:"HÓRUS Trials",
    description:"Search official ClinicalTrials.gov records. Never determines personal eligibility.",
    inputSchema:{
      nct_id:z.string().regex(/^NCT\d{8}$/i).optional(),
      query:z.string().min(2).max(300).optional(),
      page_size:z.number().int().min(1).max(10).default(5)
    },
    outputSchema: trialsOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
  }, async ({nct_id,query,page_size=5})=>{
    if(!nct_id&&!query) throw new Error("Provide nct_id or query.");
    let url;
    if(nct_id) url=`https://clinicaltrials.gov/api/v2/studies/${encodeURIComponent(nct_id.toUpperCase())}`;
    else {
      const qs=new URLSearchParams({"query.term":query,pageSize:String(page_size),format:"json"});
      url=`https://clinicaltrials.gov/api/v2/studies?${qs.toString()}`;
    }
    const r=await fetch(url,{headers:{"user-agent":"horus-anubs-v0.1 research-sandbox"}});
    if(!r.ok) throw new Error(`ClinicalTrials.gov returned HTTP ${r.status}`);
    const j=await r.json();
    const studies=Array.isArray(j?.studies)?j.studies:[j];
    const compact=studies.slice(0,page_size).map(s=>{
      const p=s?.protocolSection||{}, id=p?.identificationModule||{}, st=p?.statusModule||{},
        e=p?.eligibilityModule||{}, cl=p?.contactsLocationsModule||{}, d=p?.designModule||{}, i=p?.armsInterventionsModule||{};
      return {
        nct_id:id?.nctId||null,title:id?.briefTitle||id?.officialTitle||null,overall_status:st?.overallStatus||null,
        phases:d?.phases||[],study_type:d?.studyType||null,enrollment:d?.enrollmentInfo||null,
        eligibility:{sex:e?.sex||null,minimum_age:e?.minimumAge||null,maximum_age:e?.maximumAge||null,
          healthy_volunteers:e?.healthyVolunteers??null,criteria:e?.eligibilityCriteria||null},
        central_contacts:cl?.centralContacts||[],locations:(cl?.locations||[]).slice(0,10),
        interventions:(i?.interventions||[]).map(x=>({type:x.type,name:x.name})).slice(0,20),
        official_url:id?.nctId?`https://clinicaltrials.gov/study/${id.nctId}`:null
      };
    });
    return reply(`Retrieved ${compact.length} official ClinicalTrials.gov record(s).`,{
      studies:compact,provenance:{source:"ClinicalTrials.gov API v2",retrieved_at:new Date().toISOString(),request_url:url},
      interpretation_limits:["No personal eligibility determination","Registry status can change","Confirm current site availability with the study team"],
      confidence:"high_for_registry_fields"
    });
  });

  server.registerTool("horus.evidence", {
    title:"HÓRUS Evidence",
    description:"Search PubMed via NCBI E-utilities and return bibliographic metadata.",
    inputSchema:{query:z.string().min(2).max(500),limit:z.number().int().min(1).max(10).default(5)},
    outputSchema: evidenceOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
  }, async ({query,limit=5})=>{
    const sp=new URLSearchParams({db:"pubmed",term:query,retmode:"json",retmax:String(limit),sort:"date",tool:"horus_anubs_v0_1"});
    const sr=await fetch(`https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?${sp}`);
    if(!sr.ok) throw new Error(`PubMed search returned HTTP ${sr.status}`);
    const sj=await sr.json(), ids=sj?.esearchresult?.idlist||[];
    if(!ids.length) return reply("No PubMed records found.",{query,articles:[],provenance:{source:"NCBI PubMed E-utilities",retrieved_at:new Date().toISOString()},evidence_note:"Metadata only; evidence strength requires reading/appraising the full study.",confidence:"high_for_bibliographic_search"});
    const qp=new URLSearchParams({db:"pubmed",id:ids.join(","),retmode:"json",tool:"horus_anubs_v0_1"});
    const rr=await fetch(`https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?${qp}`);
    if(!rr.ok) throw new Error(`PubMed summary returned HTTP ${rr.status}`);
    const rj=await rr.json();
    const articles=ids.map(id=>{const x=rj?.result?.[id]||{};return{
      pmid:id,title:x.title||null,journal:x.fulljournalname||x.source||null,pubdate:x.pubdate||null,
      authors:(x.authors||[]).map(a=>a.name).filter(Boolean).slice(0,12),
      doi:(x.articleids||[]).find(a=>a.idtype==="doi")?.value||null,url:`https://pubmed.ncbi.nlm.nih.gov/${id}/`
    }});
    return reply(`Retrieved ${articles.length} PubMed record(s).`,{
      query,articles,provenance:{source:"NCBI PubMed E-utilities",retrieved_at:new Date().toISOString(),method:"esearch + esummary"},
      evidence_note:"Metadata only; evidence strength requires reading/appraising the full study.",
      confidence:"high_for_bibliographic_metadata"
    });
  });

  server.registerTool("horus.ngs.status", {
    title:"HÓRUS NGS Bridge Status",
    description:"Describe future NGS bridge. Real genomic files are disabled in v0.1.",
    inputSchema:{},
    outputSchema: ngsOutputSchema,
    annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}
  }, async()=>reply("NGS bridge scaffolded; real files disabled in v0.1.",{
    status:"SCAFFOLDED_NOT_CONNECTED",accepted_real_files:false,
    planned_inputs:["FASTQ","BAM/CRAM","VCF/gVCF"],
    planned_controls:["local execution","SHA-256","tool/reference versions","QC","explicit user authorization"]
  }));

  return server;
}

const port=Number(process.env.PORT||8787), MCP_PATH="/mcp";
const httpServer=createServer(async(req,res)=>{
  const url=new URL(req.url||"/",`http://${req.headers.host||"localhost"}`);
  if(req.method==="OPTIONS"&&url.pathname===MCP_PATH){
    res.writeHead(204,{"Access-Control-Allow-Origin":"*","Access-Control-Allow-Methods":"POST, GET, DELETE, OPTIONS",
      "Access-Control-Allow-Headers":"content-type, mcp-session-id, mcp-protocol-version","Access-Control-Expose-Headers":"Mcp-Session-Id"});res.end();return;
  }
  if(req.method==="GET"&&url.pathname==="/"){
    res.writeHead(200,{"content-type":"application/json"});res.end(JSON.stringify({name:NAME,version:VERSION,status:"ok",mode:"SANDBOX_ONLY",mcp_endpoint:MCP_PATH}));return;
  }
  if(req.method==="GET"&&url.pathname==="/health"){
    res.writeHead(200,{"content-type":"application/json"});res.end(JSON.stringify({status:"ok",version:VERSION}));return;
  }
  if(url.pathname===MCP_PATH&&["POST","GET","DELETE"].includes(req.method||"")){
    res.setHeader("Access-Control-Allow-Origin","*");res.setHeader("Access-Control-Expose-Headers","Mcp-Session-Id");
    const server=buildServer(), transport=new StreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true});
    res.on("close",()=>{transport.close();server.close();});
    try{await server.connect(transport);await transport.handleRequest(req,res);}
    catch(error){console.error("MCP request failed",error);if(!res.headersSent)res.writeHead(500).end("Internal server error");}
    return;
  }
  res.writeHead(404).end("Not Found");
});
httpServer.listen(port,"0.0.0.0",()=>console.log(`HÓRUS ANUBS MCP v${VERSION} listening on :${port}${MCP_PATH}`));
