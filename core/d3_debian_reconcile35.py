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
VHDX_PRIOR_RUN="52194944691"
VHDX_ANCHOR={
    "root":"9ccac9403f151f197b9486ea4a6551768322e52791784725ef0b1d6f1d293f20",
    "instance":"200fec2bc13959e551cb65e8bc2956a053657825c0205ab6b65559d214e1f904",
    "journal":{"id_sha256":"f0d981971ffe196968ce32ca5a7130ec77bb480f76cc265a81a7d17a2beee94d","size":244,
               "sha256":"73b5f151b8941250bc4f391598f80f469896da22586ea677924e21ac5fd66154"},
    "source":{"id_sha256":"f387c6c484f3d4dad4dc5aaf5c295f22fab745113f1710bfb3e05611e2f6cfb3","size":89228801,
              "sha256":"5ec7dc68216e75d1d4d4761474e99d8461a98d316537110314b137122a879e0f"},
    "derived":{"id_sha256":"14333c4d5def316fc06ea29c45ec16d5c3a23901f907b027c394bb984122cd40","size":237998080,
               "sha256":"7c98f43c8c060c12151c1ffe516ba12ca91a9ea485233af0252eccac0704b486"},
}
REASONS=frozenset(("REG_DEFAULT","REG_COUNT","REG_GUID","REG_TYPES","REG_VALUE","REG_DRIFT","REG_NAMES","REG_BASE",
                   "REG_INVENTORY","WSL_COMMAND","WSL_OUTPUT_BOUND","WSL_ENCODING","WSL_NUL","WSL_INVENTORY",
                   "WSL_DUPLICATE","DISTRO_NOT_STOPPED","WSL_DEFAULT","WSL_DEFAULT_UNKNOWN","WSL_DEFAULT_AMBIGUOUS","WSL_NEW_VERSION",
                   "JOURNAL_EMPTY","JOURNAL_SHAPE","JOURNAL_STATES","JOURNAL_HASH","JOURNAL_BOUND",
                   "ROOTFS_SIZE","DERIVED_SIZE","HOLD_FAILED","FILE_CHANGED","FILE_BOUND","HASH_DEADLINE","ACL_DIAG_SHAPE","ACL_DIAG_CONSISTENCY"))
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

def observe_file(api,path,sid,volume,kind,limit=None,deadline=None,*,retained=None,checks=None):
    # Check existence via existing read-only metadata API; only error2 is absence.
    with api.handle(path,absent_ok=True) as h:
        if h is None:return {"present":False}
    # Deny write/delete sharing while reading exact known files.
    q=api.open(str(path),0x20080,1,None,3,0x00200080,None)
    need(q not in (None,api.invalid),"HOLD_FAILED")
    keep=False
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
        if retained is not None:
            need(type(checks) is list)
            retained.callback(lambda:need(api.close(q),"HOLD_FAILED"));keep=True
            checks.append(lambda:need(guard()==(ident,size,acl),"FILE_CHANGED"))
        return result
    finally:
        if not keep:need(api.close(q),"HOLD_FAILED")

def anchor_matches(result):
    reg=result.get("registry")
    if type(reg) is not dict or set(reg)!={"present","exact_name","wsl2","base_match","new_is_default"}:return False
    if any(reg[k] is not True for k in ("present","exact_name","wsl2","base_match")) or reg["new_is_default"] is not False:return False
    if result.get("wsl_list_consistent") is not True or result.get("new_stopped_verified") is not True:return False
    for key in ("root","instance"):
        row=result.get(key)
        if not row or row.get("present") is not True or row.get("acl_verified") is not True or row.get("id_sha256")!=VHDX_ANCHOR[key]:return False
    files=result.get("files",{})
    for key in ("journal","source","derived"):
        row=files.get(key)
        if not row or row.get("present") is not True or row.get("acl_verified") is not True:return False
        if any(type(row.get(k)) is not type(v) or row[k]!=v for k,v in VHDX_ANCHOR[key].items()):return False
    j=files["journal"]
    return j.get("journal_valid") is True and j.get("journal")=={
        "states":["RESERVED","ROOTFS_VERIFIED","IMPORT_ADMITTED"],
        "source_pin":VHDX_ANCHOR["source"]["sha256"],"derived_pin":VHDX_ANCHOR["derived"]["sha256"]}

def acl_aggregate(row,sid):
    # Never return a raw SID, owner string, path or ACE row. Aggregate only.
    need(type(row) is dict and row.keys()=={"owner","dacl_present","protected","aces"}
         and type(row["owner"]) is str and row["dacl_present"] is True and type(row["protected"]) is bool
         and type(row["aces"]) is list and 0<len(row["aces"])<=256,"ACL_DIAG_SHAPE")
    def principal(value):
        need(type(value) is str,"ACL_DIAG_SHAPE")
        if value==sid:return "current"
        if value==store.acl.SYSTEM:return "system"
        if value==store.acl.ADMIN:return "administrators"
        return "other"
    owner=principal(row["owner"]);protected=row["protected"]
    counts={};diff=set();current=system=0
    if owner!="current" and not(not protected and owner=="administrators"):diff.add("OWNER_MISMATCH")
    if len(row["aces"])!=2:diff.add("ACE_COUNT_MISMATCH")
    valid_flags={0} if protected else {0,store.INHERITED}
    for a in row["aces"]:
        need(type(a) is dict and a.keys()=={"kind","sid","mask","flags"} and a["kind"] in ("allow","deny")
             and fs.uint(a["mask"],32) and fs.uint(a["flags"],8),"ACL_DIAG_SHAPE")
        who=principal(a["sid"]);kind=a["kind"];mask=a["mask"];flags=a["flags"]
        flags_class="zero" if flags==0 else "inherited" if flags==store.INHERITED else "other"
        mask_class="modify" if mask==store.MODIFY else "full" if mask==store.acl.FILE_ALL_ACCESS else "other"
        key=(who,kind,flags_class,mask_class);counts[key]=counts.get(key,0)+1
        if kind!="allow":diff.add("NON_ALLOW_ACE")
        if who=="current":
            current+=1
            if mask!=store.MODIFY:diff.add("CURRENT_MASK_MISMATCH")
        elif who=="system":
            system+=1
            if mask!=store.acl.FILE_ALL_ACCESS:diff.add("SYSTEM_MASK_MISMATCH")
        else:diff.add("UNEXPECTED_PRINCIPAL")
        if flags not in valid_flags:diff.add("FLAGS_MISMATCH")
    if current!=1:diff.add("CURRENT_ACE_CARDINALITY")
    if system!=1:diff.add("SYSTEM_ACE_CARDINALITY")
    try:store.verify_acl(row,sid,"database" if protected else "rollback");strict=True
    except store.StoreStop:strict=False
    need(strict==(not diff),"ACL_DIAG_CONSISTENCY")
    return {"protected":protected,"dacl_present":True,"owner_is_current":owner=="current","owner_is_system":owner=="system",
            "owner_is_administrators":owner=="administrators","owner_is_other":owner=="other",
            "ace_count":len(row["aces"]),"ace_aggregates":[{"principal_class":k[0],"type":k[1],"flags_class":k[2],"mask_class":k[3],"count":v} for k,v in sorted(counts.items())],
            "strict_acl_verified":strict,"vetting_differences":sorted(diff)}

def observe_disk_acl(api,path,sid,volume,retained,checks):
    # FILE_READ_ATTRIBUTES | READ_CONTROL, OPEN_EXISTING, no write/delete sharing.
    # No disk payload read, no replacement, ACL modification, path output or identity export.
    q=api.open(str(path),0x20080,1,None,3,0x00200080,None)
    need(q not in (None,api.invalid),"HOLD_FAILED")
    keep=False
    try:
        def guard():
            meta=api.metadata(q);ident=fs.metadata(meta,directory=False,volume=volume)
            need(meta["size"]>0,"FILE_BOUND");api.object_integrity(q)
            row=api.read_acl(q)
            return ident,meta["size"],row
        expected=guard();result=acl_aggregate(expected[2],sid)
        need(guard()==expected,"FILE_CHANGED")
        retained.callback(lambda:need(api.close(q),"HOLD_FAILED"));keep=True
        checks.append(lambda:need(guard()==expected,"FILE_CHANGED"))
        return {"metadata_verified":True,"payload_read":False,**result}
    finally:
        if not keep:need(api.close(q),"HOLD_FAILED")

def project_vhdx(result):
    valid=(result.get("filesystem_fence_verified") is True and result.get("stages",{}).get("FINAL_FENCE")=="OBSERVED"
           and result.get("vhdx_anchor_verified") is True and result.get("new_stopped_verified") is True
           and result.get("registration_recheck") is True)
    return {"status":"D3_VHDX_ACL_DIAGNOSTIC_READ_ONLY","prior_run":VHDX_PRIOR_RUN,
            "anchor_verified":valid,"filesystem_fence_verified":result.get("filesystem_fence_verified") is True,
            "stopped_verified":result.get("new_stopped_verified") is True,
            "registration_recheck":result.get("registration_recheck") is True,
            "acl_diagnostic":result.get("disk_acl_diagnostic") if valid else None,
            "diagnostic_completed":valid and result.get("disk_acl_diagnostic") is not None,
            "stages":result.get("stages",{}),"writes":0,"vhdx_payload_reads":0,"runtime_ready":False,"heldout_allowed":False}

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
        result["root"]=None;result["instance"]=None;result["files"]={};result["disk_acl_diagnostic"]=None;result["vhdx_anchor_verified"]=False
        result["stages"]["FINAL_FENCE"]="CHECK_FAILED"
    else:result["stages"]["FINAL_FENCE"]="OBSERVED"
    return finalize(result)

def finalize(result):
    if result.get("filesystem_fence_verified") is not True or result.get("stages",{}).get("FINAL_FENCE")!="OBSERVED":
        result["filesystem_fence_verified"]=False
        result["root"]=None;result["instance"]=None;result["files"]={}
        for key in ("ROOT","INSTANCE","JOURNAL","SOURCE","DERIVED","DISK","VHDX_ACL"):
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
            "disk_acl_diagnostic":None,"vhdx_anchor_verified":False,"registration_recheck":False,"stages":{},"writes":0,"runtime_ready":False,"heldout_allowed":False,"paid_usd":0}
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
        references=[];file_checks=[];volume=None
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
                for check in file_checks:check()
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
        result["files"]["journal"]=observed("JOURNAL",lambda:observe_file(api,root/"admission.jsonl",sid,volume,"journal",MAX_JOURNAL,deadline,retained=stack,checks=file_checks))
        result["files"]["source"]=observed("SOURCE",lambda:observe_file(api,source,sid,volume,"source",p.ROOTFS_BYTES,deadline,retained=stack,checks=file_checks))
        result["files"]["derived"]=observed("DERIVED",lambda:observe_file(api,root/"derived.tar",sid,volume,"derived",old.MAX_DERIVED,deadline,retained=stack,checks=file_checks))
        result["instance"]=observed("INSTANCE",lambda:directory(instance))
        if anchor_matches(result):
            result["vhdx_anchor_verified"]=True
            # Same current registry snapshot and fresh nonrunning observation before VHDX metadata.
            def same_registration():
                need(old.registry(env)==snapshot and old.names(env,new=True)==(n,d),"REG_DRIFT")
                old.stopped(env,n);return True
            if stage("WSL_STOPPED_RECHECK",same_registration) is True:
                result["disk_acl_diagnostic"]=observed("VHDX_ACL",lambda:observe_disk_acl(api,instance/"ext4.vhdx",sid,volume,stack,file_checks))
                result["registration_recheck"]=stage("WSL_STOPPED_AFTER",same_registration) is True
            if not result["registration_recheck"]:
                result["disk_acl_diagnostic"]=None;result["vhdx_anchor_verified"]=False;result["new_stopped_verified"]=False
                result["stages"]["VHDX_ACL"]="UNPROVEN_RUNNING_OR_DRIFT"
        # No filesystem-derived positives if scope/final fence was lost.
        return latch_filesystem(result,stage("RECHECK",lambda:(fence(),True)[1]) is True)
