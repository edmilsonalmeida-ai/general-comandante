import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {fetchTrialMetadata} from '../src/trial-metadata.js';
const patterns=['../../server.js','../src/tools.js'];
const reply=(text,structuredContent)=>({text,structuredContent});
function extract(src) {
 const marker='  }, async ({nct_id,query,page_size=5})=>{';const start=src.indexOf(marker),end=src.indexOf('\n  server.registerTool("horus.evidence"',start);assert.ok(start>=0&&end>start);
 return src.slice(start+5,end).trim().replace(/\);$/,'');
}
const sample={protocolSection:{identificationModule:{nctId:'NCT00000002',briefTitle:'Synthetic'},statusModule:{overallStatus:'COMPLETED'}}};
for(const name of patterns)test(`wired handler ${name} rejects mismatched record then returns valid metadata`,async()=>{
 const src=await readFile(new URL(name,import.meta.url),'utf8');assert.ok(src.includes('import { fetchTrialMetadata }'));assert.ok(src.includes('pagination: z.object'));
 const captured=[];let doc=sample;
 const transport=async(url,options)=>{captured.push({url,options});const body=new ReadableStream({start(c){c.enqueue(new TextEncoder().encode(JSON.stringify(doc)));c.close();}});return {status:200,url,redirected:false,headers:new Headers({'content-type':'application/json'}),body};};
 const handler=new Function('fetchTrialMetadata','reply',`return (${extract(src)});`)(args=>fetchTrialMetadata(args,transport),reply);
 await assert.rejects(handler({nct_id:'NCT00000001'}),/CTG_ID_MISMATCH/);doc={...sample,protocolSection:{...sample.protocolSection,identificationModule:{nctId:'NCT00000001',briefTitle:'Synthetic'}}};
 assert.equal((await handler({nct_id:'NCT00000001'})).structuredContent.studies[0].nct_id,'NCT00000001');assert.equal(captured.length,2);
});
