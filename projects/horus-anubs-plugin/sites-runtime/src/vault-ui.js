import {createBrowserVault,ownerHash} from "/vault-core.js";
const $=id=>document.getElementById(id);let vault=null,unlocked=false,timer;
const message=text=>$("status").textContent=text;
function sync(){const ready=!!vault&&$("consent").checked;for(const id of ["create","unlock","backup","restore","restoreButton"])$(id).disabled=!ready;for(const id of ["fixture","list","lock","change"])$(id).disabled=!(ready&&unlocked);}
function lock(){vault?.lock();unlocked=false;$("password").value="";$("newpassword").value="";$("output").textContent="";$("output").hidden=true;clearTimeout(timer);sync();message("Cofre bloqueado.");}
function activity(){clearTimeout(timer);timer=setTimeout(lock,300000);}
async function action(fn){try{await fn();activity();}catch(e){lock();message(e.message||"Operação falhou.");}finally{$("password").value="";$("newpassword").value="";sync();}}
$("consent").onchange=()=>{if(!$("consent").checked)lock();sync();};
$("create").onclick=()=>action(async()=>{await vault.create($("password").value);unlocked=true;message("Cofre sintético criado neste navegador. Exporte um backup cifrado.");});
$("unlock").onclick=()=>action(async()=>{await vault.unlock($("password").value);unlocked=true;message("Cofre desbloqueado localmente.");});
$("lock").onclick=lock;
$("change").onclick=()=>action(async()=>{await vault.changePassword($("password").value,$("newpassword").value);unlocked=false;message("Senha alterada. Desbloqueie com a nova senha e exporte outro backup.");});
$("fixture").onclick=()=>action(async()=>{await vault.addFixture({classification:"synthetic",kind:"fixture",events:[{date:"2026-01-15",event:"Synthetic biomarker",source:"synthetic-lab",confidence:"high"},{date:"2025-12-01",event:"Synthetic treatment start",source:"synthetic-record",confidence:"high"}]});message("Exemplo fictício cifrado e salvo localmente.");});
$("list").onclick=()=>action(async()=>{const rows=(await vault.list()).flatMap(x=>x.events).sort((a,b)=>a.date.localeCompare(b.date));$("output").textContent=JSON.stringify(rows,null,2);$("output").hidden=false;message("Cronologia de demonstração; nenhum dado enviado ao servidor.");});
$("backup").onclick=()=>action(async()=>{const blob=new Blob([await vault.backup()],{type:"application/json"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="HORUS_BACKUP_SINTETICO_CIFRADO.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);message("Backup cifrado preparado. Guarde também a senha em local seguro.");});
$("restore").onchange=()=>{message($("restore").files[0]?"Backup selecionado. Digite a senha local e toque em Restaurar backup.":"Nenhum backup selecionado.");};
$("restoreButton").onclick=()=>action(async()=>{const file=$("restore").files[0];if(!file)throw Error("Escolha o backup JSON antes de restaurar.");if(file.size>1048576)throw Error("Backup maior que 1 MiB.");await vault.restore(await file.text(),$("password").value);unlocked=true;$("restore").value="";message("Backup restaurado localmente.");});
document.addEventListener("visibilitychange",()=>{if(document.hidden)lock();});window.addEventListener("pagehide",lock);
try{const r=await fetch("/api/session",{credentials:"same-origin",cache:"no-store"});if(!r.ok){$("identity").textContent="Entre com a conta proprietária para testar o cofre.";$("signin").hidden=false;}else{const data=await r.json();const owner=await ownerHash(data.subject),storageKey="horus-v02:"+owner;vault=createBrowserVault({owner,storage:{read:async()=>localStorage.getItem(storageKey),write:async value=>localStorage.setItem(storageKey,value)}});$("identity").textContent="Sessão autenticada. Cofre isolado por conta e navegador.";message(await vault.exists()?"Cofre encontrado. Digite a senha local para desbloquear.":"Aceite o teste e crie uma senha local.");sync();}}catch{message("Não foi possível confirmar a sessão ou o armazenamento do navegador. Nenhum cofre criado.");}

