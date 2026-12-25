import test from "node:test";
import assert from "node:assert/strict";
import {createBrowserVault as nativeCreateBrowserVault,ownerHash} from "../src/browser-vault.mjs";
import {makeLockFixture} from "./web-locks-fixture.mjs";
const fixtureLocks=makeLockFixture();
const createBrowserVault=options=>nativeCreateBrowserVault({...options,locks:fixtureLocks});


const pw="synthetic fixture password only 123", next="synthetic fixture new password 456";
const fixture={classification:"synthetic",kind:"fixture",events:[{date:"2001-01-01",event:"synthetic fixture only",source:"synthetic",confidence:"high"}]};
function storage(){
 let text=null,hook=null;
 return {read:async()=>hook?hook(()=>text):text,write:async value=>{text=value;},
         raw:()=>text,set:value=>{text=value;},hook:value=>{hook=value;}};
}
async function setup(){
 const owner=await ownerHash("synthetic-vault-audit-owner"),s=storage(),v=createBrowserVault({owner,storage:s});
 await v.create(pw);await v.addFixture(fixture);return {owner,s,v};
}
function gatedRead(s){
 let release,entered;
 const reached=new Promise(resolve=>entered=resolve),gate=new Promise(resolve=>release=resolve);
 s.hook(async get=>{entered();await gate;return get();});
 return {reached,release:()=>{s.hook(null);release();}};
}

test("unlocked append must not resign a modified index or erase prior records",async()=>{
 const {s,v}=await setup();
 const d=JSON.parse(s.raw());d.records=[];s.set(JSON.stringify(d));
 const corrupt=s.raw();
 await assert.rejects(()=>v.addFixture(fixture),/VAULT_INTEGRITY_INVALID/);
 assert.equal(s.raw(),corrupt);
 await assert.rejects(()=>v.list(),/VAULT_LOCKED/);
 await assert.rejects(()=>v.unlock(pw));
});

test("unlocked append refuses existing ciphertext mutation",async()=>{
 const {s,v}=await setup(),d=JSON.parse(s.raw());
 d.records[0].ciphertext=(d.records[0].ciphertext[0]==="A"?"B":"A")+d.records[0].ciphertext.slice(1);
 s.set(JSON.stringify(d));const corrupt=s.raw();
 await assert.rejects(()=>v.addFixture(fixture),/VAULT_INTEGRITY_INVALID/);
 assert.equal(s.raw(),corrupt);
});

test("password rotation refuses unauthenticated index before writing",async()=>{
 const {s,v}=await setup(),d=JSON.parse(s.raw());d.records=[];s.set(JSON.stringify(d));
 const corrupt=s.raw();
 await assert.rejects(()=>v.changePassword(pw,next),/VAULT_INTEGRITY_INVALID/);
 assert.equal(s.raw(),corrupt);
 await assert.rejects(()=>v.list(),/VAULT_LOCKED/);
});

test("explicit lock during unlock cannot install a stale key",async()=>{
 const {s,v}=await setup();v.lock();const gate=gatedRead(s);
 const pending=v.unlock(pw);await gate.reached;v.lock();gate.release();
 await assert.rejects(pending,/VAULT_LOCKED/);
 await assert.rejects(()=>v.list(),/VAULT_LOCKED/);
});

test("lock during list cannot return decrypted fixture after lock",async()=>{
 const {s,v}=await setup(),gate=gatedRead(s);
 const pending=v.list();await gate.reached;v.lock();gate.release();
 await assert.rejects(pending,/VAULT_LOCKED/);
 await assert.rejects(()=>v.list(),/VAULT_LOCKED/);
});

test("lock before in-flight append preserves storage",async()=>{
 const {s,v}=await setup(),before=s.raw(),gate=gatedRead(s);
 const pending=v.addFixture(fixture);await gate.reached;v.lock();gate.release();
 await assert.rejects(pending,/VAULT_LOCKED/);
 assert.equal(s.raw(),before);
});

test("same-instance concurrent append refuses overlap without loss",async()=>{
 const {v}=await setup();
 const settled=await Promise.allSettled([v.addFixture(fixture),v.addFixture(fixture)]);
 assert.equal(settled.filter(x=>x.status==="fulfilled").length,1);
 assert.match(settled.find(x=>x.status==="rejected").reason.message,/VAULT_BUSY/);
 assert.equal((await v.list()).length,2);
});

test("change detected between read snapshot and write is not overwritten",async()=>{
 const {s,v}=await setup();let reads=0;
 const altered=JSON.parse(s.raw());altered.records=[];const alteredText=JSON.stringify(altered);
 s.hook(async get=>{if(++reads===2)s.set(alteredText);return get();});
 await assert.rejects(()=>v.addFixture(fixture),/VAULT_CHANGED/);
 assert.equal(s.raw(),alteredText);
});

test("empty existing document is not treated as absent or overwritten",async()=>{
 const owner=await ownerHash("synthetic-empty-owner"),s=storage(),v=createBrowserVault({owner,storage:s});
 s.set("");
 await assert.rejects(()=>v.create(pw),/Cofre já existe/);
 assert.equal(s.raw(),"");
});

test("authenticated record id cannot be overridden by fixture payload id",async()=>{
 const {v}=await setup();
 const id=await v.addFixture({...fixture,id:"synthetic-spoof"});
 assert.equal((await v.list()).find(x=>x.id===id)?.id,id);
 assert.equal((await v.list()).some(x=>x.id==="synthetic-spoof"),false);
});


test("rotation in another instance invalidates stale unlocked envelope on access",async()=>{
 const {owner,s,v}=await setup();
 const other=createBrowserVault({owner,storage:s});await other.unlock(pw);
 await v.changePassword(pw,next);
 const before=s.raw();
 await assert.rejects(()=>other.addFixture(fixture),/VAULT_KEY_CHANGED/);
 assert.equal(s.raw(),before);
 await assert.rejects(()=>other.list(),/VAULT_LOCKED/);
 await assert.rejects(()=>other.unlock(pw));
 await other.unlock(next);assert.equal((await other.list()).length,1);
});
