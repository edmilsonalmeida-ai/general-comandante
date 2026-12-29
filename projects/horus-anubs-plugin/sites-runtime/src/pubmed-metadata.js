// Public bibliographic metadata only; inactive LAB candidate.
const BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/";
const MAX_BYTES = 1024 * 1024, TIMEOUT_MS = 10000, AUTHOR_CAP = 12, MAX_NOTICES = 32;
const NOTE = "Metadata only. Author count is entries in this ESummary response, not independently verified full authorship. PubDate and EPubDate are separate upstream fields, not indexing dates. Editorial notices (errata, retractions, expressions of concern, updates) parsed from ESummary references[] are partial upstream metadata; independent external verification has NOT been independently verified. Read and appraise the full study before drawing conclusions.";
const EDITORIAL_MAP = new Map([
  ["retraction in", "RETRACTED"],
  ["partial retraction in", "RETRACTED"],
  ["expression of concern in", "EXPRESSION_OF_CONCERN"],
  ["erratum in", "HAS_ERRATUM"],
  ["update in", "UPDATED_OR_CORRECTED"],
  ["republished in", "UPDATED_OR_CORRECTED"],
  ["corrected and republished in", "UPDATED_OR_CORRECTED"]
]);
const EDITORIAL_RANK = { RETRACTED: 4, EXPRESSION_OF_CONCERN: 3, HAS_ERRATUM: 2, UPDATED_OR_CORRECTED: 1 };
const plain = x => x !== null && typeof x === "object" && !Array.isArray(x);
const fail = msg => {throw new Error("PUBMED_"+msg);};
function optText(x,max=6000) {
  if(x===undefined||x===null||x==="") return null;
  if(typeof x!=="string"||x.length>max||/[\u0000-\u001f\u007f]/u.test(x)) fail("FIELD_INVALID");
  return x;
}
function stringList(x,maxItems,maxChars) {
  if(x===undefined||x===null) return null;
  if(!Array.isArray(x)||x.length>maxItems) fail("LIST_INVALID");
  return x.map(v=>{const s=optText(v,maxChars);if(!s||!s.trim()) fail("LIST_ENTRY");return s;});
}
const validID = id => typeof id==="string"&&!/\s/.test(id)&&/^[1-9][0-9]{0,11}$/.test(id);
function exactIDs(ids,limit) {
  if(!Array.isArray(ids)||ids.length>limit||!ids.every(validID)||new Set(ids).size!==ids.length) fail("ID_LIST");
  return ids;
}
function parseEditorialNotices(refs) {
  if(refs===undefined||refs===null) return { status: "NOT_IN_ESUMMARY", notices: [] };
  if(!Array.isArray(refs)||refs.length>256||!refs.every(plain)) fail("REFERENCES_INVALID");
  const notices=[];
  let topStatus="NONE_REPORTED_IN_ESUMMARY";
  let topRank=0;
  for(const ref of refs) {
    const reftype=optText(ref.reftype,128);
    if(!reftype) continue;
    const category=EDITORIAL_MAP.get(reftype.trim().toLowerCase());
    if(!category) continue;
    let linkedPmid=null;
    if(ref.pmid!==undefined&&ref.pmid!==null&&ref.pmid!=="") {
      const raw=typeof ref.pmid==="number"&&Number.isInteger(ref.pmid)?String(ref.pmid):ref.pmid;
      if(!validID(raw)) fail("REFERENCE_PMID_INVALID");
      linkedPmid=raw;
    }
    const refsource=optText(ref.refsource,512);
    if(notices.length<MAX_NOTICES) {
      notices.push({
        reftype: reftype.trim(),
        category,
        pmid: linkedPmid,
        refsource,
        url: linkedPmid ? "https://pubmed.ncbi.nlm.nih.gov/"+linkedPmid+"/" : null
      });
    }
    if(EDITORIAL_RANK[category]>topRank) {
      topRank=EDITORIAL_RANK[category];
      topStatus=category;
    }
  }
  return { status: topStatus, notices };
}
export function summarizePubMedArticle(id,x) {
  if(!validID(id)||!plain(x)||x.error!==undefined||x.uid!==id) fail("RECORD_MISMATCH");
  const title=optText(x.title);
  if(!title||!title.trim()) fail("MISSING_TITLE");
  let names=null;
  if(x.authors!==undefined&&x.authors!==null){
    if(!Array.isArray(x.authors)||x.authors.length>5000) fail("AUTHORS_INVALID");
    names=stringList(x.authors.map(a=>plain(a)?a.name:null),5000,400);
  }
  let doi=null;
  if(x.articleids!==undefined&&x.articleids!==null){
    if(!Array.isArray(x.articleids)||x.articleids.length>128||!x.articleids.every(plain)) fail("ARTICLE_IDS_INVALID");
    const dois=x.articleids.filter(a=>a.idtype==="doi").map(a=>optText(a.value,512));
    if(dois.some(d=>!d||!/^10\.[0-9]{4,}\/\S+/u.test(d)||/\s/u.test(d))||new Set(dois).size>1) fail("DOI_INVALID");
    doi=dois[0]??null;
  }
  const editorial=parseEditorialNotices(x.references);
  return {
    pmid:id,title,journal:optText(x.fulljournalname,1024)||optText(x.source,1024),
    pubdate:optText(x.pubdate,128),epubdate:optText(x.epubdate,128),
    authors:(names??[]).slice(0,AUTHOR_CAP),
    last_author:optText(x.lastauthor,400),
    authors_total_in_esummary:names===null?null:names.length,
    authors_truncated:names===null?null:names.length>AUTHOR_CAP,
    authors_scope:"ESUMMARY_ENTRIES_ONLY",
    publication_types:stringList(x.pubtype,128,256),
    editorial_status:editorial.status,
    editorial_notices:editorial.notices,
    editorial_scope:"ESUMMARY_REFERENCES_ONLY",
    corrections_status:"NOT_VERIFIED",
    corrections_url:"https://pubmed.ncbi.nlm.nih.gov/"+id+"/",
    doi,url:"https://pubmed.ncbi.nlm.nih.gov/"+id+"/"
  };
}
async function boundedJSON(operation,params,fetchImpl) {
  const url=BASE+operation+".fcgi?"+params;
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),TIMEOUT_MS);
  let reader, r;
  try {
    r=await fetchImpl(url,{method:"GET",redirect:"error",signal:controller.signal,
      headers:{Accept:"application/json"},credentials:"omit",cache:"no-store"});
    if(controller.signal.aborted) fail("TIMEOUT");
    if(r.status!==200||r.redirected!==false||r.url!==url) fail("HTTP_OR_REDIRECT");
    if(!/^application\/json(?:;\s*charset=utf-8)?$/i.test(r.headers.get("content-type")||"")) fail("MEDIA");
    const length=r.headers.get("content-length");
    if(length!==null&&(!/^[0-9]+$/.test(length)||Number(length)>MAX_BYTES)) fail("BODY_BOUND");
    if(!r.body||typeof r.body.getReader!=="function") fail("NO_STREAM");
    reader=r.body.getReader();const chunks=[];let size=0;
    for(;;){
      const {value,done}=await reader.read();
      if(controller.signal.aborted) fail("TIMEOUT");
      if(done) break;
      if(!(value instanceof Uint8Array)) fail("BODY_TYPE");
      size+=value.byteLength;if(size>MAX_BYTES) fail("BODY_BOUND");chunks.push(value);
    }
    if(!size) fail("EMPTY");
    const bytes=new Uint8Array(size);let off=0;
    for(const c of chunks){bytes.set(c,off);off+=c.byteLength;}
    let obj;
    try{obj=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));}catch{fail("JSON");}
    if(!plain(obj)||obj.error!==undefined||obj.errors!==undefined) fail("UPSTREAM_ERROR");
    return obj;
  } catch(e) {
    if(controller.signal.aborted) fail("TIMEOUT");
    if(e instanceof Error&&e.message.startsWith("PUBMED_")) throw e;
    fail("TRANSPORT");
  } finally {
    clearTimeout(timer);
    try {
      if(reader) void reader.cancel().catch(()=>{});
      else if(r?.body && !r.body.locked) void r.body.cancel().catch(()=>{});
    } catch {}
    controller.abort();
  }
}
export async function fetchPubMedById(pmid,fetchImpl=globalThis.fetch) {
  if(!validID(pmid)||typeof fetchImpl!=="function") fail("INPUT");
  const qp=new URLSearchParams({db:"pubmed",id:pmid,retmode:"json",tool:"horus_anubs_v0_2"});
  const rj=await boundedJSON("esummary",qp,fetchImpl);
  if(!plain(rj.result)) fail("SUMMARY_SHAPE");
  const uids=exactIDs(rj.result.uids,1);
  if(uids.length!==1||uids[0]!==pmid) fail("SUMMARY_ID_SET");
  if(Object.keys(rj.result).some(k=>k!=="uids"&&k!==pmid)) fail("SUMMARY_EXTRA");
  return {
    query:`pmid:${pmid}`,
    articles:[summarizePubMedArticle(pmid,rj.result[pmid])],
    provenance:{source:"NCBI PubMed E-utilities",retrieved_at:new Date().toISOString(),method:"esummary"},
    evidence_note:NOTE,
    confidence:"high_for_bibliographic_metadata"
  };
}
export async function fetchPubMedEvidence(query,limit=5,fetchImpl=globalThis.fetch) {
  if(typeof query!=="string"||query.trim().length<2||query.length>500||
     !Number.isInteger(limit)||limit<1||limit>10||typeof fetchImpl!=="function") fail("INPUT");
  const sp=new URLSearchParams({db:"pubmed",term:query,retmode:"json",retmax:String(limit),sort:"date",tool:"horus_anubs_v0_2"});
  const sj=await boundedJSON("esearch",sp,fetchImpl);
  if(!plain(sj.esearchresult)||sj.esearchresult.errorlist!==undefined) fail("SEARCH_SHAPE");
  const ids=exactIDs(sj.esearchresult.idlist,limit);
  const result=articles=>({query,articles,
    provenance:{source:"NCBI PubMed E-utilities",retrieved_at:new Date().toISOString(),
                method:articles.length?"esearch + esummary":"esearch"},
    evidence_note:NOTE,
    confidence:articles.length?"high_for_bibliographic_metadata":"high_for_bibliographic_search"});
  if(!ids.length) return result([]);
  const qp=new URLSearchParams({db:"pubmed",id:ids.join(","),retmode:"json",tool:"horus_anubs_v0_2"});
  const rj=await boundedJSON("esummary",qp,fetchImpl);
  if(!plain(rj.result)) fail("SUMMARY_SHAPE");
  const uids=exactIDs(rj.result.uids,limit);
  if(uids.length!==ids.length||ids.some(id=>!uids.includes(id))) fail("SUMMARY_ID_SET");
  if(Object.keys(rj.result).some(k=>k!=="uids"&&!ids.includes(k))) fail("SUMMARY_EXTRA");
  return result(ids.map(id=>summarizePubMedArticle(id,rj.result[id])));
}
