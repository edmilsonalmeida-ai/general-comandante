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
export function createBrowserVault({owner,storage}) {
 if(!/^[a-f0-9]{64}$/.test(owner)||!storage?.read||!storage?.write)err("INVALID_CONFIGURATION");
 let key=null;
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
 const load=async()=>{const s=await storage.read();if(!s)err("VAULT_NOT_CREATED");if(s.length>MAX)err("BACKUP_TOO_LARGE");return validate(JSON.parse(s));};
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
   const value=JSON.parse(dec.decode(plain));new Uint8Array(plain).fill(0);
   if(value.classification!=="synthetic"||value.kind!=="fixture"||!Array.isArray(value.events)||value.events.length>200)err("SYNTHETIC_ONLY");
   out.push({id:r.id,...value});
  }
  return out;
 }
 return Object.freeze({
  async exists(){return !!await storage.read();},
  async create(password){
   if(await storage.read())err("Cofre já existe; desbloqueie ou restaure uma cópia.");
   const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
   const wrap=await wrappingKey(password,salt),raw=crypto.getRandomValues(new Uint8Array(32));
   try {
    const wrappedKey=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,"key")},wrap,raw);
    const next=await crypto.subtle.importKey("raw",raw,{name:"AES-GCM"},false,["encrypt","decrypt"]);
    const document={format:"horus-android-synthetic-v1",owner,classification:"synthetic",iterations:ITER,salt:b64(salt),iv:b64(iv),wrappedKey:b64(wrappedKey),records:[]};await authenticateIndex(document,next);await storage.write(JSON.stringify(document));
    key=next;
   }finally{raw.fill(0);}
  },
  async unlock(password){key=null;const d=await load(),next=await unlockDocument(d,password);await readRecords(d,next);key=next;},
  lock(){key=null;},
  async addFixture(value){
   if(!key)err("VAULT_LOCKED");
   if(value?.classification!=="synthetic"||value.kind!=="fixture"||!Array.isArray(value.events)||value.events.length>200)err("SYNTHETIC_ONLY");
   const d=await load();if(d.records.length>=100)err("VAULT_FULL");
   const plain=enc.encode(JSON.stringify(value));if(plain.length>8192)err("PAYLOAD_TOO_LARGE");
   const id=crypto.randomUUID(),iv=crypto.getRandomValues(new Uint8Array(12));
   try{const cipher=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,id)},key,plain);d.records.push({id,iv:b64(iv),ciphertext:b64(cipher)});await authenticateIndex(d,key);const text=JSON.stringify(d);if(text.length>MAX)err("VAULT_FULL");await storage.write(text);return id;}finally{plain.fill(0);}
  },
  async list(){if(!key)err("VAULT_LOCKED");return readRecords(await load(),key);},
  async backup(){return JSON.stringify(await load());},
  async restore(text,password){
   key=null;if(typeof text!=="string"||text.length>MAX)err("BACKUP_TOO_LARGE");
   const d=validate(JSON.parse(text)),next=await unlockDocument(d,password);await readRecords(d,next);
   // Restore never overwrites an existing vault.
   if(await storage.read())err("Cofre existente preservado; restaure em um navegador sem cofre.");
   await storage.write(JSON.stringify(d));key=next;
  },
  async changePassword(oldPassword,newPassword){
   const d=await load();await unlockDocument(d,oldPassword);
   const oldWrap=await wrappingKey(oldPassword,bytes(d.salt));
   const raw=new Uint8Array(await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(d.iv),additionalData:aad(owner,"key")},oldWrap,bytes(d.wrappedKey)));
   try{const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),wrap=await wrappingKey(newPassword,salt);d.salt=b64(salt);d.iv=b64(iv);d.wrappedKey=b64(await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad(owner,"key")},wrap,raw));await storage.write(JSON.stringify(d));key=null;}finally{raw.fill(0);}
  }
 });
}

