import { createInterface } from "node:readline";
import { writeFile } from "node:fs/promises";
console.log("Ready for private health test JSON on stdin (input is hidden).");
const rl=createInterface({input:process.stdin});
for await(const line of rl){
 const c=JSON.parse(line);rl.close();
 const r=await fetch(c.url+"/health",{headers:{"OAI-Sites-Authorization":"Bearer "+c.token},redirect:"manual",signal:AbortSignal.timeout(30000)});
 const body=await r.json();
 const anonymous=await fetch(c.url+"/health",{redirect:"manual",signal:AbortSignal.timeout(30000)});
 const report={tested_at:new Date().toISOString(),authenticated_status:r.status,body,anonymous_status:anonymous.status,passed:r.status===200&&body.status==="ok"&&body.stored===false&&[301,302,303,307,308,401,403].includes(anonymous.status)};
 await writeFile(new URL("./health-results-final.json",import.meta.url),JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify(report));process.exit(report.passed?0:1);
}
