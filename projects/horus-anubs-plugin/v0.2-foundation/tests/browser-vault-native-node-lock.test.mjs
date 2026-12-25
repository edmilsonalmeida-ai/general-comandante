import test from "node:test";
import assert from "node:assert/strict";
import {createBrowserVault,ownerHash} from "../src/browser-vault.mjs";
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};
test("native Node lock manager rejects overlapping write, retry preserves both",async()=>{
  // Node 24 native lock manager, NOT a browser or inter-host proof.
  assert.equal(typeof navigator.locks?.request,"function");
  const owner=await ownerHash("horus-native-node-fixture"),pw="synthetic native lock test password 123";
  let value=null,hook=null;
  const storage={read:async()=>value,write:async s=>{if(hook)await hook();value=s;}};
  const a=createBrowserVault({owner,storage}),b=createBrowserVault({owner,storage});
  await a.create(pw);await b.unlock(pw);
  const entered=deferred(),released=deferred();hook=()=>{entered.resolve();return released.promise;};
  const f=n=>({classification:"synthetic",kind:"fixture",events:[{date:"2026-01-02",event:"SYNTHETIC_"+n}]});
  const pending=a.addFixture(f(1));await entered.promise;
  try {await assert.rejects(b.addFixture(f(2)),/VAULT_WRITE_BUSY/);}
  finally {hook=null;released.resolve();}
  const one=await pending,two=await b.addFixture(f(2));
  assert.deepEqual((await a.list()).map(x=>x.id),[one,two]);
  assert.deepEqual((await b.list()).map(x=>x.id),[one,two]);
  a.lock();b.lock();value=null;
});
