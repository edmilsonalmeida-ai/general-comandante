"""Read-only reconciliation of one stopped P4 custody admission. No create/recovery."""
from contextlib import ExitStack
from pathlib import Path
import os,re,sqlite3,sys
from core import p2_windows_store35 as old
from core import p2_windows_acl35 as acl
from experimentos.general26.prospective_hold_candidate import custody_probe as probe
from experimentos.general26.prospective_hold_candidate import policy

STAGES=frozenset(("BOOTSTRAP","RUNTIME","TOKEN","PROFILE","ANCESTORS","LEAF_PRESENCE",
    "LEAF_ACL","INVENTORY","FILE_ACL","SQLITE_RO","RECHECK","DONE"))
OBSERVATIONS=frozenset(("UNKNOWN","LEAF_ABSENT_TWICE","LEAF_PRESENT","LEAF_EMPTY",
    "PARTIAL_OR_UNKNOWN_INVENTORY","FILE_EMPTY","FILE_PRESENT_RUNTIME_MISMATCH","ONE_CANONICAL_RECORD_OBSERVED_ONLY"))

def classify_names(names):
    names=set(names)
    if not names:return "LEAF_EMPTY"
    if names=={probe.NAME}:return "FILE_ONLY"
    return "PARTIAL_OR_UNKNOWN_INVENTORY"

def report():
    return {"status":"P4_CUSTODY_RECONCILE_OBSERVED_ONLY","stage":"BOOTSTRAP",
        "observation":"UNKNOWN","runtime_version":"UNKNOWN","runtime_version_match":False,
        "runtime_source_match":False,"runtime_options_match":False,
        "ancestor_acl_verified":False,"leaf_acl_verified":False,"file_acl_verified":False,
        "file_identity_stable":False,"record_count":0,"policy_sha256":None,
        "store_identity_sha256":None,"independent_receipt_verified":False,
        "billing_reconciled":False,"financial_authority":False,"live_authorized":False,
        "provider_calls":0,"new_spend_micro":0,"target_writes":0,"create_retry_authorized":False}

def inspect_native():
    """No expected receipt was emitted in failed run. Self-read can only observe."""
    out=report()
    try:
        probe.need(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
            and sys.flags.no_site and sys.flags.optimize==0 and sys.version_info[:2]==(3,11)
            and old._BOUND.get() is None)
        probe._environment_names(os.environ)
        exe=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Python"/"Python311"/"python.exe"
        probe.need(exe.is_absolute() and Path(sys.executable)==exe and exe.resolve(strict=True)==exe and exe.is_file())
        out["stage"]="RUNTIME"
        db=sqlite3.connect(":memory:",isolation_level=None,timeout=2)
        try:runtime=old._runtime(db)
        finally:db.close()
        probe.need(re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}",runtime[0]) is not None)
        out["runtime_version"]=runtime[0]
        out["runtime_version_match"],out["runtime_source_match"],out["runtime_options_match"]=[
            a==b for a,b in zip(runtime[:3],probe.RUNTIME)]
        out["stage"]="TOKEN"
        api=old.Native();token=api.token();sid=old.owner(token);integrity=api.process_integrity()
        out["stage"]="PROFILE"
        local=api.local();leaf=local/probe.AREA
        probe.need(len(str(leaf/(probe.NAME+"-journal")))<248)
        out["stage"]="ANCESTORS"
        refs=[];volume=None
        with ExitStack() as stack:
            for path in list(reversed(local.parents))+[local]:
                options={"root":path==Path(local.anchor),"local":path==local}
                h=stack.enter_context(api.hold(path,"PATH"))
                entry=old._directory(api,h,sid,volume,**options)
                volume=entry[0][0];refs.append((path,entry,options))
            out["ancestor_acl_verified"]=True
            out["stage"]="LEAF_PRESENCE"
            with api.handle(leaf,absent_ok=True) as h:
                if h is None:
                    with api.handle(leaf,absent_ok=True) as again:
                        probe.need(again is None)
                    for path,expected,opts in refs:
                        with api.hold(path,"DIRECTORY_CHANGE") as parent:
                            probe.need(old._directory(api,parent,sid,volume,**opts)==expected)
                    probe.need(api.token()==token and api.process_integrity()==integrity and api.local()==local)
                    out["observation"]="LEAF_ABSENT_TWICE";out["stage"]="DONE";return out
                out["observation"]="LEAF_PRESENT"
            out["stage"]="LEAF_ACL"
            h=stack.enter_context(api.hold(leaf,"DIRECTORY_ACL"))
            entry=old._directory(api,h,sid,volume,private=True)
            refs.append((leaf,entry,{"private":True}))
            probe.need(len({r[1][0] for r in refs})==len(refs) and acl._effective_directory_access(leaf,sid) is True)
            store=probe.ProbeStore(api,sid,leaf,refs,token,integrity)
            try:
                store.check();out["leaf_acl_verified"]=True
                out["stage"]="INVENTORY"
                names=set(os.listdir(leaf));kind=classify_names(names)
                if kind!="FILE_ONLY":
                    probe.need(set(os.listdir(leaf))==names);store.check()
                    out["observation"]=kind;out["stage"]="DONE";return out
                out["stage"]="FILE_ACL"
                identity=store.verify(probe.NAME)
                with probe._hold_read_only(api,leaf/probe.NAME) as fh:
                    metadata=api.metadata(fh)
                    probe.need(old.fs.metadata(metadata,directory=False,volume=volume)==identity[0])
                    out["file_acl_verified"]=True
                    if metadata["size"]==0:
                        out["observation"]="FILE_EMPTY"
                    elif runtime[:3]!=probe.RUNTIME:
                        out["observation"]="FILE_PRESENT_RUNTIME_MISMATCH"
                    else:
                        out["stage"]="SQLITE_RO"
                        # No sidecars, no SQLite recovery, no write-capable URI.
                        probe.need(metadata["size"]<=1048576)
                        want=probe.record_for(identity);raw=policy.canonical(want)
                        with probe._connection(store,identity,readonly=True,runtime_prefix=probe.RUNTIME) as (db,actual):
                            probe.need(actual==runtime)
                            db.execute("BEGIN")
                            probe.need(db.execute("PRAGMA user_version").fetchone()==(26,))
                            probe._check_record(db,raw,identity)
                        out["observation"]="ONE_CANONICAL_RECORD_OBSERVED_ONLY"
                        out["record_count"]=1
                        out["policy_sha256"]=policy.digest(want)
                        out["store_identity_sha256"]=want["store_identity_sha256"]
                    out["stage"]="RECHECK"
                    probe.need(api.metadata(fh)==metadata and store.verify(probe.NAME,identity)==identity)
                    out["file_identity_stable"]=True
                    store.check()
            finally:store.active=False
        out["stage"]="DONE";return out
    except Exception:
        # Finite stage only; no raw exception, path, ACL, SID, payload, or secret.
        out["status"]="P4_CUSTODY_RECONCILE_STOP_RO"
        out["record_count"]=0;out["policy_sha256"]=None;out["store_identity_sha256"]=None
        if out["observation"]=="ONE_CANONICAL_RECORD_OBSERVED_ONLY":out["observation"]="LEAF_PRESENT"
        return out
