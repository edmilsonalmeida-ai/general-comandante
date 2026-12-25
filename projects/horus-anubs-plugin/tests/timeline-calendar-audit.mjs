import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { dateOrder, normalizeTimeline } from "../timeline-dates.js";
const base=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"..");
const helper=fs.readFileSync(path.join(base,"timeline-dates.js"),"utf8");
const stub=`const z=new Proxy(function(){},{get:()=>z,apply:()=>z}); class McpServer{constructor(){this.handlers={};} registerTool(name,schema,fn){this.handlers[name]=fn;}}`;
async function handler(source){
 let code=source.replace(/^import.*;\n/gm,"");
 code=code.split("const port=Number(process.env.PORT")[0].replace("export function buildServer()","function buildServer()");
 code=stub+"\n"+helper.replaceAll("export function","function")+"\n"+code+"\nexport default buildServer().handlers['horus.timeline'];";
 return (await import("data:text/javascript;base64,"+Buffer.from(code).toString("base64"))).default;
}
const dates=["2026-02-30","2026-02-28","invalid","2000-02-29","1900-02-29","2024-02-29","2026-04-31","2026-01-01T00:00:00+01:00","2025-12-31T23:00:00Z","2025-12-31T23:00:00.000000001Z","2026-02-28T24:00:00Z","2026-02-28T12:30:00","2026-02-28T12:30:60Z","2026-02-28T12:30:00-00:00","2026-02-28T12:30:00+24:00","2026-02-28T12:30:00+00:60","2026-02-28T12:30:00.123456789Z","02/28/2026","2026-02","0000-02-29","2026-02-28\n"];
const event=date=>({date,domain:"synthetic",event:"fixture",source:"fixture",evidence_type:"original_result",confidence:"unknown"});
let calls=0;globalThis.fetch=()=>{calls++;throw new Error("NO_NETWORK")};
for(const name of ["server-original.js","tools-original.js"]){
 const candidate=path.join(base,name);
 if (!fs.existsSync(candidate)) continue;
 const fn=await handler(fs.readFileSync(candidate,"utf8")),out=(await fn({data_classification:"synthetic",events:dates.slice(0,3).map(event)})).structuredContent;
 assert.equal(out.normalized.find(x=>x.id==="synthetic-1").date_valid,true);
 assert.deepEqual(out.invalid_dates,["synthetic-3"]);
 console.log("BASELINE impossible accepted",name);
}
for(const name of ["sites-runtime/src/tools.js","server.js"]){
 const fn=await handler(fs.readFileSync(path.join(base,name),"utf8")),out=(await fn({data_classification:"synthetic",events:dates.map(event)})).structuredContent;
 assert.deepEqual(out.normalized.filter(x=>x.date_valid).map(x=>x.id),["synthetic-20","synthetic-4","synthetic-6","synthetic-8","synthetic-9","synthetic-10","synthetic-2","synthetic-17"]);
 assert.deepEqual(out.invalid_dates,["synthetic-1","synthetic-3","synthetic-5","synthetic-7","synthetic-11","synthetic-12","synthetic-13","synthetic-14","synthetic-15","synthetic-16","synthetic-18","synthetic-19","synthetic-21"]);
 assert.deepEqual(out.normalized.filter(x=>!x.date_valid).map(x=>x.id),out.invalid_dates);
 assert.equal(out.mode,"SANDBOX_ONLY");assert.equal(out.stored,false);assert.equal(out.confidence,"moderate");
 assert.equal((await fn({data_classification:"synthetic",events:[event("2026-02-28")]})).structuredContent.confidence,"high");
 await assert.rejects(fn({data_classification:"real",events:[event("2026-02-28")]}));
 console.log("HANDLER",name,"21 dates + stable invalid + sentinel + synthetic rejection PASS");
}
assert.deepEqual(dateOrder("2025-12-31T23:00:00Z"),dateOrder("2026-01-01T00:00:00+01:00"));
assert.equal(dateOrder("2026-02-28\n"),null);
assert.equal(normalizeTimeline([{...event("2026-01-01"),id:"override",date_valid:false}])[0].id,"synthetic-1");
assert.equal(calls,0);
console.log("PASS; fetched network requests:",calls);
