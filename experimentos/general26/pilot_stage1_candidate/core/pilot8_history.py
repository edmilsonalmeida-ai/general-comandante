"""Read-only historical finance baseline held by the existing gateway lock."""
from contextlib import ExitStack,contextmanager
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,sqlite3
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs
from general_executor.legacy_receipts26 import audit_snapshot
from pilot8_authority import req,strict_json
CUTOFF=datetime(2026,12,9,12,53,22,tzinfo=timezone.utc)
def canonical_baseline(db):
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA trusted_schema=OFF')
    req(db.execute('PRAGMA journal_mode').fetchone()==('delete',),'BASE_JOURNAL')
    db.execute('BEGIN')
    req(db.execute("SELECT name,type FROM sqlite_master WHERE name IN ('calls','config','l4_steps') ORDER BY name").fetchall()==[('calls','table'),('config','table'),('l4_steps','table')],"BASE_SCHEMA")
    req(db.execute('SELECT id,cap FROM config LIMIT 2').fetchall()==[(1,2000000)],"BASE_CAP")
    req(db.execute('SELECT (SELECT count(*) FROM calls),(SELECT count(*) FROM l4_steps)').fetchone()==(3,5),"BASE_COUNTS")
    req(db.execute('SELECT COALESCE((SELECT SUM(length(receipt)) FROM calls),0)+COALESCE((SELECT SUM(length(receipt)) FROM l4_steps),0)').fetchone()[0]<=2097152,"BASE_SIZE")
    req(db.execute('SELECT EXISTS(SELECT 1 FROM calls WHERE length(receipt)>1048576),EXISTS(SELECT 1 FROM l4_steps WHERE length(receipt)>1048576)').fetchone()==(0,0),"BASE_SIZE")
    rows=db.execute('SELECT id,reserved,actual,receipt FROM calls LIMIT 4').fetchall()
    stages=db.execute('SELECT mission,step,digest,transport,state,receipt FROM l4_steps LIMIT 6').fetchall()
    r=audit_snapshot(rows,stages)
    req(len(rows)==3 and len(stages)==5 and r['internal_snapshot_consistent'] is True and r['valid_settled']==3 and r['valid_holds']==0
         and r['reserved_micro_usd']==0 and r['settled_micro_usd']==r['known_exposure_micro_usd']==957
         and r['arithmetic_remaining_micro_usd']==1999043,"BASE_CHANGED")
    return 957
def bounded_read(path,maximum,*,allow_empty=False):
    with path.open('rb') as f:raw=f.read(maximum+1)
    req(len(raw)<=maximum and (allow_empty or len(raw)>0),"HISTORY_SIZE")
    return raw
def verify_snapshot(contents,expected_inventory,actual_inventory,reader):
    req(actual_inventory==expected_inventory,"HISTORY_MISSIONS_CHANGED")
    for path,(digest,limit,empty) in contents.items():
        req(hashlib.sha256(reader(path,limit,allow_empty=empty)).digest()==digest,"HISTORY_CONTENT_CHANGED")
def verify_lock(prior,opened):
    req(opened.st_size>=1 and (opened.st_dev,opened.st_ino)==(prior.st_dev,prior.st_ino),"LOCK_ID")
@contextmanager
def history_guard(scope):
    import msvcrt
    api=scope.api;local=scope.local;root=local/'GENERAL';canon=root/'general-eng-001';dbpath=canon/'shared.sqlite3'
    with ExitStack() as stack:
        pins={}; contents={}; missions=root/"missions"; expected_missions=None; absent=set()
        def hold(path,dir):
            if path in pins:return
            h=stack.enter_context(api.hold(path,"PATH"))
            meta=api.metadata(h); ident=fs.metadata(meta,directory=dir,volume=scope.volume)
            old.ancestor(api.read_acl(h),scope.sid,local=True)
            pins[path]=(ident,h,dir)
        def record(path,limit,*,allow_empty=False):
            hold(path,False); raw=bounded_read(path,limit,allow_empty=allow_empty); contents[path]=(hashlib.sha256(raw).digest(),limit,allow_empty);return raw
        def mission_inventory():
            with api.handle(missions,absent_ok=True) as mh:
                if mh is None:return None
                hold(missions,True)
                # Includes exact existing children, not only current state files.
                names=tuple(sorted(p.name for p in missions.iterdir()))
                req(len(names)<=4096,"HISTORY_SIZE")
                return names
        def checked():
            scope.check()
            for p,(ident,h,d) in pins.items():
                req(fs.metadata(api.metadata(h),directory=d,volume=scope.volume)==ident,"HISTORY_ID")
                with api.hold(p,"PATH") as current:
                    req(fs.metadata(api.metadata(current),directory=d,volume=scope.volume)==ident,"HISTORY_ID")
                    old.ancestor(api.read_acl(current),scope.sid,local=True)
            verify_snapshot(contents,expected_missions,mission_inventory(),bounded_read)
            for p in absent:api.absent(p,"TARGET_PRESENT")
            for suffix in ('-journal','-wal','-shm'):api.absent(canon/('shared.sqlite3'+suffix),'TARGET_PRESENT')
        hold(root,True);hold(canon,True);lock=root/'resources.lock';hold(lock,False)
        req(api.metadata(pins[lock][1])['size']>=1,"LOCK_EMPTY")
        prior=os.lstat(lock);f=stack.enter_context(lock.open('r+b'));opened=os.fstat(f.fileno())
        verify_lock(prior,opened)
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            hold(dbpath,False);cfgpath=root/'resources.json';hold(cfgpath,False)
            cfg=strict_json(record(cfgpath,65536).decode('utf-8-sig'))
            req(type(cfg) is dict and cfg.get("system")=="GENERAL" and type(cfg.get("ledger_path")) is str,"HISTORY_CONFIG")
            legacy=Path(cfg["ledger_path"]);profile=local.parent.parent
            req(legacy.is_absolute() and legacy.parent.name.lower()=="general-completion-research"
                 and legacy.name.lower()=="ledger.jsonl" and legacy.is_relative_to(profile)
                 and legacy.resolve(strict=True)==legacy,"HISTORY_CONFIG")
            for parent in reversed(legacy.parents):
                if parent==profile or parent.is_relative_to(profile):
                    hold(parent,True)
            hold(legacy,False)
            # Legacy JSONL is only used to deny unaccounted exposure, never to export content.
            for line in record(legacy,8388608,allow_empty=True).decode('utf-8-sig').splitlines():
                if line.strip():
                    row=strict_json(line);ts=datetime.fromisoformat(row["timestamp_utc"].replace("Z","+00:00"))
                    req(ts.tzinfo is not None and ts<CUTOFF,"EXTRA_LEGACY_SPEND")
            # Previously installed mission markers must be clear; no creation, no probing elsewhere.
            expected_missions=mission_inventory()
            if expected_missions:
                for name in expected_missions:
                    child=missions/name
                    if child.is_dir():
                        hold(child,True)
                        marker=child/'deepseek_state.json'
                        with api.handle(marker,absent_ok=True) as mh:
                            if mh is not None:
                                state=strict_json(record(marker,1048576).decode('utf-8-sig'))
                                req(type(state) is dict and state.get('pending',False) is False,"HISTORY_PENDING")
                            else:absent.add(marker)
                    else:hold(child,False)
            checked()
            db=stack.enter_context(_connection(dbpath))
            baseline=canonical_baseline(db);checked()
            yield baseline,checked
            checked()
        finally:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
@contextmanager
def _connection(path):
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=2)
    try:yield db
    finally:db.close()
