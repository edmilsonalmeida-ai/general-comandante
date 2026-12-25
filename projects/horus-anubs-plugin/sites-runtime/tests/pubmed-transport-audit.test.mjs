import assert from "node:assert/strict";
import {test} from "node:test";
import * as mod from "../src/pubmed-metadata.js";
globalThis.fetch=()=>{throw Error("network forbidden")};
const id="34446261";
const make=doi=>({uid:id,title:"Fixture public metadata",articleids:[{idtype:"doi",value:doi}]});
const good="10.1002/(SICI)1234-5678(2000)9:2<1::AID-X>3.0.CO;2-Y";
test("legacy DOI syntax accepted",()=>assert.equal(mod.summarizePubMedArticle(id,make(good)).doi,good));
for(const bad of ["https://untrusted.invalid/metadata","javascript:alert(1)","10.1234/","10.1234/a b"]){
  test("invalid DOI "+bad,()=>assert.throws(()=>mod.summarizePubMedArticle(id,make(bad)),/PUBMED_DOI_INVALID/));
}
for(const fault of ["status","media","redirect","length"]){
  test("reject and free response "+fault,async()=>{
    let cancelled=0,signal;
    const body=new ReadableStream({cancel(){cancelled++;}});
    const fetchImpl=async (url,init)=>{
      signal=init.signal;
      return {status:fault==="status"?500:200,redirected:fault==="redirect",
        url,headers:new Headers({"content-type":fault==="media"?"text/html":"application/json",
        ...(fault==="length"?{"content-length":"1048577"}:{})}),body};
    };
    await assert.rejects(mod.fetchPubMedEvidence("public metadata",1,fetchImpl),/PUBMED_/);
    await Promise.resolve();assert.equal(cancelled,1);assert.equal(signal.aborted,true);
  });
}
test("two valid GET fixture responses remain accepted",async()=>{
  let n=0;const fetchImpl=async(url,init)=>{
    n++;const body=new Response(JSON.stringify(n===1?{esearchresult:{idlist:[id]}}:
      {result:{uids:[id],[id]:make(good)}}),{headers:{"Content-Type":"application/json"}});
    return {status:200,redirected:false,url,headers:body.headers,body:body.body};
  };
  const out=await mod.fetchPubMedEvidence("public metadata",1,fetchImpl);assert.equal(out.articles[0].doi,good);assert.equal(n,2);
});
