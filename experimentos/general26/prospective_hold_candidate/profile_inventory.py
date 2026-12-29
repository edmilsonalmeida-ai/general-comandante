"""P4 profile-only RO inventory. Never follow the configured historical cache.
A profile snapshot is not a complete financial authority or a release of E-LEGACY-HOLD.
"""
from contextlib import ExitStack,contextmanager
from pathlib import Path,PureWindowsPath
import hashlib,json,ntpath,os,re,sqlite3,sys
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs
from general_executor import legacy_receipts26 as legacy
from experimentos.general26.pilot_stage1_candidate.core import pilot8_windows_store as pilot

CAP=2_000_000
HOLD=210_000
HIST_IDS=frozenset((legacy.M,legacy.L+":1",legacy.L+":3"))
SAFE_ENV=frozenset(("SYSTEMROOT","WINDIR","SYSTEMDRIVE","LOCALAPPDATA","USERPROFILE",
                    "TEMP","TMP","USERNAME","COMPUTERNAME","PATH"))
CACHE=PureWindowsPath(r"C:\actions-runner-general\_work\_tool\general-completion-research\ledger.jsonl")
ANCHOR="ee9bad2873fb0e433d5ec345ed635a5529fefc1b986c310c1bd671c02ff209c5"
NAMES=re.compile(r"[A-Za-z0-9_.-]{1,180}",re.ASCII)
STAGES=frozenset(("BOOTSTRAP","PROFILE","LOCK","CONFIG","CANONICAL","MISSION_STATES","PILOT_STORE","RECHECK","DONE"))
def need(ok):
    if not ok:raise PermissionError("E26_PROFILE_INVENTORY_STOP")
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def parse(raw,limit):
    need(type(raw) is bytes and 0<len(raw)<=limit)
    def unique(items):
        out=dict(items);need(len(out)==len(items));return out
    out=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
    need(type(out) is dict);return out
def location(raw,profile):
    cfg=parse(raw,65536);need(cfg.get("system")=="GENERAL" and type(cfg.get("ledger_path")) is str)
    value=cfg["ledger_path"];need(0<len(value)<=1024 and ntpath.normpath(value)==value)
    p=PureWindowsPath(value);need(p.is_absolute() and p.drive and not p.drive.startswith("\\")
        and p.name.lower()=="ledger.jsonl" and p.parent.name.lower()=="general-completion-research"
        and not any(x in (".","..") or x.endswith((" ",".")) or ":" in x for x in p.parts[1:]))
    if p==CACHE:return "RUNNER_CACHE"
    if p.is_relative_to(PureWindowsPath(profile)):return "PROFILE"
    return "UNKNOWN"
def mission_state(raw):
    doc=parse(raw,1048576)
    need(type(doc.get("pending")) is bool)
    return doc["pending"]
def valid_name(name):
    return (type(name) is str and NAMES.fullmatch(name) is not None and name not in (".","..")
        and not name.endswith(".") and name.split(".",1)[0].upper() not in
        {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))})
def report():
    return {"status":"E26_PROFILE_INVENTORY_OBSERVED_ONLY","stage":"BOOTSTRAP","scope":"GENERAL_26_25_PROFILE_ONLY",
        "aggregate_cap_micro":CAP,"legacy_hold_micro":HOLD,"prior_policy_sha256":ANCHOR,
        "legacy_location_class":"UNKNOWN","cache_content_read":False,
        "canonical_rows":0,"historical_settled_rows":0,"historical_estimate_micro":0,
        "separate_settled_rows":0,"separate_settled_micro":0,"canonical_pending_rows":0,"canonical_pending_reserved_micro":0,
        "unclassified_rows":0,"mission_markers_checked":0,"mission_markers_absent":0,"mission_pending_count":0,"mission_unknown_count":0,"mission_pending_exposure_unresolved":False,
        "pilot_observation":"UNKNOWN","scope_inventory_sha256":None,"ancestor_acl_verified":False,
        "lock_verified":False,"file_identity_stable":False,"complete_profile_snapshot":False,
        "complete_current_writers":False,"inventory_unresolved":True,"bounded_projection_micro":0,
        "billing_reconciled":False,"credential_binding_proven":False,"financial_authority":False,
        "live_authorized":False,"provider_calls":0,"target_writes":0,"new_spend_micro":0}
def summarize(rows,stages):
    need(type(rows) is list and 3<=len(rows)<=128 and type(stages) is list and len(stages)==5)
    hist=[];other=[];seen=set()
    for row in rows:
        need(type(row) is tuple and len(row)==4)
        ident,res,actual,receipt=row
        need(legacy.okstr(ident,legacy.IDENT) and ident not in seen and type(res) is int and 0<res<=CAP)
        seen.add(ident)
        if ident in HIST_IDS:hist.append(row)
        else:
            need((actual is None and receipt is None) or (type(actual) is int and 0<=actual<=res
                and type(receipt) is str and 0<len(receipt)<=1048576))
            other.append(row)
    h=legacy.audit_snapshot(hist,stages)
    need(len(hist)==3 and h["internal_snapshot_consistent"] is True and h["valid_settled"]==3
        and h["settled_micro_usd"]==957 and h["valid_holds"]==0 and h["reserved_micro_usd"]==0)
    settled=[r for r in other if r[2] is not None]
    pending=[r for r in other if r[2] is None]
    # Unknown receipt semantics are never upgraded to settled authority.
    exposure=sum(r[2] for r in settled)+sum(r[1] for r in pending)
    need(exposure<=CAP)
    return {"canonical_rows":len(rows),"historical_settled_rows":3,"historical_estimate_micro":957,
        "separate_settled_rows":len(settled),"separate_settled_micro":sum(r[2] for r in settled),
        "canonical_pending_rows":len(pending),"canonical_pending_reserved_micro":sum(r[1] for r in pending),
        "unclassified_rows":len(settled)}
def sqlite_snapshot(db):
    db.execute("PRAGMA trusted_schema=OFF");db.execute("PRAGMA query_only=ON");db.execute("PRAGMA temp_store=MEMORY")
    need(db.execute("PRAGMA query_only").fetchone()==(1,) and db.execute("PRAGMA journal_mode").fetchone()==("delete",)
         and db.execute("PRAGMA trusted_schema").fetchone()==(0,) and db.execute("PRAGMA temp_store").fetchone()==(2,))
    db.execute("BEGIN")
    need(db.execute("SELECT type,name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()==
        [("table","calls"),("table","config"),("table","l4_steps")])
    for table,columns in (("calls",("id","reserved","actual","receipt")),("config",("id","cap")),
                          ("l4_steps",("mission","step","digest","transport","state","receipt"))):
        need(tuple(r[1] for r in db.execute("PRAGMA table_info("+table+")"))==columns)
    need(db.execute("SELECT id,cap FROM config LIMIT 2").fetchall()==[(1,CAP)])
    need(3<=db.execute("SELECT COUNT(*) FROM calls").fetchone()[0]<=128 and db.execute("SELECT COUNT(*) FROM l4_steps").fetchone()==(5,))
    for table in ("calls","l4_steps"):
        need(db.execute("SELECT COALESCE(SUM(length(CAST(receipt AS BLOB))),0),COALESCE(MAX(length(CAST(receipt AS BLOB))),0) FROM "+table).fetchone()[0]<=2097152)
        need(db.execute("SELECT COALESCE(MAX(length(CAST(receipt AS BLOB))),0) FROM "+table).fetchone()[0]<=1048576)
    rows=db.execute("SELECT id,reserved,actual,receipt FROM calls ORDER BY id LIMIT 129").fetchall()
    stages=db.execute("SELECT mission,step,digest,transport,state,receipt FROM l4_steps ORDER BY mission,step LIMIT 6").fetchall()
    return summarize(rows,stages),digest([rows,stages])

def read_handle(api,path,expected,volume,sid,maximum):
    # Exact existing read-only data handle, deny concurrent write/delete.
    h=api.open(str(path),0x80020000,1,None,3,0x00200080,None)
    need(h not in (None,api.invalid))
    try:
        before=api.metadata(h)
        need(fs.metadata(before,directory=False,volume=volume)==expected and 0<before["size"]<=maximum)
        old.ancestor(api.read_acl(h),sid,local=True)
        c,w=api.c,api.w
        fn=c.WinDLL("kernel32",use_last_error=True,winmode=0x800).ReadFile
        fn.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.POINTER(w.DWORD),c.c_void_p];fn.restype=w.BOOL
        parts=[];total=0
        while True:
            amount=min(65536,maximum+1-total);need(amount>0)
            buf=c.create_string_buffer(amount);got=w.DWORD()
            need(fn(h,buf,amount,c.byref(got),None) and 0<=got.value<=amount)
            if not got.value:break
            total+=got.value;need(total<=maximum);parts.append(buf.raw[:got.value])
        raw=b"".join(parts)
        need(len(raw)==before["size"] and api.metadata(h)==before)
        old.ancestor(api.read_acl(h),sid,local=True)
        return raw
    finally:need(api.close(h))

@contextmanager
def held_lock(path,ident,api,volume):
    import msvcrt
    before=os.lstat(path)
    # Existing only, no a+b, no create/truncate/write/flush.
    with path.open("r+b") as f:
        opened=os.fstat(f.fileno())
        need((opened.st_dev,opened.st_ino,opened.st_size)==(before.st_dev,before.st_ino,before.st_size) and opened.st_size>=1)
        actual=msvcrt.get_osfhandle(f.fileno());meta=api.metadata(actual)
        need(fs.metadata(meta,directory=False,volume=volume)==ident and meta["size"]==opened.st_size)
        with api.hold(path,"PATH") as h:
            need(api.metadata(h)==meta)
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            need(api.metadata(actual)==meta)
            yield
            after=os.fstat(f.fileno());need((after.st_dev,after.st_ino,after.st_size)==(opened.st_dev,opened.st_ino,opened.st_size))
            need(api.metadata(actual)==meta)
        finally:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def inspect_native():
    out=report()
    try:
        need(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site
             and sys.flags.optimize==0 and sys.version_info[:2]==(3,11))
        need(len(os.environ)==len(SAFE_ENV) and {k.upper() for k in os.environ}==SAFE_ENV)
        exe=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Python"/"Python311"/"python.exe"
        need(exe.is_absolute() and Path(sys.executable)==exe and exe.resolve(strict=True)==exe and exe.is_file())
        out["stage"]="PROFILE"
        with pilot.parent_scope() as scope,ExitStack() as stack:
            api=scope.api;local=scope.local;root=local/"GENERAL";canon=root/"general-eng-001"
            lock=root/"resources.lock";config=root/"resources.json";database=canon/"shared.sqlite3";missions=root/"missions"
            pins={};contents={};absent=set();seen_ids=set();total_bytes=0
            def hold(path,directory):
                if path in pins:return pins[path][0]
                h=stack.enter_context(api.hold(path,"PATH"))
                meta=api.metadata(h);ident=fs.metadata(meta,directory=directory,volume=scope.volume)
                row=api.read_acl(h);old.ancestor(row,scope.sid,local=True)
                need(ident not in seen_ids);seen_ids.add(ident);pins[path]=(ident,h,directory,row)
                return ident
            def missing(path):
                with api.handle(path,absent_ok=True) as h:
                    if h is not None:return False
                    absent.add(path);return True
            def record(path,limit):
                nonlocal total_bytes
                ident=hold(path,False);size=api.metadata(pins[path][1])["size"]
                need(0<size<=limit and total_bytes+size<=8388608)
                raw=read_handle(api,path,ident,scope.volume,scope.sid,limit)
                need(len(raw)==size);total_bytes+=size
                contents[path]=(hashlib.sha256(raw).hexdigest(),limit);return raw
            def no_sidecars():
                for suffix in ("-journal","-wal","-shm"):api.absent(database.with_name(database.name+suffix),"TARGET_PRESENT")
            def names():
                if missing(missions):return None
                hold(missions,True)
                rows=[]
                with os.scandir(missions) as entries:
                    for entry in entries:
                        need(len(rows)<4096 and valid_name(entry.name));rows.append(entry.name)
                rows.sort();need(len({x.lower() for x in rows})==len(rows));return rows
            def recheck():
                scope.check()
                for path,(ident,h,directory,row) in pins.items():
                    need(fs.metadata(api.metadata(h),directory=directory,volume=scope.volume)==ident and api.read_acl(h)==row)
                    with api.hold(path,"PATH") as h2:
                        need(fs.metadata(api.metadata(h2),directory=directory,volume=scope.volume)==ident and api.read_acl(h2)==row)
                        old.ancestor(api.read_acl(h2),scope.sid,local=True)
                for path in absent:api.absent(path,"TARGET_PRESENT")
                for path,(digest0,limit) in contents.items():
                    need(hashlib.sha256(read_handle(api,path,pins[path][0],scope.volume,scope.sid,limit)).hexdigest()==digest0)
                no_sidecars()
            hold(root,True);hold(canon,True);out["ancestor_acl_verified"]=True
            out["stage"]="LOCK"
            with held_lock(lock,hold(lock,False),api,scope.volume):
                out["lock_verified"]=True
                out["stage"]="CONFIG"
                out["legacy_location_class"]=location(record(config,65536),local.parent.parent)
                out["stage"]="CANONICAL"
                fid=hold(database,False);no_sidecars()
                h=stack.enter_context(api.hold(database,"FILE_CHANGE"))
                meta=api.metadata(h);need(0<meta["size"]<=8388608 and fs.metadata(meta,directory=False,volume=scope.volume)==fid)
                # Hold a separate read/share-read-only handle throughout the SQLite snapshot.
                ro=api.open(str(database),0x20080,1,None,3,0x02200000,None);need(ro not in (None,api.invalid))
                stack.callback(lambda:need(api.close(ro)))
                need(fs.metadata(api.metadata(ro),directory=False,volume=scope.volume)==fid)
                db=sqlite3.connect(database.as_uri()+"?mode=ro",uri=True,isolation_level=None,timeout=2)
                try:
                    need(old._runtime(db)[:3]==pilot.RUNTIME)
                    stats,db_digest=sqlite_snapshot(db);out.update(stats)
                finally:db.close()
                need(api.metadata(ro)==meta and api.metadata(h)==meta)
                out["stage"]="MISSION_STATES"
                members=names();state_digests=[]
                if members is not None:
                    for name in members:
                        child=missions/name;hold(child,True);marker=child/"deepseek_state.json"
                        if missing(marker):out["mission_markers_absent"]+=1;state_digests.append((name,None));continue
                        raw=record(marker,1048576);out["mission_markers_checked"]+=1
                        try:pending=mission_state(raw)
                        except Exception:out["mission_unknown_count"]+=1;raise
                        out["mission_pending_count"]+=int(pending)
                        out["mission_pending_exposure_unresolved"]=bool(out["mission_pending_count"])
                        state_digests.append((name,hashlib.sha256(raw).hexdigest()))
                out["stage"]="PILOT_STORE"
                leaf=local/pilot.AREA
                if missing(leaf):
                    out["pilot_observation"]="ABSENT_OBSERVED"
                else:
                    out["pilot_observation"]="PRESENT_NEEDS_RECONCILE"
                    with pilot.pilot_storage(create=False) as store:
                        store.verify(pilot.NAME);store.check()
                    # No SQLite recovery or payload read of the earlier pilot.
                    raise PermissionError("E26_PILOT_PRESENT")
                out["stage"]="RECHECK"
                need(names()==members);recheck();need(api.metadata(h)==meta and api.metadata(ro)==meta)
                out["pilot_observation"]="ABSENT_TWICE"
                out["file_identity_stable"]=True
                out["scope_inventory_sha256"]=digest([db_digest,state_digests,
                    [(str(p.relative_to(local)),v[0],v[2],v[3]) for p,v in sorted(pins.items(),key=lambda x:str(x[0]))],
                    [(str(p.relative_to(local)),v[0]) for p,v in sorted(contents.items(),key=lambda x:str(x[0]))],
                    sorted(str(p.relative_to(local)) for p in absent)])
                out["complete_profile_snapshot"]=True
        out["stage"]="DONE";return out
    except Exception:
        out["status"]="E26_PROFILE_INVENTORY_STOP_RO"
        out["scope_inventory_sha256"]=None;out["complete_profile_snapshot"]=False
        return out
