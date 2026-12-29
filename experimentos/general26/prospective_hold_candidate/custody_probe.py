"""Inactive one-record custody probe. No entry point, credentials or financial effects.
Future separately reviewed protected launcher must authenticate caller and source.
Never invoke old storage()/bound_area() or enumerate legacy/T2 descendants.
"""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os,sqlite3,sys
from core import p2_windows_store35 as old
from core import p2_windows_acl35 as acl
from experimentos.general26.prospective_hold_candidate import policy

AREA="GENERAL-E26-PROSPECTIVE-POLICY-V1"
NAME="policy.sqlite3"
DOMAIN="general26-prospective-policy-custody-probe-v1"
UNKNOWN_INVENTORY=policy.digest([DOMAIN,"UNRESOLVED_INVENTORY_NOT_AUTHORITY"])
RUNTIME=("3.45.1","5ec1620c08962aa105a2b63ebde608c1b2c6cae09f43ef6efa795355916ea9f8",
         "d3e9fe67e399e64cea48a19c34a74d698f046e31ef2cafeaee5427e293bd9ec1")
SCHEMA="CREATE TABLE policy(id INTEGER PRIMARY KEY CHECK(id=1), raw BLOB NOT NULL CHECK(typeof(raw)='blob' AND length(raw) BETWEEN 1 AND 16384)) STRICT"
def need(ok):old.need(bool(ok),"PROSPECTIVE_CUSTODY_STOP")

class ProbeStore(old.Store):
    def inventory(self,name,rollback):
        need(name==NAME and type(rollback) is bool)
        need(set(os.listdir(self.directory))==({NAME,NAME+"-journal"} if rollback else {NAME}))
    def allocate_once(self):
        self.check();need(not os.listdir(self.directory))
        for suffix in ("","-journal","-wal","-shm"):
            self.api.absent(self.directory/(NAME+suffix),"TARGET_PRESENT")
        path=self.directory/NAME
        fid=self.api.create_database(path,self.sid,self.volume)
        need(self.file(path,"database")==fid)
        return self.verify(NAME)

# Exact bootstrap names only; future protected launcher supplies this clean
# environment explicitly with no inherited secrets or extras.
SAFE_ENV=frozenset(("SYSTEMROOT","WINDIR","SYSTEMDRIVE","LOCALAPPDATA","USERPROFILE",
                    "TEMP","TMP","USERNAME","COMPUTERNAME","PATH"))
def _environment_names(names):
    names=list(names)
    need(all(type(k) is str and k.isascii() for k in names))
    upper={k.upper() for k in names}
    need(len(names)==len(upper) and upper==SAFE_ENV)
def _native_context():
    need(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
         and sys.flags.no_site and sys.flags.optimize==0 and sys.version_info[:2]==(3,11)
         and old._BOUND.get() is None)
    # Names only; never read or load credential values.
    _environment_names(os.environ)
    exe=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Python"/"Python311"/"python.exe"
    need(exe.is_absolute() and Path(sys.executable)==exe and exe.resolve(strict=True)==exe and exe.is_file())
    # In-memory observation only, before any directory allocation or host path traversal.
    db=sqlite3.connect(":memory:",isolation_level=None,timeout=2)
    try:need(old._runtime(db)[:3]==RUNTIME)
    finally:db.close()

@contextmanager
def _native_store(*,create):
    """Exact new local sibling; read-only reopen never creates or repairs."""
    _native_context();need(type(create) is bool)
    api=old.Native();token=api.token();sid=old.owner(token)
    integrity=api.process_integrity();local=api.local();leaf=local/AREA
    need(len(str(leaf/(NAME+"-journal")))<248)
    refs=[];volume=None
    with ExitStack() as stack:
        for path in list(reversed(local.parents))+[local]:
            options={"root":path==Path(local.anchor),"local":path==local}
            h=stack.enter_context(api.hold(path,"PATH"))
            entry=old._directory(api,h,sid,volume,**options)
            volume=entry[0][0];refs.append((path,entry,options))
        if create:api.create_directory(leaf,sid)
        h=stack.enter_context(api.hold(leaf,"DIRECTORY_ACL"))
        entry=old._directory(api,h,sid,volume,private=True)
        refs.append((leaf,entry,{"private":True}))
        need(len({r[1][0] for r in refs})==len(refs) and acl._effective_directory_access(leaf,sid) is True)
        store=ProbeStore(api,sid,leaf,refs,token,integrity)
        try:
            store.check();yield store;store.check()
        finally:store.active=False

def record_for(identity):
    """Never treat unknown inventory as complete or this identity as authority."""
    ident_sha=policy.digest([DOMAIN,identity])
    return policy.build(store_identity_sha256=ident_sha,inventory_sha256=UNKNOWN_INVENTORY,
                        commitments=[],unresolved_inventory=True)

def _check_record(db,raw,identity):
    need(db.execute("SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()==
         [("table","policy",SCHEMA)])
    need(db.execute("PRAGMA quick_check").fetchall()==[("ok",)])
    rows=db.execute("SELECT id,raw FROM policy ORDER BY id LIMIT 2").fetchall()
    need(rows==[(1,raw)] and type(raw) is bytes and 0<len(raw)<=16384)
    want=record_for(identity)
    need(policy.verify_readback(raw,expected_sha256=policy.digest(want),
        expected_store_identity_sha256=want["store_identity_sha256"],expected_inventory_sha256=UNKNOWN_INVENTORY)==want)
    need(want["bounded_projection_micro"]==0 and want["live_authorized"] is False)

@contextmanager
def _connection(store,identity,*,readonly,runtime_prefix):
    store.verify(NAME,identity)
    uri=(store.directory/NAME).as_uri()+("?mode=ro" if readonly else "?mode=rw")
    db=sqlite3.connect(uri,uri=True,isolation_level=None,timeout=2)
    try:
        old.settings(db,readonly=readonly)
        if readonly:
            db.execute("PRAGMA query_only=ON")
            need(db.execute("PRAGMA query_only").fetchone()==(1,))
        runtime=old._runtime(db)
        need(runtime[:3]==runtime_prefix)
        store.verify(NAME,identity)
        yield db,runtime
    finally:
        db.close();store.verify(NAME,identity)

def _read(store,identity,*,expected_identity,expected_policy,runtime_prefix,expected_runtime=None):
    want=record_for(identity);raw=policy.canonical(want)
    need(want["store_identity_sha256"]==expected_identity and policy.digest(want)==expected_policy)
    with _connection(store,identity,readonly=True,runtime_prefix=runtime_prefix) as (db,runtime):
        need(expected_runtime is None or runtime==expected_runtime)
        db.execute("BEGIN")
        _check_record(db,raw,identity);store.verify(NAME,identity)
    store.verify(NAME,identity)
    return want

def _record_once(store,*,runtime_prefix):
    """Internal testable seam; no native trust implied by a fake Store."""
    identity=store.allocate_once();want=record_for(identity);raw=policy.canonical(want)
    with _connection(store,identity,readonly=False,runtime_prefix=runtime_prefix) as (db,runtime):
        db.execute("BEGIN IMMEDIATE")
        try:
            need(db.execute("SELECT type,name FROM sqlite_schema").fetchall()==[])
            db.execute("PRAGMA user_version=26")
            store.verify(NAME,identity,rollback=True)
            db.execute(SCHEMA);db.execute("INSERT INTO policy VALUES(1,?)",(raw,))
            _check_record(db,raw,identity)
            store.verify(NAME,identity,rollback=True)
            # A returned exception may conceal a successful durable commit.
            # Never reopen for write, reallocate, auto-retry or clear the area.
            db.commit();store.verify(NAME,identity)
        except BaseException:
            if db.in_transaction:db.rollback()
            raise
    verified=_read(store,identity,expected_identity=want["store_identity_sha256"],
                   expected_policy=policy.digest(want),runtime_prefix=runtime_prefix,expected_runtime=runtime)
    need(verified==want)
    return want

def _receipt(store,identity,want):
    _native_context();need(type(store) is ProbeStore and store.active)
    store.verify(NAME,identity);need(want==record_for(identity))
    return {"status":"PROSPECTIVE_POLICY_PROBE_CUSTODY_MATCH_ONLY","policy_sha256":policy.digest(want),
        "store_identity_sha256":want["store_identity_sha256"],"inventory_sha256":UNKNOWN_INVENTORY,
        "inventory_unresolved":True,"record_count":1,"bounded_projection_micro":0,
        "native_probe_custody_verified":True,"billing_reconciled":False,
        "credential_binding_proven":False,"financial_authority":False,"live_authorized":False,
        "provider_calls":0,"new_spend_micro":0}

def _create_probe_native():
    """Inactive; future protected source/owner approval is outside this module."""
    with _native_store(create=True) as store:
        # Hold the new file against deletion/rename throughout use; created by
        # exact CREATE_NEW once. No existing path is reused.
        alloc=store.allocate_once();path=store.directory/NAME
        with store.api.hold(path,"FILE_CHANGE") as h:
            need(old.fs.metadata(store.api.metadata(h),directory=False,volume=store.volume)==alloc[0])
            # Adapt internal allocation seam to already exclusively created file.
            # Never allocate again; same native identity checked before/after.
            result=_write_allocated_native(store,alloc)
            need(old.fs.metadata(store.api.metadata(h),directory=False,volume=store.volume)==alloc[0])
            receipt=_receipt(store,alloc,result)
    return receipt

def _write_allocated_native(store,identity):
    # Use a narrow bound wrapper without calling CREATE_NEW twice.
    class Bound:
        directory=store.directory
        def allocate_once(self):
            store.verify(NAME,identity);return identity
        def verify(self,*args,**kwargs):return store.verify(*args,**kwargs)
    return _record_once(Bound(),runtime_prefix=RUNTIME)

@contextmanager
def _hold_read_only(api,path):
    """No FILE_SHARE_WRITE or FILE_SHARE_DELETE: independent RO re-open."""
    h=api.open(str(path),0x20080,1,None,3,0x02200000,None)
    need(h not in (None,api.invalid))
    try:yield h
    finally:need(api.close(h))

def _verify_probe_native(*,expected_identity,expected_policy):
    """Independent later RO verification; expected pins are external, no TOFU."""
    policy.pin(expected_identity);policy.pin(expected_policy)
    with _native_store(create=False) as store:
        identity=store.verify(NAME)
        with _hold_read_only(store.api,store.directory/NAME) as h:
            need(old.fs.metadata(store.api.metadata(h),directory=False,volume=store.volume)==identity[0])
            want=_read(store,identity,expected_identity=expected_identity,expected_policy=expected_policy,
                       runtime_prefix=RUNTIME)
            need(old.fs.metadata(store.api.metadata(h),directory=False,volume=store.volume)==identity[0])
            receipt=_receipt(store,identity,want)
    return receipt
