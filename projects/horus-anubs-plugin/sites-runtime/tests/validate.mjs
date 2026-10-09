import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import worker from "../dist/server/index.js";
const synthetic=JSON.parse(await readFile(new URL("./synthetic_data.json",import.meta.url),"utf8"));
let config={url:"https://local.test",token:null};
if(process.argv.includes("--remote")){
 console.log("Ready for private runtime test JSON on stdin (input is hidden).");
 const rl=createInterface({input:process.stdin});for await(const line of rl){config=JSON.parse(line);rl.close();break;}
}
let next=0; const results=[];
async function request(path,body,auth=true) {
 const headers={"content-type":"application/json","accept":"application/json, text/event-stream"};
 if(config.token&&auth) headers["OAI-Sites-Authorization"]="Bearer "+config.token;
 const req=new Request(config.url+path,{method:body?"POST":"GET",headers,...(body?{body:JSON.stringify(body)}:{})});
 return config.token ? await fetch(req,{redirect:"manual",signal:AbortSignal.timeout(45000)}) : await worker.fetch(req);
}
async function rpc(method,params={}) {
 const r=await request("/mcp",{jsonrpc:"2.0",id:++next,method,params});
 assert.equal(r.status,200,"MCP HTTP response");return await r.json();
}
async function test(name,fn){try{const detail=await fn();results.push({name,status:"PASS",detail});}catch(e){results.push({name,status:"FAIL",error:e.message});}console.log(JSON.stringify(results.at(-1)));}
async function call(name,args){const j=await rpc("tools/call",{name,arguments:args});assert.ok(!j.error,JSON.stringify(j.error));assert.ok(!j.result?.isError,JSON.stringify(j.result));return j.result.structuredContent;}
await test("health",async()=>{const r=await request("/health");assert.equal(r.status,200);const j=await r.json();assert.equal(j.status,"ok");return j;});
await test("initialize",async()=>{const j=await rpc("initialize",{protocolVersion:"2025-03-26",capabilities:{},clientInfo:{name:"horus-validation",version:"0.1.0"}});assert.equal(j.result.serverInfo.version,"0.1.0");return j.result.serverInfo;});
await test("discovery",async()=>{const j=await rpc("tools/list");assert.deepEqual(j.result.tools.map(t=>t.name).sort(),["horus.timeline","horus.host","horus.trials","horus.evidence","horus.ngs.status"].sort());assert.ok(j.result.tools.every(t=>t.annotations.readOnlyHint===true&&t.annotations.destructiveHint===false));return j.result.tools.map(t=>t.name);});
await test("timeline",async()=>{const j=await call("horus.timeline",synthetic.timeline);assert.equal(j.stored,false);assert.equal(j.normalized[0].date,"2025-12-01");assert.equal(j.confidence,"high");assert.ok(j.provenance.method);assert.ok(j.normalized.every(e=>e.source&&e.confidence));return j;});
await test("host",async()=>{const j=await call("horus.host",synthetic.host);assert.equal(j.stored,false);assert.ok(j.results.every(v=>v.ncbi_found&&v.source_url));assert.equal(j.confidence,"reference_metadata_only");assert.equal(j.provenance.source,"NCBI Variation RefSNP API");return j;});
await test("trials_lookup",async()=>{const j=await call("horus.trials",{nct_id:"NCT06805656"});assert.equal(j.studies[0].nct_id,"NCT06805656");assert.ok(j.studies[0].title);assert.ok(j.interpretation_limits.includes("No personal eligibility determination"));return {ids:j.studies.map(x=>x.nct_id),provenance:j.provenance,interpretation_limits:j.interpretation_limits};});
await test("trials_search",async()=>{const j=await call("horus.trials",{query:"HIV reservoir remission Brazil"});assert.equal(j.provenance.source,"ClinicalTrials.gov API v2");return {ids:j.studies.map(x=>x.nct_id),provenance:j.provenance,interpretation_limits:j.interpretation_limits};});
await test("evidence",async()=>{const j=await call("horus.evidence",{query:"HIV reservoir cure remission broadly neutralizing antibodies"});assert.ok(j.articles.length>0);assert.ok(j.articles.every(x=>x.pmid&&x.title&&x.pubdate));return j;});
await test("ngs",async()=>{const j=await call("horus.ngs.status",{});assert.equal(j.status,"SCAFFOLDED_NOT_CONNECTED");assert.equal(j.accepted_real_files,false);return j;});
for(const name of ["timeline","host"])await test("negative_"+name,async()=>{const j=await rpc("tools/call",{name:"horus."+name,arguments:{...synthetic[name],data_classification:"real"}});assert.ok(j.error||j.result?.isError);return {rejected:true};});
if(config.token)await test("private_access",async()=>{const r=await request("/health",null,false);assert.ok([301,302,303,307,308,401,403].includes(r.status));return {unauthenticated_status:r.status};});
const report={tested_at:new Date().toISOString(),mode:config.token?"deployed_private_runtime":"local_worker",url:config.url,results,passed:results.every(x=>x.status==="PASS")};
await writeFile(new URL(config.token?"./runtime-results.json":"./local-results.json",import.meta.url),JSON.stringify(report,null,2)+"\n");
process.exit(report.passed?0:1);
