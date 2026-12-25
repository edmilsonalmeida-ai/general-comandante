import test from "node:test";
import assert from "node:assert/strict";
import {createBrowserVault,ownerHash} from "../src/browser-vault.mjs";
import {makeLockFixture} from "./web-locks-fixture.mjs";
const pw="synthetic web lock password 123",next="synthetic new password 456";
const f=n=>({classification:"synthetic",kind:"fixture",events:[{date:"2000-01-01",event:"fixture "+n}]});
function deferred(){let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};}
function store(){
 let value=null,hook=null,writes=0;
 return {read:async()=>value,write:async text=>{writes++;if(hook)await hook();value=text;},hook:h=>{hook=h;},count:()=>writes};
}
async function pair(factory=createBrowserVault,locks=makeLockFixture()){
 const owner=await ownerHash("synthetic-cooperative-owner"),storage=store();
 const a=factory({owner,storage,locks}),b=factory({owner,storage,locks});
 await a.create(pw);await b.unlock(pw);return {a,b,owner,storage,locks};
}
function gateWrite(storage){
 const entered=deferred(),release=deferred();
 storage.hook(async()=>{entered.resolve();await release.promise;});
 return {entered:entered.promise,release:()=>{storage.hook(null);release.resolve();}};
}
test("same owner write conflict refuses second writer and explicit retry preserves both",async()=>{
 const {a,b,storage,locks,owner}=await pair();const gate=gateWrite(storage);
 const first=a.addFixture(f(1));
 await gate.entered;
 try{await assert.rejects(()=>b.addFixture(f(2)),/VAULT_WRITE_BUSY/);
  assert.equal(storage.count(),2); // create + unfinished first append
  assert.equal((await b.list()).length,0); // snapshot before write commits
 }finally{gate.release();}
 const id1=await first,id2=await b.addFixture(f(2));
 const rows=await a.list();assert.deepEqual(rows.map(r=>r.id),[id1,id2]);
 assert(locks.log.every(x=>x==="horus-v02:write:"+owner));
});
test("create against restore in same owner cannot replace existing vault",async()=>{
 const {a,owner,locks}=await pair();const backup=await a.backup(),storage=store();
 const x=createBrowserVault({owner,storage,locks}),y=createBrowserVault({owner,storage,locks});
 const gate=gateWrite(storage),pending=x.create(pw);await gate.entered;
 try{await assert.rejects(()=>y.restore(backup,pw),/VAULT_WRITE_BUSY/);}finally{gate.release();}
 await pending;const existing=await storage.read();
 await assert.rejects(()=>y.restore(backup,pw),/existente preservado/);
 assert.equal(await storage.read(),existing);assert.equal(storage.count(),1);
});
test("rotation conflict blocks old writer and stale envelope remains invalid after release",async()=>{
 const {a,b,storage}=await pair(),gate=gateWrite(storage);
 const pending=a.changePassword(pw,next);await gate.entered;
 try{await assert.rejects(()=>b.addFixture(f(1)),/VAULT_WRITE_BUSY/);}finally{gate.release();}
 await pending;const existing=await storage.read();
 await assert.rejects(()=>b.addFixture(f(1)),/VAULT_KEY_CHANGED/);
 assert.equal(await storage.read(),existing);
 await b.unlock(next);assert.equal((await b.list()).length,0);
});
test("missing lock API denies every write, preserves unlock/list/exists/backup",async()=>{
 const {a,owner,storage}=await pair();await a.addFixture(f(1));
 const backup=await a.backup(),before=storage.count();
 const readonly=createBrowserVault({owner,storage,locks:null});
 assert.equal(await readonly.exists(),true);await readonly.unlock(pw);
 assert.equal((await readonly.list()).length,1);assert.equal(await readonly.backup(),backup);
 for(const call of [()=>readonly.create(pw),()=>readonly.addFixture(f(2)),()=>readonly.restore(backup,pw),()=>readonly.changePassword(pw,next)])
  await assert.rejects(call,/VAULT_WRITE_LOCK_UNAVAILABLE/);
 assert.equal(storage.count(),before);assert.equal(await storage.read(),backup);
});
test("wrong lock identity and request denial are fail-closed",async()=>{
 for(const locks of [{request:async(n,o,cb)=>cb({name:n+"wrong",mode:"exclusive"})},{request:async()=>{throw Error("SecurityError");}}]){
  const owner=await ownerHash("synthetic-lock-invalid"),storage=store(),v=createBrowserVault({owner,storage,locks});
  await assert.rejects(()=>v.create(pw),/VAULT_WRITE_LOCK_INVALID|SecurityError/);
  assert.equal(storage.count(),0);
 }
});
test("different owner lock lanes allow independent writes",async()=>{
 const {a,storage,locks}=await pair(),other=await ownerHash("synthetic-another-owner"),otherStorage=store();
 const b=createBrowserVault({owner:other,storage:otherStorage,locks});
 const gate=gateWrite(storage),pending=a.addFixture(f(1));await gate.entered;
 try{await b.create(pw);await b.addFixture(f(2));assert.equal((await b.list()).length,1);}finally{gate.release();}
 await pending;assert.equal((await a.list()).length,1);
});
test("error under lock releases lane and no data bypasses integrity checks",async()=>{
 const {a,b,storage}=await pair(),before=await storage.read();
 await assert.rejects(()=>a.addFixture({classification:"other"}),/SYNTHETIC_ONLY/);
 assert.equal(await storage.read(),before);
 await b.addFixture(f(1));assert.equal((await a.list()).length,1);
});
test("lock while request is awaiting grant refuses stale mutation without write",async()=>{
 const entered=deferred(),release=deferred();
 const locks={async request(name,options,cb){entered.resolve();await release.promise;return cb({name,mode:"exclusive"});}};
 const owner=await ownerHash("synthetic-grant-boundary"),storage=store(),v=createBrowserVault({owner,storage,locks});
 const pending=v.create(pw);await entered.promise;v.lock();release.resolve();
 await assert.rejects(pending,/VAULT_LOCKED/);assert.equal(storage.count(),0);
});
