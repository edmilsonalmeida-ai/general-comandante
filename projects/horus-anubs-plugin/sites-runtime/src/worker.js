import vaultHtml from "./vault.html";
import vaultUI from "./vault-ui.js?raw";
import vaultCore from "./browser-vault.js?raw";
import { buildServer } from "./tools.js";
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
const json = (body, status=200) => new Response(JSON.stringify(body), {status, headers:{"content-type":"application/json","cache-control":"no-store"}});
export default {
 async fetch(request, env, ctx) {
  const path = new URL(request.url).pathname;
  if(request.method==="GET" && path==="/api/session") {
   const subject=request.headers.get("oai-authenticated-user-id");
   if(!subject||!request.headers.get("oai-authenticated-user-email")) return json({error:"authenticated_user_required"},401);
   return json({subject,mode:"synthetic_only",local_vault:true});
  }
  if(request.method==="GET" && path==="/cofre") return new Response(vaultHtml,{headers:{"content-type":"text/html; charset=utf-8","cache-control":"no-store","content-security-policy":"default-src 'self'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'","referrer-policy":"no-referrer"}});
  if(request.method==="GET" && ["/vault-ui.js","/vault-core.js"].includes(path)) return new Response(path==="/vault-ui.js"?vaultUI:vaultCore,{headers:{"content-type":"application/javascript; charset=utf-8","cache-control":"no-store"}});
  if(request.method==="GET" && path==="/health") return json({status:"ok",version:"0.1.0",vault_version:"0.2.0-alpha.1",mode:"SANDBOX_ONLY",stored:false});
  if(request.method==="GET" && path==="/") return new Response(`<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>HÓRUS ANUBS</title><style>body{background:#071523;color:#e5edf6;font:18px system-ui;max-width:850px;margin:10vh auto;padding:24px}h1{color:#e6be69}section{border:1px solid #35506b;border-radius:16px;padding:24px;margin:24px 0}code{color:#90d8d0}li{margin:12px 0}</style><h1>HÓRUS ANUBS</h1><p>Workbench privado de pesquisa · v0.1.0</p><section><h2>Ambiente sintético</h2><p><a style="color:#90d8d0" href="/cofre">Abrir cofre Android de demonstração</a></p><p>Ferramentas somente de leitura. Sem banco de dados, persistência ou upload de arquivos clínicos e genômicos.</p><ul><li><code>horus.timeline</code> — cronologia sintética</li><li><code>horus.host</code> — metadados públicos RefSNP</li><li><code>horus.trials</code> — ClinicalTrials.gov</li><li><code>horus.evidence</code> — PubMed/NCBI</li><li><code>horus.ngs.status</code> — scaffold informativo</li></ul></section><p>Não produz diagnóstico, elegibilidade individual, previsão de cura ou orientação para interromper TARV.</p><p><a style="color:#90d8d0" href="/health">Estado do runtime</a> · MCP: <code>/mcp</code></p></html>`,{headers:{"content-type":"text/html; charset=utf-8","cache-control":"no-store"}});
  if(path!=="/mcp") return json({error:"not_found"},404);
  if(request.method==="OPTIONS") return new Response(null,{status:204,headers:{"Allow":"POST, GET, DELETE, OPTIONS"}});
  if(!["POST","GET","DELETE"].includes(request.method)) return json({error:"method_not_allowed"},405);
  // Owner-private Sites dispatch authenticates browser, MCP OAuth and authorized
  // service access before reaching this worker. No user records or connected apps.
  const server=buildServer();
  const transport=new WebStandardStreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true});
  try {
   await server.connect(transport);
   return await transport.handleRequest(request);
  } catch {
   return json({error:"internal_server_error"},500);
  } finally {
   await transport.close(); await server.close();
  }
 }
};
