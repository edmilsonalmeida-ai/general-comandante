import { createInterface } from "node:readline";
import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
console.log("Ready for private Android route test JSON on stdin (input is hidden).");
const rl=createInterface({input:process.stdin});
for await (const line of rl){
 const c=JSON.parse(line);rl.close();const results=[];
 for(const path of ["/health","/cofre","/vault-core.js","/vault-ui.js","/api/session"]){
  const r=await fetch(c.url+path,{headers:{"OAI-Sites-Authorization":"Bearer "+c.token},redirect:"manual",signal:AbortSignal.timeout(30000)});
  assert.equal(r.status,path==="/api/session"?401:200);
  if(path==="/cofre")assert.ok(r.headers.get("content-security-policy")?.includes("script-src 'self'"));
  if(path==="/health"){const j=await r.json();assert.equal(j.vault_version,"0.2.0-alpha.1");assert.equal(j.stored,false);}
  results.push({path,status:r.status});
 }
 const r=await fetch(c.url+"/cofre",{redirect:"manual",signal:AbortSignal.timeout(30000)});assert.ok([301,302,303,307,308,401,403].includes(r.status));results.push({path:"anonymous/cofre",status:r.status});
 const report={tested_at:new Date().toISOString(),passed:true,results,android_browser_verified:false};
 await writeFile(new URL("./android-http-results.json",import.meta.url),JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify(report));process.exit(0);
}
