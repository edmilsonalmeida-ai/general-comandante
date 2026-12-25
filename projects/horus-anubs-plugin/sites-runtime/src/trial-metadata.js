// Public registry metadata only. HÓRUS #91 inactive LAB candidate.
const API = 'https://clinicaltrials.gov/api/v2/studies';
const MAX = 2 * 1024 * 1024, TIMEOUT = 10_000;
const fail = reason => { throw new Error('CTG_' + reason); };
const obj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const idPattern = /^NCT[0-9]{8}$/u;
const token = /^[A-Z][A-Z0-9_]{0,63}$/u;
function str(x, max=4000) {
  if (x === undefined || x === null) return null;
  if (typeof x !== 'string' || x.length > max || !x.trim() || /[\u0000-\u001f\u007f]/u.test(x)) fail('FIELD');
  return x;
}
function enumValue(x) {
  const s=str(x,64); if(s!==null && !token.test(s)) fail('FIELD'); return s;
}
function bool(x) { if(x===undefined || x===null) return null; if(typeof x!=='boolean') fail('FIELD'); return x; }
function idValid(id) {return typeof id==='string' && id.length===11 && idPattern.test(id);}
export function compactTrial(study, expectedId=null) {
  if(!obj(study)||!obj(study.protocolSection)) fail('RECORD_SHAPE');
  const p=study.protocolSection;
  if(!obj(p.identificationModule)||!obj(p.statusModule)) fail('RECORD_SHAPE');
  const id=p.identificationModule.nctId;
  if(!idValid(id)||(expectedId!==null&&id!==expectedId)) fail('ID_MISMATCH');
  const title=str(p.identificationModule.briefTitle)||str(p.identificationModule.officialTitle);
  if(title===null) fail('TITLE');
  const status=enumValue(p.statusModule.overallStatus);
  if(status===null) fail('STATUS');
  const design=p.designModule;
  if(design!==undefined && !obj(design)) fail('DESIGN');
  const phases=design?.phases??[];
  if(!Array.isArray(phases)||phases.length>12||phases.some(x=>typeof x!=='string'||!token.test(x))||new Set(phases).size!==phases.length) fail('PHASES');
  const enf=design?.enrollmentInfo;
  let enrollment=null;
  if(enf!==undefined) {
    if(!obj(enf)||!Number.isSafeInteger(enf.count)||enf.count<0) fail('ENROLLMENT');
    enrollment={count:enf.count,type:enumValue(enf.type)};
  }
  // Do not return contacts, full locations/criteria, participant records or intervention instructions.
  // The official record remains the source for public details; metadata is not a clinical determination.
  return {nct_id:id,title,overall_status:status,phases,study_type:enumValue(design?.studyType),enrollment,
    has_results:bool(study.hasResults),official_url:'https://clinicaltrials.gov/study/'+id};
}
async function fetchJSON(url,fetchImpl) {
  const ctl=new AbortController(), timer=setTimeout(()=>ctl.abort(),TIMEOUT);
  let r,reader;
  try {
    r=await fetchImpl(url,{method:'GET',redirect:'error',signal:ctl.signal,headers:{Accept:'application/json'},credentials:'omit',cache:'no-store'});
    if(ctl.signal.aborted) fail('TIMEOUT');
    if(r.status!==200||r.redirected!==false||r.url!==url) fail('HTTP_OR_REDIRECT');
    if(!/^application\/json(?:;\s*charset=utf-8)?$/i.test(r.headers.get('content-type')||'')) fail('MEDIA');
    const len=r.headers.get('content-length');
    if(len!==null&&(!/^[0-9]+$/.test(len)||Number(len)>MAX)) fail('LIMIT');
    if(!r.body||typeof r.body.getReader!=='function') fail('STREAM');
    reader=r.body.getReader(); let size=0;const chunks=[];
    while(true){const x=await reader.read(); if(ctl.signal.aborted) fail('TIMEOUT'); if(x.done) break;
      if(!(x.value instanceof Uint8Array)) fail('STREAM'); size+=x.value.byteLength;if(size>MAX) fail('LIMIT');chunks.push(x.value);}
    if(!size) fail('EMPTY');
    const bytes=new Uint8Array(size);let pos=0;for(const c of chunks){bytes.set(c,pos);pos+=c.byteLength;}
    let doc; try{doc=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch{fail('JSON');}
    if(!obj(doc)||doc.error!==undefined||doc.errors!==undefined) fail('UPSTREAM');return doc;
  }catch(e){if(ctl.signal.aborted)fail('TIMEOUT');if(e instanceof Error&&e.message.startsWith('CTG_'))throw e;fail('TRANSPORT');}
  finally {clearTimeout(timer);try{if(reader)void reader.cancel().catch(()=>{});else if(r?.body&&!r.body.locked)void r.body.cancel().catch(()=>{});}catch{}ctl.abort();}
}
export async function fetchTrialMetadata({nct_id,query,page_size=5},fetchImpl=globalThis.fetch) {
  const isID=nct_id!==undefined;
  if(isID===(query!==undefined)||!Number.isInteger(page_size)||page_size<1||page_size>10||typeof fetchImpl!=='function') fail('INPUT');
  const id=isID&&typeof nct_id==='string'?nct_id.toUpperCase():null;
  if(isID&&!idValid(id)) fail('INPUT');
  if(!isID&&(typeof query!=='string'||query.trim().length<2||query.length>300||/[\u0000-\u001f\u007f]/u.test(query))) fail('INPUT');
  const rawURL=isID?API+'/'+id:API+'?'+new URLSearchParams({'query.term':query,pageSize:String(page_size),format:'json'});
  const doc=await fetchJSON(rawURL,fetchImpl);
  let records, more=null;
  if(isID) records=[compactTrial(doc,id)];
  else {
    if(!Array.isArray(doc.studies)||doc.studies.length>page_size) fail('PAGE_SHAPE');
    if(doc.nextPageToken!==undefined&&(typeof doc.nextPageToken!=='string'||!doc.nextPageToken||doc.nextPageToken.length>8192)) fail('PAGE_TOKEN');
    records=doc.studies.map(x=>compactTrial(x));
    if(new Set(records.map(x=>x.nct_id)).size!==records.length) fail('DUPLICATE_ID');
    more=doc.nextPageToken!==undefined;
  }
  return {studies:records,provenance:{source:'ClinicalTrials.gov API v2',retrieved_at:new Date().toISOString(),request_url:isID?rawURL:API,method:isID?'single exact identifier':'first search page (query omitted from receipt)'} ,
    interpretation_limits:['No personal eligibility determination','Registry status can change','Result presence is not proof of efficacy','Contacts and full clinical criteria excluded; consult official registry','Search is one page, not a comprehensive review'],
    confidence:'registry_metadata_only',pagination:{first_page_only:!isID,more_pages_reported:more,returned:records.length}};
}
