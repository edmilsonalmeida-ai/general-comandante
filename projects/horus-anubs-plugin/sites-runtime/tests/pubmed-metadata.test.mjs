// Source-shaped synthetic fixtures: counts/dates from public PubMed observations;
// NOT captured ESummary bodies. No upstream call in this test.
import assert from "node:assert/strict";
import { test } from "node:test";
import {fetchPubMedEvidence,summarizePubMedArticle} from "../src/pubmed-metadata.js";
globalThis.fetch=()=>{throw Error("NETWORK_DISABLED_TEST")};
const ids=["34446261","34625401"];
const rec=(uid,n,date,epub)=>({uid,title:"Public bibliographic fixture "+uid,
  authors:Array.from({length:n},(_,i)=>({name:"Fixture Author "+i})),
  pubdate:date,epubdate:epub,fulljournalname:"Fixture Journal",
  pubtype:["Journal Article"],articleids:[]});
const records={uids:ids,[ids[0]]:rec(ids[0],26,"2021","2021"),[ids[1]]:rec(ids[1],22,"2022 Feb","2021 Oct 8")};
function fake(opts={}){
  const calls=[];
  const impl=async(url,init)=>{
    calls.push({url,init});const second=url.includes("esummary.fcgi");
    const raw=second?(opts.summary??{result:records}):(opts.search??{esearchresult:{idlist:ids}});
    const response=new Response(opts.body??JSON.stringify(raw),{status:200,headers:opts.headers??{"content-type":"application/json"}});
    return {status:opts.status??200,redirected:opts.redirected??false,url:opts.otherUrl??url,headers:response.headers,body:response.body};
  };return {calls,impl};
}
test("counts, truncation, separated dates, corrections unknown",async()=>{
  const f=fake(),r=await fetchPubMedEvidence("public literature",2,f.impl);assert.equal(f.calls.length,2);
  for(const [i,a] of r.articles.entries()){
    assert.equal(a.authors.length,12);assert.equal(a.authors_total_in_esummary,[26,22][i]);
    assert.equal(a.authors_truncated,true);assert.equal(a.corrections_status,"NOT_VERIFIED");
    assert.equal(a.publication_types[0],"Journal Article");assert.equal(a.authors_scope,"ESUMMARY_ENTRIES_ONLY");
  }
  assert.equal(r.articles[1].pubdate,"2022 Feb");assert.equal(r.articles[1].epubdate,"2021 Oct 8");
  assert.match(r.evidence_note,/NOT been independently verified/);
  for(const c of f.calls){assert.match(c.url,/^https:\/\/eutils\.ncbi\.nlm\.nih\.gov\/entrez\/eutils\//);
    assert.equal(c.init.method,"GET");assert.equal(c.init.redirect,"error");assert.equal(c.init.credentials,"omit");}
});
test("unknown author list, dates and pubtype not invented",()=>{
  const a=summarizePubMedArticle(ids[0],{uid:ids[0],title:"Fixture"});
  assert.deepEqual(a.authors,[]);for(const k of ["authors_total_in_esummary","authors_truncated","epubdate","pubdate","publication_types"])assert.equal(a[k],null);
  assert.equal(a.corrections_status,"NOT_VERIFIED");
});
test("short author list only says not locally truncated",()=>{
  const a=summarizePubMedArticle(ids[0],rec(ids[0],3,"2022",""));
  assert.equal(a.authors_total_in_esummary,3);assert.equal(a.authors_truncated,false);
  assert.equal(a.epubdate,null);assert.equal(a.corrections_status,"NOT_VERIFIED");
});
test("erratum pubtype is not relationship verification",()=>{
  const a=summarizePubMedArticle("34955441",{uid:"34955441",title:"Erratum fixture",pubtype:["Published Erratum"]});
  assert.deepEqual(a.publication_types,["Published Erratum"]);assert.equal(a.corrections_status,"NOT_VERIFIED");
});
test("empty search no second call",async()=>{
  const f=fake({search:{esearchresult:{idlist:[]}}});
  assert.deepEqual((await fetchPubMedEvidence("public literature",2,f.impl)).articles,[]);assert.equal(f.calls.length,1);
});
test("duplicate and invalid ID refused without summary",async()=>{
  for(const idlist of [[ids[0],ids[0]],["bad"],[ids[0]+"\n"],[1],[...ids,"1"]]){
    const f=fake({search:{esearchresult:{idlist}}});await assert.rejects(fetchPubMedEvidence("public literature",2,f.impl),/PUBMED_ID_LIST/);
    assert.equal(f.calls.length,1);
  }
});
test("limit1 rejects two IDs",async()=>{const f=fake();await assert.rejects(fetchPubMedEvidence("public literature",1,f.impl),/PUBMED_ID_LIST/);assert.equal(f.calls.length,1);});
test("partial and contradictory summaries rejected",async()=>{
  for(const result of [{uids:[ids[0]],[ids[0]]:records[ids[0]]},
    {...records,[ids[0]]:{title:"Fixture",uid:"1"}},{...records,[ids[0]]:undefined},
    {...records,[ids[0]]:{uid:ids[0]}},{...records,[ids[0]]:{title:"Fixture"}},
    {...records,[ids[0]]:{uid:ids[0],title:"Fixture",error:"unknown"}},
    {...records,[ids[0]]:{uid:ids[0],title:"Fixture",authors:[{name:""}]}},
    {...records,[ids[0]]:{uid:ids[0],title:"Fixture",articleids:[{idtype:"doi",value:"10.1/a"},{idtype:"doi",value:"10.1/b"}]}},{...records,extra:{}}]){
    const f=fake({summary:{result}});await assert.rejects(fetchPubMedEvidence("public literature",2,f.impl),/PUBMED_/);
    assert.equal(f.calls.length,2);
  }
});
test("redirect, non200, malformed, bad type, oversized",async()=>{
  for(const opts of [{status:302},{redirected:true},{otherUrl:"https://outside.invalid/"},
    {headers:{"content-type":"text/html"}},{body:"NOT JSON"},{headers:{"content-type":"application/json","content-length":"1048577"}},{body:"x".repeat(1048577)},{body:""}]){
    const f=fake(opts);await assert.rejects(fetchPubMedEvidence("public literature",2,f.impl),/PUBMED_/);assert.equal(f.calls.length,1);
  }
});
test("invalid input no call",async()=>{const f=fake();await assert.rejects(fetchPubMedEvidence("public literature",11,f.impl),/PUBMED_INPUT/);assert.equal(f.calls.length,0)});
test("network error no retry or raw message",async()=>{let calls=0;await assert.rejects(fetchPubMedEvidence("public literature",2,async()=>{calls++;throw Error("raw sensitive fixture")}),/^Error: PUBMED_TRANSPORT$/);assert.equal(calls,1);});
