// HÓRUS candidate: one public read only; no deployment, model call, private input, credentials or retries.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
const pinned='76ea12780cd98d5c39a446f6da7056ec6d9f6868231994196d3717732787c9c2';
const sha=x=>createHash('sha256').update(x).digest('hex');
if(process.argv.length!==3||process.argv[2]!=='--execute-public-metadata') {console.log(JSON.stringify({status:'NO_DISPATCH',scope:'LAB_ONLY'}));process.exitCode=2;}
else {
 const checked=new URL('../../sites-runtime/src/trial-metadata.js',import.meta.url);const start=performance.now();
 let result={scope:'LAB_ONLY',checked_at:new Date().toISOString(),node:process.version,candidate_sha256:pinned,attempts:0,model_calls:0,operational_go:false};
 try{
  const bytes=await readFile(checked);assert.equal(sha(bytes),pinned,'SOURCE_MISMATCH');
  // Import exactly the bytes verified above; this helper has no relative imports.
  const {fetchTrialMetadata}=await import('data:text/javascript;base64,'+bytes.toString('base64'));
  const data=await fetchTrialMetadata({query:'questionnaire validation',page_size:1},async(url,options)=>{
   assert.equal(new URL(url).origin,'https://clinicaltrials.gov');assert.equal(options.method,'GET');assert.equal(options.redirect,'error');assert.equal(options.credentials,'omit');
   assert.equal(result.attempts,0,'NO_RETRY');result.attempts++;try{const r=await fetch(url,options); result.http_status=r.status; result.redirected=r.redirected;result.media=r.headers.get('content-type');return r;}catch(e){result.transport_error=e.cause?.code||e.name;throw e;}
  });
  assert.equal(data.studies.length,1,'NO_RECORD_TO_VERIFY');assert.equal(data.provenance.request_url,'https://clinicaltrials.gov/api/v2/studies');assert.equal(data.pagination.returned,1);assert.equal(data.confidence,'registry_metadata_only');
  result.status='REAL_PUBLIC_REGISTRY_CANARY_PASS';result.public_nct_id=data.studies[0].nct_id;result.public_status=data.studies[0].overall_status;result.pagination=data.pagination;result.structured_output_sha256=sha(JSON.stringify(data));result.runtime_verified='NODE_HELPER_ONLY_NOT_MCP';
 }catch(e){result.status=e.code==='ERR_ASSERTION'?'CANARY_ASSERTION_FAILED':/^CTG_[A-Z_]+$/.test(e.message)?e.message:'CANARY_UNAVAILABLE';process.exitCode=2;}
 finally{result.elapsed_ms=Math.round(performance.now()-start);console.log(JSON.stringify(result));}
}
