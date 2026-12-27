"""Inactive E26 exact historical runner-cache custody. Read-only; no provider."""
from contextlib import ExitStack,contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path,PureWindowsPath
import ntpath,os,sqlite3,sys
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs
from pilot8_windows_store import parent_scope,AREA
from pilot8_history import canonical_baseline,CUTOFF,verify_lock
from pilot8_authority import strict_json

ROOT=PureWindowsPath(r"C:\actions-runner-general")
WORK=ROOT/"_work"
CACHE=WORK/"_tool"
LEGACY=CACHE/"general-completion-research"/"ledger.jsonl"
EXPECTED={"RUNNER_NAME":"GENERAL-LAB-WINDOWS","RUNNER_OS":"Windows",
    "RUNNER_TOOL_CACHE":str(CACHE),"RUNNER_TEMP":str(WORK/"_temp"),
    "GITHUB_WORKSPACE":str(WORK/"general-comandante"/"general-comandante")}
class Stop(PermissionError):pass
def req(ok,code):
    if not ok:raise Stop(code)
def same_literal(value,wanted):
    return (type(value) is str and 0<len(value)<=1024 and
        ntpath.normpath(value)==value and ntpath.normcase(value)==ntpath.normcase(str(wanted)))
def cache_pin(env):
    return all((same_literal(env.get(k),v) if k not in ("RUNNER_NAME","RUNNER_OS")
                else env.get(k)==v) for k,v in EXPECTED.items())
def config_matches(raw):
    if type(raw) is not bytes or not 0<len(raw)<=65536:return False
    try:
        cfg=strict_json(raw.decode("utf-8-sig"))
        return type(cfg) is dict and cfg.get("system")=="GENERAL" and same_literal(cfg.get("ledger_path"),LEGACY)
    except Exception:return False
def legacy_clear(raw):
    if type(raw) is not bytes or not 0<len(raw)<=8388608:return False
    try:
        rows=0
        for line in raw.decode("utf-8-sig").splitlines():
            if not line.strip():continue
            rows+=1
            row=strict_json(line)
            if type(row) is not dict or type(row.get("timestamp_utc")) is not str:return False
            t=datetime.fromisoformat(row["timestamp_utc"].replace("Z","+00:00"))
            if t.tzinfo is None or not t<CUTOFF:return False
        return rows>0
    except Exception:return False
def pending_clear(raw):
    if type(raw) is not bytes or not 0<len(raw)<=1048576:return False
    try:
        row=strict_json(raw.decode("utf-8-sig"))
        return type(row) is dict and row.get("pending",False) is False
    except Exception:return False

def flags():
    return dict(cache_root_pin=False,config_fixed_path=False,legacy_no_post_cutoff_exposure=False,
        no_pending=False,canonical_3_5_957=False,pilot_absent=False,pilot_present_needs_reconcile=False,
        stable_custody=False,provider_billing_reconciled=False,writes=0,provider_calls=0,credential_accessed=False,dispatch_authorized=False)

def read_chunks(api,h,maximum):
    c,w=api.c,api.w
    kernel=c.WinDLL("kernel32",use_last_error=True,winmode=0x800)
    fn=kernel.ReadFile
    fn.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.POINTER(w.DWORD),c.c_void_p]
    fn.restype=w.BOOL
    parts=[];total=0
    while True:
        size=min(65536,maximum+1-total)
        req(size>0,"FILE_SIZE")
        buffer=c.create_string_buffer(size);count=w.DWORD()
        req(fn(h,buffer,size,c.byref(count),None) and 0<=count.value<=size,"READ_REFUSED")
        if count.value==0:break
        total+=count.value;req(total<=maximum,"FILE_SIZE")
        parts.append(buffer.raw[:count.value])
    return b"".join(parts)

def bounded_locked_read(api,path,expected,volume,sid,maximum,empty=False,*,reader=read_chunks):
    # OPEN_EXISTING, only read access; deny write/delete sharing during read.
    h=api.open(str(path),0x80020000,1,None,3,0x00200080,None)
    req(h not in (None,api.invalid),"READ_HANDLE_REFUSED")
    try:
        before=api.metadata(h)
        req(fs.metadata(before,directory=False,volume=volume)==expected,"OPEN_IDENTITY")
        old.ancestor(api.read_acl(h),sid,local=True)
        size=before["size"];req((0 if empty else 1)<=size<=maximum,"FILE_SIZE")
        raw=reader(api,h,maximum)
        after=api.metadata(h)
        req(type(raw) is bytes and len(raw)==size and before==after
            and fs.metadata(after,directory=False,volume=volume)==expected,"FILE_CHANGED")
        old.ancestor(api.read_acl(h),sid,local=True)
        return raw
    finally:req(api.close(h),"READ_HANDLE_CLOSE")

def custody(scope,env,out):
    api=scope.api;local=scope.local
    # Only one predetermined candidate, never open an environment/config-selected path.
    req(cache_pin(env),"CACHE_ROOT_UNVERIFIED")
    out["cache_root_pin"]=True
    import msvcrt
    general=local/"GENERAL";canon=general/"general-eng-001";database=canon/"shared.sqlite3"
    lockpath=general/"resources.lock";cfgpath=general/"resources.json";missions=general/"missions"
    with ExitStack() as stack:
        pins={};content={};missing=set()
        def hold(path,directory):
            if path in pins:return pins[path][1]
            h=stack.enter_context(api.hold(path,"PATH"))
            meta=api.metadata(h)
            if directory is None:directory=bool(meta["attributes"]&0x10)
            ident=fs.metadata(meta,directory=directory,volume=scope.volume)
            old.ancestor(api.read_acl(h),scope.sid,root=path==Path(path.anchor),local=path!=Path(path.anchor))
            pins[path]=(ident,h,directory);return h
        def check():
            scope.check()
            for p,(ident,h,d) in pins.items():
                req(fs.metadata(api.metadata(h),directory=d,volume=scope.volume)==ident,"IDENTITY_CHANGED")
                with api.hold(p,"PATH") as fresh:
                    req(fs.metadata(api.metadata(fresh),directory=d,volume=scope.volume)==ident,"IDENTITY_CHANGED")
                    old.ancestor(api.read_acl(fresh),scope.sid,root=p==Path(p.anchor),local=p!=Path(p.anchor))
        def read(path,maximum,empty=False):
            hold(path,False)
            return bounded_locked_read(api,path,pins[path][0],scope.volume,scope.sid,maximum,empty)
        def record(path,maximum,empty=False):
            raw=read(path,maximum,empty)
            content[path]=(sha256(raw).digest(),maximum,empty)
            return raw
        def present():
            with api.handle(local/AREA,absent_ok=True) as h:return h is not None
        scope.check()
        out["pilot_present_needs_reconcile"]=present()
        req(not out["pilot_present_needs_reconcile"],"PRESENT_NEEDS_RECONCILE")
        hold(general,True);hold(canon,True);h=hold(lockpath,False)
        req(api.metadata(h)["size"]>=1,"LOCK_EMPTY")
        prior=os.lstat(lockpath);f=stack.enter_context(lockpath.open("r+b"))
        verify_lock(prior,os.fstat(f.fileno()))
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            req(config_matches(record(cfgpath,65536)),"CONFIG_PATH_UNVERIFIED")
            out["config_fixed_path"]=True
            target=Path(LEGACY)
            for p in reversed(target.parents):hold(p,True)
            # Fixed installed runner launcher: metadata only, never read or execute.
            hold(Path(ROOT/"run.cmd"),False)
            hold(target,False);check()
            req(target.resolve(strict=True)==target,"CACHE_RESOLUTION_UNVERIFIED")
            req(legacy_clear(record(target,8388608)),"EXTRA_LEGACY_EXPOSURE")
            out["legacy_no_post_cutoff_exposure"]=True
            def inventory():
                with api.handle(missions,absent_ok=True) as h:
                    if h is None:return None
                hold(missions,True)
                names=tuple(sorted(p.name for p in missions.iterdir()))
                req(len(names)<=4096,"MISSION_BOUND")
                return names
            expected=inventory()
            if expected:
                for name in expected:
                    child=missions/name
                    hold(child,None)
                    if pins[child][2]:
                        marker=child/"deepseek_state.json"
                        with api.handle(marker,absent_ok=True) as h:
                            if h is None:missing.add(marker)
                            else:req(pending_clear(record(marker,1048576)),"PENDING_UNVERIFIED")
            out["no_pending"]=True
            hold(database,False)
            for suffix in ("-journal","-wal","-shm"):api.absent(canon/("shared.sqlite3"+suffix),"TARGET_PRESENT")
            db=sqlite3.connect(database.as_uri()+"?mode=ro",uri=True,isolation_level=None,timeout=2)
            try:
                req(canonical_baseline(db)==957,"CANONICAL_CHANGED")
                out["canonical_3_5_957"]=True
                check();req(inventory()==expected,"MISSION_CHANGED")
                for p in missing:api.absent(p,"TARGET_PRESENT")
                for p,(digest,maximum,empty) in content.items():
                    req(sha256(read(p,maximum,empty)).digest()==digest,"CONTENT_CHANGED")
                for suffix in ("-journal","-wal","-shm"):api.absent(canon/("shared.sqlite3"+suffix),"TARGET_PRESENT")
                check()
                out["pilot_present_needs_reconcile"]=present()
                req(not out["pilot_present_needs_reconcile"],"PRESENT_NEEDS_RECONCILE")
                out["pilot_absent"]=True
            finally:db.close()
            check()
        finally:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        scope.check()
        out["stable_custody"]=True
        return out

def run():
    out=flags()
    try:
        req(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,"NATIVE_REQUIRED")
        if not cache_pin(os.environ):
            return {"status":"CACHE_ROOT_UNVERIFIED","reason":"CACHE_ROOT_UNVERIFIED",**out}
        with parent_scope() as scope:custody(scope,os.environ,out)
        req(out["stable_custody"],"CUSTODY_UNVERIFIED")
        return {"status":"CACHE_CUSTODY_READ_ONLY_MATCH","reason":"NONE",**out}
    except Exception as exc:
        # Only our fixed enum is public; never output native error arguments.
        allowed={"CACHE_ROOT_UNVERIFIED","NATIVE_REQUIRED","IDENTITY_CHANGED","OPEN_IDENTITY",
            "FILE_SIZE","FILE_CHANGED","READ_REFUSED","READ_HANDLE_REFUSED","READ_HANDLE_CLOSE",
            "PRESENT_NEEDS_RECONCILE","LOCK_EMPTY","CONFIG_PATH_UNVERIFIED","CACHE_RESOLUTION_UNVERIFIED",
            "EXTRA_LEGACY_EXPOSURE","MISSION_BOUND","PENDING_UNVERIFIED","CANONICAL_CHANGED",
            "MISSION_CHANGED","CONTENT_CHANGED","CUSTODY_UNVERIFIED"}
        code=exc.args[0] if type(exc) is Stop and len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in allowed else "CUSTODY_UNVERIFIED"
        present=out["pilot_present_needs_reconcile"]
        out=flags();out["pilot_present_needs_reconcile"]=present
        return {"status":"PRESENT_NEEDS_RECONCILE" if present else "CUSTODY_STOP_RECONCILE_READ_ONLY",
                "reason":"PRESENT_NEEDS_RECONCILE" if present else code,**out}
