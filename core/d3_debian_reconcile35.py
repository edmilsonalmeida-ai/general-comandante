"""Read-only reconciliation of one stopped fixed Debian LAB installation.
Never boot, terminate, register, unregister, alter ACLs, download or write.
"""
from contextlib import ExitStack
import hashlib,json,os,pathlib,re,shutil,sys,time
from core import d3_debian_install35 as old
from core import d3_debian_install_policy as p
from core import p2_windows_store35 as store
from core import p2_windows_filesystem35 as fs

WORKFLOW=".github/workflows/general35-d3-debian-reconcile-lab.yml"
EXPECTED={**old.EXPECTED,"GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/"+WORKFLOW+"@refs/heads/main"}
SHA=re.compile(r"[0-9a-f]{64}\Z")
STATES=p.STATES[:-1]  # Actual install driver never writes READY_PUBLIC.
TLS_KEYS=("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR")
MAX_JOURNAL=4096
REASONS=frozenset(("REG_DEFAULT","REG_COUNT","REG_GUID","REG_TYPES","REG_VALUE","REG_DRIFT","REG_NAMES","REG_BASE",
                   "REG_INVENTORY","WSL_COMMAND","WSL_OUTPUT_BOUND","WSL_ENCODING","WSL_NUL","WSL_INVENTORY",
                   "WSL_DUPLICATE","DISTRO_NOT_STOPPED","WSL_DEFAULT","WSL_DEFAULT_UNKNOWN","WSL_DEFAULT_AMBIGUOUS","WSL_NEW_VERSION",
                   "JOURNAL_EMPTY","JOURNAL_SHAPE","JOURNAL_STATES","JOURNAL_HASH","JOURNAL_BOUND",
                   "ROOTFS_SIZE","DERIVED_SIZE","HOLD_FAILED","FILE_CHANGED","FILE_BOUND","HASH_DEADLINE"))
def need(ok,reason="CHECK_FAILED"):
    if not ok:raise ValueError(reason)
def why(exc):
    if type(exc) is ValueError and len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in REASONS:return exc.args[0]
    if type(exc) is store.StoreStop:return store.reason(exc)
    if type(exc) is fs.FsStop:return fs.diagnostic_reason(exc)
    return "CHECK_FAILED"
def context(env):
    need(all(env.get(k)==v for k,v in EXPECTED.items()) and env.get("RUNNER_DEBUG")!="1")
    sha=env.get("GITHUB_SHA","");run=env.get("GITHUB_RUN_ID","")
    need(re.fullmatch("[0-9a-f]{40}",sha) and env.get("GITHUB_WORKFLOW_SHA")==sha and re.fullmatch("[1-9][0-9]{0,19}",run))
    need(env.get("SystemRoot","").casefold()==r"c:\windows")
    safe={k:v for k,v in env.items() if k.upper() in old.SAFE_ENV};safe["PATH"]=r"C:\Windows\System32"
    return safe
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def identity_hash(identity):
    return hashlib.sha256(b"D3-RECONCILE-FILEID-V1\0"+canonical(list(identity))).hexdigest()
def tls_presence(env):
    keys={k.upper() for k in env}
    return {name:name in keys for name in TLS_KEYS}
def journal(raw):
    need(type(raw) is bytes and len(raw)<=MAX_JOURNAL,"JOURNAL_BOUND")
    need(raw,"JOURNAL_EMPTY")
    need(raw.endswith(b"\n"),"JOURNAL_SHAPE")
    lines=raw.splitlines();need(0<len(lines)<=len(STATES),"JOURNAL_STATES")
    result=[]
    for i,line in enumerate(lines):
        def unique(pairs):
            need(len(dict(pairs))==len(pairs),"JOURNAL_SHAPE");return dict(pairs)
        try:r=json.loads(line,object_pairs_hook=unique)
        except Exception:raise ValueError("JOURNAL_SHAPE") from None
        state=STATES[i];fields={"state"}|({"source_sha256","derived_sha256"} if state=="ROOTFS_VERIFIED" else set())
        need(type(r) is dict and r.keys()==fields and r["state"]==state and canonical(r)==line,"JOURNAL_STATES")
        if state=="ROOTFS_VERIFIED":
            need(r["source_sha256"]==p.ROOTFS_SHA and type(r["derived_sha256"]) is str and SHA.fullmatch(r["derived_sha256"]),"JOURNAL_HASH")
        result.append(r)
    return {"states":[row["state"] for row in result],"source_pin":result[1]["source_sha256"] if len(result)>1 else None,
            "derived_pin":result[1]["derived_sha256"] if len(result)>1 else None}
def registration(snapshot,instance):
    default,rows=snapshot
    found=[(key,row) for key,row in rows.items() if row[0].casefold()==p.NAME.casefold()]
    need(len(found)<=1,"REG_NAMES")
    if not found:return {"present":False,"exact_name":None,"wsl2":None,"base_match":None,"new_is_default":None}
    key,(name,version,base)=found[0]
    try:old.canonical_base(base,instance);match=True
    except ValueError:match=False
    return {"present":True,"exact_name":name==p.NAME,"wsl2":type(version) is int and version==2,
            "base_match":match,"new_is_default":key==default}

def observe_file(api,path,sid,volume,kind,limit=None,deadline=None):
    # Check existence via existing read-only metadata API; only error2 is absence.
    with api.handle(path,absent_ok=True) as h:
        if h is None:return {"present":False}
    # Deny write/delete sharing while reading exact known files.
    q=api.open(str(path),0x20080,1,None,3,0x00200080,None)
    need(q not in (None,api.invalid),"HOLD_FAILED")
    try:
        def guard():
            meta=api.metadata(q);ident=fs.metadata(meta,directory=False,volume=volume)
            api.object_integrity(q);row=api.read_acl(q)
            store.verify_acl(row,sid,"database" if kind!="disk" or row["protected"] else "rollback")
            return ident,meta["size"],row
        ident,size,acl=guard()
        result={"present":True,"id_sha256":identity_hash(ident),"size":size,"acl_verified":True}
        if kind=="disk":return result
        need(type(limit) is int and 0<=size<=limit,"FILE_BOUND")
        with open(path,"rb") as f:
            need(old.open_metadata(api,f,volume)==(ident,size),"FILE_CHANGED")
            h=hashlib.sha256();n=0;body=bytearray() if kind=="journal" else None
            while True:
                need(time.monotonic()<deadline,"HASH_DEADLINE")
                b=f.read(min(1024*1024,limit+1-n))
                if not b:break
                n+=len(b);need(n<=limit,"FILE_BOUND");h.update(b)
                if body is not None:body.extend(b)
            need(n==size and old.open_metadata(api,f,volume)==(ident,size),"FILE_CHANGED")
        need(guard()==(ident,size,acl),"FILE_CHANGED")
        result["sha256"]=h.hexdigest()
        if kind=="journal":
            try:result["journal"]=journal(bytes(body));result["journal_valid"]=True
            except Exception as e:result["journal_valid"]=False;result["journal_reason"]=why(e)
        return result
    finally:need(api.close(q),"HOLD_FAILED")

def classify(result):
    root=result["root"];reg=result["registry"];files=result["files"]
    if root is not None and not root["present"]:
        if reg is not None and reg["present"]:return "REGISTRATION_PRESENT_ROOT_ABSENT"
        return "NO_ROOT_OBSERVED"
    if root is None:return "ROOT_UNPROVEN"
    j=files.get("journal")
    if j is None:return "JOURNAL_UNPROVEN"
    if not j.get("present"):return "ROOT_PRESENT_JOURNAL_ABSENT"
    if not j.get("journal_valid"):return "JOURNAL_INVALID"
    return "LAST_STATE_"+j["journal"]["states"][-1]

def latch_filesystem(result,verified):
    result["filesystem_fence_verified"]=verified is True
    if verified is not True:
        result["root"]=None;result["instance"]=None;result["files"]={}
        result["stages"]["FINAL_FENCE"]="CHECK_FAILED"
    else:result["stages"]["FINAL_FENCE"]="OBSERVED"
    return finalize(result)

def finalize(result):
    if result.get("filesystem_fence_verified") is not True or result.get("stages",{}).get("FINAL_FENCE")!="OBSERVED":
        result["filesystem_fence_verified"]=False
        result["root"]=None;result["instance"]=None;result["files"]={}
        for key in ("ROOT","INSTANCE","JOURNAL","SOURCE","DERIVED","DISK"):
            if key in result.get("stages",{}):result["stages"][key]="UNPROVEN"
    result["observed_checkpoint"]=classify(result)
    j=result["files"].get("journal");src=result["files"].get("source");derived=result["files"].get("derived")
    result["source_matches_official"]=None if not src or "sha256" not in src else src["sha256"]==p.ROOTFS_SHA and src["size"]==p.ROOTFS_BYTES
    result["derived_matches_journal"]=None
    if j and j.get("journal_valid") and j["journal"]["derived_pin"] and derived and "sha256" in derived:
        result["derived_matches_journal"]=derived["sha256"]==j["journal"]["derived_pin"]
    return result

def native():
    need(sys.platform=="win32" and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
    env=context(os.environ)
    result={"status":"D3_DEBIAN_RECONCILIATION_READ_ONLY","previous_run":"52163434926",
            "historical_default_unchanged_proven":False,"tls_env_present":tls_presence(os.environ),
            "registry":None,"wsl_list_consistent":None,"new_stopped_verified":None,"filesystem_fence_verified":False,"root":None,"instance":None,"files":{},
            "stages":{},"writes":0,"runtime_ready":False,"heldout_allowed":False,"paid_usd":0}
    def stage(key,action):
        try:
            value=action();result["stages"][key]="OBSERVED";return value
        except Exception as exc:
            result["stages"][key]=why(exc);return None
    # Public context/identity before any filesystem access.
    local=stage("PROFILE",lambda:store.Native().local())
    if local is None:return finalize(result)
    root,source,instance=map(pathlib.Path,p.target_paths(str(local)))
    result["current_disk_budget_ok"]=stage("DISK_BUDGET",lambda:shutil.disk_usage(local).free>=p.MIN_FREE)
    snapshot=stage("REGISTRY",lambda:old.registry(env))
    if snapshot is not None:
        result["registry"]=stage("REGISTRATION",lambda:registration(snapshot,instance))
        # List-only WSL commands; source executable fixed and no distro execution.
        wsl=pathlib.Path(old.WSL)
        if wsl.is_file() and wsl.resolve(strict=True)==wsl:
            current=stage("WSL_LIST",lambda:old.names(env,new=bool(result["registry"] and result["registry"]["exact_name"])))
            if current is not None:
                default,rows=snapshot;n,d=current
                result["wsl_list_consistent"]=set(n)=={r[0] for r in rows.values()} and d==rows[default][0]
                reg=result["registry"]
                if result["wsl_list_consistent"] and reg and all(reg[k] is True for k in ("present","exact_name","wsl2","base_match")):
                    result["new_stopped_verified"]=stage("WSL_STOPPED",lambda:(old.stopped(env,n),True)[1]) is True
    api=stage("NATIVE",store.Native)
    if api is None:return finalize(result)
    tok=stage("TOKEN",api.token)
    if tok is None:return finalize(result)
    sid=stage("OWNER",lambda:store.owner(tok));integrity=stage("INTEGRITY",api.process_integrity)
    if sid is None or integrity is None:return finalize(result)
    with ExitStack() as stack:
        references=[];volume=None
        def ancestors():
            nonlocal volume
            for path in [*reversed(local.parents),local]:
                opts={"root":path==pathlib.Path(local.anchor),"local":path==local}
                h=stack.enter_context(api.hold(path,"PATH"))
                entry=store._directory(api,h,sid,volume,**opts);volume=entry[0][0];references.append((h,entry,opts))
            need(len({v[1][0] for v in references})==len(references))
            return True
        if not stage("ANCESTORS",ancestors):return finalize(result)
        scope_ok=True
        def fence():
            nonlocal scope_ok
            try:
                need(scope_ok and api.token()==tok and api.process_integrity()==integrity)
                for h,entry,opts in references:need(store._directory(api,h,sid,volume,**opts)==entry)
            except BaseException:
                scope_ok=False
                raise
        def observed(key,action):
            if not scope_ok:return None
            def guarded():
                fence()
                try:return action()
                finally:fence()
            return stage(key,guarded)
        def directory(path):
            with api.handle(path,absent_ok=True) as h:
                if h is None:return {"present":False}
            h=stack.enter_context(api.hold(path,"DIRECTORY_ACL"))
            entry=store._directory(api,h,sid,volume,private=True)
            references.append((h,entry,{"private":True}));fence()
            return {"present":True,"id_sha256":identity_hash(entry[0]),"acl_verified":True}
        result["root"]=observed("ROOT",lambda:directory(root))
        if result["root"] is None or not result["root"]["present"]:
            return latch_filesystem(result,stage("RECHECK",lambda:(fence(),True)[1]) is True)
        # Parent directory held, strict ACL; only fixed names, no arbitrary enumeration.
        deadline=time.monotonic()+120
        result["files"]["journal"]=observed("JOURNAL",lambda:observe_file(api,root/"admission.jsonl",sid,volume,"journal",MAX_JOURNAL,deadline))
        result["files"]["source"]=observed("SOURCE",lambda:observe_file(api,source,sid,volume,"source",p.ROOTFS_BYTES,deadline))
        result["files"]["derived"]=observed("DERIVED",lambda:observe_file(api,root/"derived.tar",sid,volume,"derived",old.MAX_DERIVED,deadline))
        result["instance"]=observed("INSTANCE",lambda:directory(instance))
        if result["new_stopped_verified"] is True and result["instance"] is not None and result["instance"]["present"]:
            # Fresh list-only check immediately before VHDX metadata; no VHDX read.
            result["new_stopped_verified"]=stage("WSL_STOPPED_RECHECK",lambda:(old.stopped(env,n),True)[1]) is True
            if result["new_stopped_verified"]:
                result["files"]["disk"]=observed("DISK",lambda:observe_file(api,instance/"ext4.vhdx",sid,volume,"disk"))
                result["new_stopped_verified"]=stage("WSL_STOPPED_AFTER",lambda:(old.stopped(env,n),True)[1]) is True
                if not result["new_stopped_verified"]:
                    result["files"].pop("disk",None);result["stages"]["DISK"]="UNPROVEN_RUNNING"
        # No filesystem-derived positives if scope/final fence was lost.
        return latch_filesystem(result,stage("RECHECK",lambda:(fence(),True)[1]) is True)
