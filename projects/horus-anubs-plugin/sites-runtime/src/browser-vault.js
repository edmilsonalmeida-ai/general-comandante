const enc=new TextEncoder(),dec=new TextDecoder();
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const b64=b=>btoa(String.fromCharCode(...new Uint8Array(b)));
const MAX=1048576, ITER=600000;
const aad=(owner,id)=>enc.encode(JSON.stringify(["horus-android-synthetic-v1",owner,id]));
const err=code=>{throw Error(code);};
async function wrappingKey(password,salt) {
 if(typeof password!=="string"||password.length<14||password.length>256)err("Use uma senha de 14 a 256 caracteres.");
 const material=await crypto.subtle.importKey("raw",enc.encode(password),"PBKDF2",false,["deriveKey"]);
 return crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt,iterations:ITER},material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
}
export async function ownerHash(subject) {return [...new Uint8Array(await crypto.subtle.digest("SHA-256",enc.encode(subject)))].map(x=>x.toString(16).padStart(2,"0")).join("");}
export function createBrowserVault({owner,storage,locks}) {
 if(typeof owner!=="string"||!/^[a-f0-9]{64}$/.test(owner)||!storage?.read||!storage?.write)err("INVALID_CONFIGURATION");
 let key=null,keyEnvelope=null,generation=0,busy=false;
 // Same owner and storage partition must share this stable lock name.
 // Web Locks is cooperative, not an authorization boundary, and cannot
 // protect against old/noncooperating scripts or storage outside the scope.
 const writeLockName="horus-v02:write:"+owner;
 const envelope=d=>JSON.stringify([d.salt,d.iv,d.wrappedKey]);
 function invalidate(){key=null;keyEnvelope=null;generation++;}
 function install(next,d){key=next;keyEnvelope=envelope(d);}
 function requireEnvelope(d){
  if(keyEnvelope!==envelope(d)){invalidate();err("VAULT_KEY_CHANGED");}
 }
 function current(epoch){if(epoch!==generation)err("VAULT_LOCKED");}
 async function serial(fn){
  if(busy)err("VAULT_BUSY");
  busy=true;const epoch=generation;
  try{return await fn(epoch);}finally{busy=false;}
 }
 async function mutation(fn){
  return serial(async epoch=>{
   let manager;
   try{manager=locks===undefined?globalThis.navigator?.locks:locks;}
   catch{err("VAULT_WRITE_LOCK_UNAVAILABLE");}
   if(typeof manager?.request!=="function")err("VAULT_WRITE_LOCK_UNAVAILABLE");
   // No queue of passwords or plaintext. An overlapping writer must retry
   // explicitly after the other write completes; no unsafe local fallback.
   return manager.request(writeLockName,{mode:"exclusive",ifAvailable:true},async granted=>{
    current(epoch);
    if(granted===null)err("VAULT_WRITE_BUSY");
    if(granted?.name!==writeLockName||granted.mode!=="exclusive")err("VAULT_WRITE_LOCK_INVALID");
    return fn(epoch);
   });
  });
 }
 async function requireUnchanged(previous,epoch){
  // Retain snapshot check for detectable out-of-protocol storage changes;
  // this is not an atomic CAS against a noncooperating writer.
  const latest=await storage.read();current(epoch);
  if(latest!==previous)err("VAULT_CHANGED");
 }
 async function writeIfUnchanged(previous,text,epoch){
  await requireUnchanged(previous,epoch);
  // Lock could occur at microtask boundary after requireUnchanged.
  current(epoch);await storage.write(text);current(epoch);
 }
 const validate=d=>{
  if(!d||d.format!=="horus-android-synthetic-v1"||d.owner!==owner||d.iterations!==ITER||d.classification!=="synthetic"||!Array.isArray(d.records)||d.records.length>100)err("INVALID_BACKUP");
  for(const f of ["salt","iv","wrappedKey","manifestIv","manifestTag"])if(typeof d[f]!=="string"||d[f].length>256)err("INVALID_BACKUP");
  if(bytes(d.salt).length!==16||bytes(d.iv).length!==12||bytes(d.wrappedKey).length!==48||bytes(d.manifestIv).length!==12||bytes(d.manifestTag).length!==16)err("INVALID_BACKUP");
  const ids=new Set();
  for(const r of d.records) {
   if(typeof r.id!=="string"||!/^[0-9a-f-]{36}$/.test(r.id)||ids.has(r.id)||typeof r.iv!=="string"||typeof r.ciphertext!=="string"||r.ciphertext.length>MAX||bytes(r.iv).length!==12)err("INVALID_BACKUP");
   ids.add(r.id);
  }
  return d;
 };
 const snapshot=async()=>{const text=await storage.read();if(text===null)err("VAULT_NOT_CREATED");if(typeof text!=="string"||!text.length)err("INVALID_BACKUP");if(text.length>MAX)err("BACKUP_TOO_LARGE");return {text,document:validate(JSON.parse(text))};};
 async function unlockDocument(d,password) {
  const wrap=await wrappingKey(password,bytes(d.salt));
  let raw;
  try {raw=new Uint8Array(await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(d.iv),additionalData:aad(owner,"key")},wrap,bytes(d.wrappedKey)));}
  catch {err("Senha incorreta ou backup alterado.");}
  try{return await crypto.subtle.importKey("raw",raw,{name:"AES-GCM"},false,["encrypt","decrypt"]);}finally{raw.fill(0);}
 }
 async function authenticateIndex(d,usingKey) {
  const manifestIv=crypto.getRandomValues(new Uint8Array(12));
  d.manifestIv=b64(manifestIv);
  d.manifestTag=b64(await crypto.subtle.encrypt({name:"AES-GCM",iv:manifestIv,additionalData:enc.encode(JSON.stringify(["index",owner,d.records]))},usingKey,new Uint8Array()));
 }
 async function readRecords(d,usingKey) {
  await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(d.manifestIv),additionalData:enc.encode(JSON.stringify(["index",owner,d.records]))},usingKey,bytes(d.manifestTag));
  const out=[];
  for(const r of d.records) {
   const plain=await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(r.iv),additionalData:aad(owner,r.id)},usingKey,bytes(r.ciphertext));
   let value;try{value=JSON.parse(dec.decode(plain));}finally{new Uint8Array(plain).fill(0);}
   if(value.classification!=="synthetic"||value.kind!=="fixture"||!Array.isArray(value.events)||value.events.length>200)err("SYNTHETIC_ONLY");
   out.push({...value,id:r.id});
  }
  return out;
 }
 return Object.freeze({
  async exists(){return (await storage.read())!==null;},
  async create(password){return mutation(async epoch=>{
   key=null;keyEnvelope=null;
   if((await storage.read())!==null)err("Cofre já existe; desbloqueie ou restaure uma cópia.");
   current(epoch);
   const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
   const wrap=await wrappingKey(password,salt),raw=crypto.getRandomValues(new Uint8Array(32));
   try {
    const wrappedKey=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,"key")},wrap,raw);
    const next=await crypto.subtle.importKey("raw",raw,{name:"AES-GCM"},false,["encrypt","decrypt"]);
    const document={format:"horus-android-synthetic-v1",owner,classification:"synthetic",iterations:ITER,salt:b64(salt),iv:b64(iv),wrappedKey:b64(wrappedKey),records:[]};
    await authenticateIndex(document,next);current(epoch);
    await writeIfUnchanged(null,JSON.stringify(document),epoch);install(next,document);
   }finally{raw.fill(0);}
  });},
  async unlock(password){return serial(async epoch=>{
   key=null;keyEnvelope=null;const {text:previous,document:d}=await snapshot(),next=await unlockDocument(d,password);
   await readRecords(d,next);await requireUnchanged(previous,epoch);current(epoch);install(next,d);
  });},
  lock(){invalidate();},
  async addFixture(value){return mutation(async epoch=>{
   if(!key)err("VAULT_LOCKED");
   if(value?.classification!=="synthetic"||value.kind!=="fixture"||!Array.isArray(value.events)||value.events.length>200)err("SYNTHETIC_ONLY");
   const usingKey=key,{text:previous,document:d}=await snapshot();
   current(epoch);requireEnvelope(d);
   // NEVER authenticate a new index over unchecked old ciphertext/records.
   try{await readRecords(d,usingKey);}catch{invalidate();err("VAULT_INTEGRITY_INVALID");}
   current(epoch);
   if(d.records.length>=100)err("VAULT_FULL");
   const plain=enc.encode(JSON.stringify(value));if(plain.length>8192)err("PAYLOAD_TOO_LARGE");
   const id=crypto.randomUUID(),iv=crypto.getRandomValues(new Uint8Array(12));
   try{
    const cipher=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,id)},usingKey,plain);
    d.records.push({id,iv:b64(iv),ciphertext:b64(cipher)});await authenticateIndex(d,usingKey);
    const text=JSON.stringify(d);if(text.length>MAX)err("VAULT_FULL");
    await writeIfUnchanged(previous,text,epoch);return id;
   }finally{plain.fill(0);}
  });},
  async list(){return serial(async epoch=>{
   if(!key)err("VAULT_LOCKED");
   const usingKey=key;
   try{const {text:previous,document:d}=await snapshot();current(epoch);requireEnvelope(d);const rows=await readRecords(d,usingKey);await requireUnchanged(previous,epoch);current(epoch);return rows;}
   catch(e){invalidate();throw e;}
  });},
  // Encrypted backup may be exported while locked; this is not a proof of
  // integrity or freshness. Restore/unlock authenticate it.
  async backup(){return serial(async()=>JSON.stringify((await snapshot()).document));},
  async restore(text,password){return mutation(async epoch=>{
   key=null;keyEnvelope=null;if(typeof text!=="string"||text.length>MAX)err("BACKUP_TOO_LARGE");
   const d=validate(JSON.parse(text)),next=await unlockDocument(d,password);await readRecords(d,next);
   current(epoch);
   if((await storage.read())!==null)err("Cofre existente preservado; restaure em um navegador sem cofre.");
   await writeIfUnchanged(null,JSON.stringify(d),epoch);install(next,d);
  });},
  async changePassword(oldPassword,newPassword){return mutation(async epoch=>{
   const {text:previous,document:d}=await snapshot(),next=await unlockDocument(d,oldPassword);
   try{await readRecords(d,next);}catch{invalidate();err("VAULT_INTEGRITY_INVALID");}
   current(epoch);
   const oldWrap=await wrappingKey(oldPassword,bytes(d.salt));
   const raw=new Uint8Array(await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(d.iv),additionalData:aad(owner,"key")},oldWrap,bytes(d.wrappedKey)));
   try{
    const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),wrap=await wrappingKey(newPassword,salt);
    d.salt=b64(salt);d.iv=b64(iv);d.wrappedKey=b64(await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,"key")},wrap,raw));
    await writeIfUnchanged(previous,JSON.stringify(d),epoch);invalidate();
   }finally{raw.fill(0);}
  });}
 });
}

