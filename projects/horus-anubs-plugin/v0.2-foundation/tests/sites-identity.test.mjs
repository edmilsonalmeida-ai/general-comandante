import test from "node:test";
import assert from "node:assert/strict";
import { createSitesIdentityResolver } from "../src/sites-identity.mjs";
import { createSyntheticFoundation } from "../src/foundation.mjs";
const subject="synthetic-sites-owner";
const consent={subject,classification:"synthetic",expires_at:2000,revoked:false,scopes:["horus:seal","horus:open","horus:manifest","admin"]};
function resolver(headers={},overrides={}) {return createSitesIdentityResolver({request:new Request("https://synthetic.invalid/mcp",{headers}),isTrustedIngress:()=>true,allowedSubject:subject,getConsent:()=>consent,now:()=>1000,...overrides});}
test("untrusted ingress denied even with forged identity",()=>{assert.equal(resolver({"oai-authenticated-user-id":subject},{isTrustedIngress:()=>false})(),null);});
test("email and service authorization alone are not user identity",()=>{assert.equal(resolver({"oai-authenticated-user-email":"synthetic@example.invalid","OAI-Sites-Authorization":"Bearer synthetic-test"})(),null);});
test("other Sites subject denied",()=>{assert.equal(resolver({"oai-authenticated-user-id":"synthetic-other-user"})(),null);});
test("consent missing expired revoked or non-synthetic denied",()=>{for(const c of [null,{...consent,expires_at:1000},{...consent,revoked:true},{...consent,classification:"real"},{...consent,subject:"synthetic-other-user"}])assert.equal(resolver({"oai-authenticated-user-id":subject},{getConsent:()=>c})(),null);});
test("valid trusted synthetic identity uses server-side scoped consent only",()=>{const r=resolver({"oai-authenticated-user-id":subject,"x-owner":"synthetic-attacker","x-scopes":"admin"});assert.deepEqual(r(),{subject,scopes:["horus:seal","horus:open","horus:manifest"]});const f=createSyntheticFoundation({resolveIdentity:r});const q={owner:subject,domain:"clinical",classification:"synthetic",payload:{fixture:"synthetic"}};assert.deepEqual(f.open({...q,envelope:f.seal(q)}),q.payload);assert.throws(()=>f.seal({...q,owner:"synthetic-attacker"}),/FORBIDDEN/);});
test("default ingress contract is denied until platform integration exists",()=>{const request=new Request("https://synthetic.invalid",{headers:{"oai-authenticated-user-id":subject}});assert.equal(createSitesIdentityResolver({request,allowedSubject:subject,getConsent:()=>consent})(),null);});
