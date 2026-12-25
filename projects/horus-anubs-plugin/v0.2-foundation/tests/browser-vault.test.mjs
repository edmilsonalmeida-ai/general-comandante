import test from "node:test";
import assert from "node:assert/strict";
import {createBrowserVault as nativeCreateBrowserVault,ownerHash} from "../src/browser-vault.mjs";
import {makeLockFixture} from "./web-locks-fixture.mjs";
const fixtureLocks=makeLockFixture();
const createBrowserVault=options=>nativeCreateBrowserVault({...options,locks:fixtureLocks});

const password="synthetic password only 12345",newPassword="synthetic replacement 12345";
const fixture={classification:"synthetic",kind:"fixture",events:[{date:"2025-12-01",event:"fictitious event",source:"synthetic-record",confidence:"high"}]};
function storage(){let text=null;return {read:async()=>text,write:async t=>{text=t;}};}
async function setup(){const owner=await ownerHash("synthetic-android-owner"),s=storage(),v=createBrowserVault({owner,storage:s});return {owner,s,v};}
test("persistent ciphertext, fresh instance unlock and lock",async()=>{const {owner,s,v}=await setup();await v.create(password);await v.addFixture(fixture);assert.ok(!(await s.read()).includes("fictitious event"));v.lock();await assert.rejects(()=>v.list(),/VAULT_LOCKED/);const other=createBrowserVault({owner,storage:s});await other.unlock(password);assert.equal((await other.list())[0].events[0].event,"fictitious event");});
test("wrong password and modified ciphertext rejected",async()=>{const {s,v}=await setup();await v.create(password);await v.addFixture(fixture);v.lock();await assert.rejects(()=>v.unlock("wrong synthetic password"),/Senha incorreta/);const d=JSON.parse(await s.read());d.records[0].ciphertext=d.records[0].ciphertext.replace(/^./,d.records[0].ciphertext[0]==="A"?"B":"A");await s.write(JSON.stringify(d));await assert.rejects(()=>v.unlock(password));await assert.rejects(()=>v.list(),/VAULT_LOCKED/);});
test("owner isolation, real classification and short passwords blocked",async()=>{const {s,v}=await setup();await assert.rejects(()=>v.create("short"));await v.create(password);await assert.rejects(()=>v.addFixture({...fixture,classification:"real"}),/SYNTHETIC_ONLY/);const other=createBrowserVault({owner:await ownerHash("synthetic-other-owner"),storage:s});await assert.rejects(()=>other.unlock(password),/INVALID_BACKUP/);});
test("encrypted backup recovery and overwrite prevention",async()=>{const {owner,v}=await setup();await v.create(password);await v.addFixture(fixture);const backup=await v.backup(),s2=storage(),v2=createBrowserVault({owner,storage:s2});await v2.restore(backup,password);assert.equal((await v2.list()).length,1);await assert.rejects(()=>v2.restore(backup,password),/existente preservado/);});
test("password rotation preserves records and invalidates old password",async()=>{const {v}=await setup();await v.create(password);await v.addFixture(fixture);await v.changePassword(password,newPassword);await assert.rejects(()=>v.unlock(password));await v.unlock(newPassword);assert.equal((await v.list()).length,1);});
test("backup tampering and invalid KDF rejected",async()=>{const {v}=await setup();await v.create(password);const d=JSON.parse(await v.backup());d.iterations=1;const s=storage(),v2=createBrowserVault({owner:d.owner,storage:s});await assert.rejects(()=>v2.restore(JSON.stringify(d),password),/INVALID_BACKUP/);assert.equal(await s.read(),null);});


test("record removal detected by authenticated index",async()=>{const {s,v}=await setup();await v.create(password);await v.addFixture(fixture);const d=JSON.parse(await s.read());d.records=[];await s.write(JSON.stringify(d));v.lock();await assert.rejects(()=>v.unlock(password));});
