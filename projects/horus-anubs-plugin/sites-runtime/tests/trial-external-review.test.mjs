import test from 'node:test';
import assert from 'node:assert/strict';
import {fetchTrialMetadata} from '../src/trial-metadata.js';
const id='NCT12345678';
const row={protocolSection:{identificationModule:{nctId:id,briefTitle:'Fictitious registry item'},statusModule:{overallStatus:'COMPLETED'},designModule:{enrollmentInfo:{count:100,type:'ACTUAL'},phases:['PHASE1']}},hasResults:false};
function serve(raw) {return async(url)=>({status:200,redirected:false,url,headers:new Headers({'content-type':'application/json'}),body:new ReadableStream({start(c){c.enqueue(new TextEncoder().encode(raw));c.close();}})});}
const one={nct_id:id}, search={query:'fictitious registry',page_size:10};
const refuses=(args,raw,err)=>assert.rejects(fetchTrialMetadata(args,serve(raw)),err);
// D1: ASCII identifier; two Unicode digits refused before transport.
test('D1 Unicode identifiers rejected before transport',async()=>{for(const x of ['NCT12٣45678','NCT12４45678'])await assert.rejects(fetchTrialMetadata({nct_id:x},()=>assert.fail('network')),/CTG_INPUT/);});
// D2: decoded duplicate keys are rejected, even escaped or deeply nested.
test('D2 conflicting, escaped, and equal duplicate keys refused',async()=>{const raw=JSON.stringify(row);for(const key of ['"overallStatus"','"overall\\u0053tatus"'])await refuses(one,raw.replace('"overallStatus":"COMPLETED"',`"overallStatus":"RECRUITING",${key}:"COMPLETED"`),/CTG_DUPLICATE_KEY/);await refuses(one,raw.replace('"hasResults":false','"hasResults":false,"hasResults":false'),/CTG_DUPLICATE_KEY/);});
test('D2 valid escaped key, punctuation in string and same name in siblings',async()=>{const x=JSON.stringify({...row,extra1:{key:'abc\\"{[,:]}'},extra2:{key:'nested'}}).replace('"overallStatus"','"overall\\u0053tatus"');assert.equal((await fetchTrialMetadata(one,serve(x))).studies[0].nct_id,id);});
// D3: canonical response IDs and duplicate list refusal.
test('D3 case variant and duplicate canonical rows refused',async()=>{const duplicate=JSON.stringify({studies:[row,row]});await refuses(search,duplicate,/CTG_DUPLICATE_ID/);const lower=JSON.parse(JSON.stringify(row));lower.protocolSection.identificationModule.nctId=id.toLowerCase();await refuses(search,JSON.stringify({studies:[row,lower]}),/CTG_ID_MISMATCH/);});
// D4: single and listing shape, including mixed ambiguous envelopes.
test('D4 wrong or mixed envelope refused',async()=>{await refuses(one,JSON.stringify({data:[row]}),/CTG_RECORD_SHAPE/);await refuses(search,JSON.stringify(row),/CTG_PAGE_SHAPE/);await refuses(one,JSON.stringify({...row,studies:[row]}),/CTG_RECORD_SHAPE/);await refuses(search,JSON.stringify({...row,studies:[row]}),/CTG_PAGE_SHAPE/);});
// D5: official nextPageToken is source input only. Reject alternative misleading paging fields.
test('D5 noncanonical hasMore with no token refused',async()=>await refuses(search,JSON.stringify({studies:[row],hasMore:true}),/CTG_PAGE_SHAPE/));
test('D5 real contract first page no token leak, no continuation dispatch',async()=>{let calls=0;const fixture=serve(JSON.stringify({studies:[row],nextPageToken:'synthetic-next'}));const r=await fetchTrialMetadata(search,async(...args)=>{calls++;return fixture(...args)});assert.equal(calls,1);assert.equal(r.pagination.more_pages_reported,true);assert.ok(!JSON.stringify(r).includes('synthetic-next'));});
// D6: do not coerce; official optional absence stays explicit null, not false or zero.
test('D6 type mismatch refused, absent optional fields explicit unknown',async()=>{for(const val of ['100',null]){const x=structuredClone(row);x.protocolSection.designModule.enrollmentInfo.count=val;await refuses(one,JSON.stringify(x),/CTG_ENROLLMENT/);}for(const val of ['yes',1])await refuses(one,JSON.stringify({...row,hasResults:val}),/CTG_FIELD/);const x=structuredClone(row);delete x.hasResults;delete x.protocolSection.designModule.enrollmentInfo;const r=await fetchTrialMetadata(one,serve(JSON.stringify(x)));assert.equal(r.studies[0].has_results,null);assert.equal(r.studies[0].enrollment,null);});
// Bound parser memory/depth; escaped quotes/brackets are not structural tokens.
test('D2 excessive nesting refused before interpretation',async()=>{const x=JSON.stringify(row).slice(0,-1)+',"extra":'+'['.repeat(80)+'0'+']'.repeat(80)+'}';await refuses(one,x,/CTG_JSON_DEPTH/);});
// Provider proposed time limit: prove only cooperative abort/return, not hard network deadline.
test('D5 mocked time budget releases awaiting caller even with uncooperative fetch',async t=>{t.mock.timers.enable({apis:['setTimeout']});let signal;const p=fetchTrialMetadata(one,async(url,opt)=>{signal=opt.signal;return new Promise(()=>{});});const assertion=assert.rejects(p,/CTG_TIMEOUT/);t.mock.timers.tick(10_001);await assertion;assert.equal(signal.aborted,true);});
// A1 internal reviewer, independent temporary agent: official enum membership.
test('A1 official enum invalid values rejected; supported legacy and phases accepted',async()=>{
 for(const [path,value] of [['status','NOT_A_REGISTRY_STATUS'],['phase','MADE_UP_PHASE'],['phase','PHASE1\n'],['study','NOT_A_STUDY_TYPE'],['enrollment','MADE_UP_TYPE']]){
  const x=structuredClone(row);if(path==='status')x.protocolSection.statusModule.overallStatus=value;
  if(path==='phase')x.protocolSection.designModule.phases=[value];if(path==='study')x.protocolSection.designModule.studyType=value;
  if(path==='enrollment')x.protocolSection.designModule.enrollmentInfo.type=value;
  await refuses(one,JSON.stringify(x),/CTG_(FIELD|PHASES)/);
 }
 const x=structuredClone(row);x.protocolSection.statusModule.overallStatus='UNKNOWN';x.protocolSection.designModule.phases=['EARLY_PHASE1','PHASE1'];x.protocolSection.designModule.studyType='INTERVENTIONAL';assert.equal((await fetchTrialMetadata(one,serve(JSON.stringify(x)))).studies[0].overall_status,'UNKNOWN');
});
test('A2 obvious contact and long identifier rejected before transport',async()=>{for(const query of ['patient fixture@example.invalid','https://example.invalid/person','account 55555555555'])await assert.rejects(fetchTrialMetadata({query},()=>assert.fail('network')),/CTG_QUERY_PRIVACY/);});
test('A3 search requests only official fields, no query/contacts in output',async()=>{let url;const x=structuredClone(row);x.protocolSection.contactsLocationsModule={centralContacts:[{email:'fixture@example.invalid'}]};const f=serve(JSON.stringify({studies:[x]}));const r=await fetchTrialMetadata(search,async(u,o)=>{url=u;return f(u,o);});assert.deepEqual(new URL(url).searchParams.get('fields').split(','),['NCTId','BriefTitle','OfficialTitle','OverallStatus','Phase','StudyType','EnrollmentCount','EnrollmentType','HasResults']);assert.ok(!JSON.stringify(r).includes('fixture@example.invalid'));assert.ok(r.interpretation_limits.some(x=>x.includes('Exact-ID lookup may receive')));});
