import { randomBytes, randomUUID, createCipheriv, createDecipheriv, createSecretKey, createHash } from "node:crypto";
const domains = new Set(["clinical", "host", "viral", "reservoir", "immune"]);
const operations = new Set(["seal", "open", "manifest"]);
const fail = code => { throw new Error(code); };
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const contextBytes = e => Buffer.from(JSON.stringify([e.version,e.owner,e.domain,e.classification,e.record_id,e.created_at,e.expires_at]));
// Local synthetic prototype. resolveIdentity MUST eventually be a trusted
// server-side Sites adapter; request bodies/headers supplied by clients are not identity.
export function createSyntheticFoundation({resolveIdentity, now=()=>Date.now(), ttlMs=3600000, maxBytes=1048576}={}) {
 if(typeof resolveIdentity!=="function") fail("IDENTITY_ADAPTER_REQUIRED");
 if(!Number.isSafeInteger(ttlMs)||ttlMs<1||ttlMs>86400000) fail("INVALID_RETENTION");
 if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>1048576) fail("INVALID_LIMIT");
 const key=createSecretKey(randomBytes(32)); // Memory only. Never exported or logged.
 const deleted=new Set();
 function authorize({owner,domain,classification,operation}) {
  const identity=resolveIdentity();
  if(!identity || typeof identity.subject!=="string" || !identity.subject) fail("UNAUTHENTICATED");
  if(typeof owner!=="string" || identity.subject!==owner) fail("FORBIDDEN");
  if(classification!=="synthetic") fail("SYNTHETIC_ONLY");
  if(!domains.has(domain)) fail("INVALID_DOMAIN");
  if(!operations.has(operation)) fail("INVALID_OPERATION");
  if(!Array.isArray(identity.scopes)||!identity.scopes.includes("horus:"+operation)) fail("INSUFFICIENT_SCOPE");
 }
 function seal({owner,domain,classification,payload}) {
  authorize({owner,domain,classification,operation:"seal"});
  const bytes=Buffer.from(JSON.stringify(payload));
  if(bytes.length>maxBytes) fail("PAYLOAD_TOO_LARGE");
  const created=now();
  const e={version:"0.2.0-alpha.1",owner,domain,classification,record_id:randomUUID(),created_at:created,expires_at:created+ttlMs,algorithm:"AES-256-GCM"};
  const iv=randomBytes(12);
  const cipher=createCipheriv("aes-256-gcm",key,iv,{authTagLength:16});
  cipher.setAAD(contextBytes(e));
  const ciphertext=Buffer.concat([cipher.update(bytes),cipher.final()]);
  bytes.fill(0);
  return {...e,iv:iv.toString("base64"),tag:cipher.getAuthTag().toString("base64"),ciphertext:ciphertext.toString("base64")};
 }
 function open({owner,domain,classification,envelope}) {
  authorize({owner,domain,classification,operation:"open"});
  if(!envelope||envelope.owner!==owner||envelope.domain!==domain||envelope.classification!==classification) fail("CONTEXT_MISMATCH");
  if(deleted.has(envelope.record_id)) fail("DELETED");
  if(!Number.isSafeInteger(envelope.expires_at)||envelope.expires_at<=now()) fail("EXPIRED");
  if(envelope.algorithm!=="AES-256-GCM"||envelope.version!=="0.2.0-alpha.1") fail("INVALID_ENVELOPE");
  try {
   const iv=Buffer.from(envelope.iv,"base64"),tag=Buffer.from(envelope.tag,"base64"),ciphertext=Buffer.from(envelope.ciphertext,"base64");
   if(iv.length!==12||tag.length!==16||ciphertext.length>maxBytes) fail("INVALID_ENVELOPE");
   const decipher=createDecipheriv("aes-256-gcm",key,iv,{authTagLength:16});
   decipher.setAAD(contextBytes(envelope));decipher.setAuthTag(tag);
   const bytes=Buffer.concat([decipher.update(ciphertext),decipher.final()]);
   try {return JSON.parse(bytes.toString("utf8"));} finally {bytes.fill(0);}
  } catch { fail("INTEGRITY_FAILED"); }
 }
 function revoke({owner,domain,classification,envelope}) {
  // Revoke is an INTERNAL local control, never a new MCP tool.
  authorize({owner,domain,classification,operation:"seal"});
  if(!envelope||envelope.owner!==owner||envelope.domain!==domain||envelope.classification!==classification) fail("CONTEXT_MISMATCH");
  deleted.add(envelope.record_id);
 }
 function manifest({owner,domain,classification,bytes,toolVersion,referenceVersion}) {
  authorize({owner,domain,classification,operation:"manifest"});
  if(!(bytes instanceof Uint8Array)||bytes.byteLength>maxBytes) fail("INVALID_LOCAL_BYTES");
  if(typeof toolVersion!=="string"||!toolVersion||typeof referenceVersion!=="string"||!referenceVersion) fail("VERSIONS_REQUIRED");
  return {classification:"synthetic",domain,sha256:hash(bytes),byte_length:bytes.byteLength,tool_version:toolVersion,reference_version:referenceVersion,method:"local_hash_only",analysis_performed:false,uploaded:false,stored:false};
 }
 return Object.freeze({authorize,seal,open,revoke,manifest});
}
export function safeAuditEvent({operation,status}={}) {
 if(!operations.has(operation)||!["allow","deny"].includes(status)) fail("INVALID_AUDIT_EVENT");
 return {component:"horus-v02-foundation",operation,status};
}
