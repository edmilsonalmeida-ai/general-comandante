"""Protected read-only D2 carry admission; no login, lease acquisition, broker
dispatch, restoration, old writes or operational authority. Private objects only.
The caller supplies the existing authenticated broker, restricted TLS connection
and holds the actual GEN2 lease for this entire context."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime,timezone
from hashlib import sha256
from types import MappingProxyType
import copy,json,os,re,sqlite3,sys

from core import p2_journal35 as j,p2_retention35 as r,p2_retention_journal35 as d
from core import p2_retention_storage35 as st,p2_windows_store35 as nt
from core import p2_retention_inspect35 as inspector,p2_retention_reconcile35 as rec
from core.ring9_runtime import ROLES,check_binding,require,digest
from core.ring9_host_readback import HostReadback,LOCK_QUERY,ROLE_QUERY
from core.p2_coordinator35 import stable_snapshot
from core.colony_postgres_broker import Broker
from core.micelio_ledger import token

# Existing public TLS destination pin, scripts/general35_session_lab.py.
HOST_PIN='4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69'
SESSION_IDENTITY="""SELECT pg_backend_pid(),session_user='general35_host'
 AND current_user=session_user AND current_database()='general_lab'"""
PENDING_RECEIPT="""SELECT to_jsonb(r)-'nonce',r.nonce FROM general_colony35.broker_receipt r
 WHERE r.generation=2 AND r.agent_id=%s AND r.session_id=%s::uuid
 AND r.action='read_memory' AND r.request_sha256=%s"""
# Identical to sql/general35_send_message.sql read_memory result, including
# PostgreSQL JSONB text, physical version ordering and full actor namespace.
MEMORY_TEXT="""SELECT coalesce(jsonb_agg(jsonb_build_array(substr(memory_key,66),version,payload)
 ORDER BY memory_key,version),'[]')::text FROM general_colony35.memory
 WHERE agent_id=%s AND starts_with(memory_key,%s)"""
GEN1_ROWS="""SELECT jsonb_build_array(substr(m.memory_key,66),m.version,m.payload),
 m.agent_id,s.agent_id FROM general_colony35.memory m
 JOIN general_colony35.session s ON s.session_id=m.session_id
 WHERE m.agent_id=%s AND starts_with(m.memory_key,%s) AND s.broker_generation=1
 ORDER BY m.memory_key,m.version"""
HASH_REF=re.compile('sha256:[a-f0-9]{64}')

@dataclass(frozen=True,repr=False)
class OriginalProof:
    base: object
    d1_path: object
    _d1_audit: tuple
    _d2_audit: tuple
    identity_digest: str
    file_digest: str
    d1_digest: str
    verify_original: object
    @property
    def d1_audit(self):return copy.deepcopy(self._d1_audit)
    @property
    def d2_audit(self):return copy.deepcopy(self._d2_audit)

@dataclass(frozen=True,repr=False)
class CarryAdmission:
    origin: OriginalProof
    cycle: r.Retention
    lease: object
    _pg_current: bytes
    _open_claim: bytes
    _open_result: bytes
    _read_claim: bytes
    _read_result: bytes
    _read_nonce: str
    opaque_by_role: object
    history_digest: str
    _summary: bytes
    @property
    def pg_current(self):return j.unpack(self._pg_current)
    @property
    def open_claim(self):return j.unpack(self._open_claim)
    @property
    def open_parameter(self):return self.open_claim['parameter']
    @property
    def open_result(self):return j.unpack(self._open_result)
    @property
    def read_claim(self):return j.unpack(self._read_claim)
    @property
    def read_parameter(self):return self.read_claim['parameter']
    @property
    def read_result(self):return j.unpack(self._read_result)
    @property
    def read_nonce(self):return self._read_nonce
    @property
    def opaque_allowlist(self):return self.opaque_by_role[ROLES[0]]
    @property
    def summary(self):return j.unpack(self._summary)
    def verify_original(self):return self.origin.verify_original()

def _read_audit(db,audit):
    db.execute('PRAGMA query_only=ON')
    require(db.execute('PRAGMA query_only').fetchone()==(1,))
    db.execute('BEGIN')
    return audit(db)

@contextmanager
def original_scope():
    """Existing exact files only, bound B/C scope remains active across yield.
    Callback verifies fixed original D2 FileID and bytes, unchanged D1 and B/C.
    No PG use or fabricated lease. No sidecar/hot recovery or writable open."""
    require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
    try:
        with j.windows_area(anchor=st.B_ANCHOR,admission=st.C_ADMISSION) as d1path:
            base=nt.bound_store(d1path)
            require(base.retained is not None and base.retained[1:]==(st.B_ANCHOR,st.C_ADMISSION)
                    and base.retained_names()=={nt.ADMISSION})
            d1id=base.verify(nt.JOURNAL)
            area=base.directory.parent/st.AREA;path=area/st.FILENAME
            api=base.api
            with api.hold(area,'DIRECTORY_ACL') as h,api.hold(d1path,'FILE_CHANGE') as d1h,api.hold(path,'FILE_CHANGE') as d2h:
                entry=nt._directory(api,h,base.sid,base.volume,private=True)
                refs=base.refs[:-1]+[(area,entry,{'private':True})]
                require(len({x[1][0] for x in refs})==len(refs) and entry[0]!=base.refs[-1][1][0])
                require(nt.acl._effective_directory_access(area,base.sid) is True)
                sibling=nt.Store(api,base.sid,area,refs,base.token,base.integrity)
                try:
                    def inventory():
                        sibling.check();base.verify(nt.JOURNAL,d1id)
                        require(base.retained_names()=={nt.ADMISSION} and set(os.listdir(area))=={st.FILENAME})
                        fid=sibling.file(path,'database')
                        require(nt.fs.metadata(api.metadata(d1h),directory=False,volume=base.volume)==d1id[0]
                                and nt.fs.metadata(api.metadata(d2h),directory=False,volume=base.volume)==fid)
                        return fid
                    fid=inventory();identity=(fid,tuple(x[1][0] for x in refs))
                    ident_digest=sha256(j.pack(identity)).hexdigest()
                    require(ident_digest==rec.D2_ID)
                    d2hash=inspector.file_hash(path,api,fid,base.volume)
                    require(d2hash==rec.D2_FILE)
                    d1hash=inspector.file_hash(d1path,api,d1id[0],base.volume)
                    def verify_original():
                        require(base.active and sibling.active and inventory()==fid)
                        nt.check_marker(base,anchor=st.B_ANCHOR)
                        require(inspector.file_hash(path,api,fid,base.volume)==d2hash
                                and inspector.file_hash(d1path,api,d1id[0],base.volume)==d1hash
                                and inventory()==fid)
                        return True
                    db1=j.connect(d1path,d1id,True)
                    try:
                        data1=_read_audit(db1,j.audit)
                        require(j.pack(data1[0]['identity'])==j.pack(d1id)
                                and data1[2]=='COMPLETE' and data1[3]==r.D1_CHAIN
                                and j.unpack(data1[7])['receipt_set_digest']==r.D1_RECEIPTS)
                    finally:db1.close()
                    require(verify_original() is True)
                    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
                    try:
                        nt.settings(db,readonly=True)
                        require(nt._runtime(db)==base.runtime)
                        data2=_read_audit(db,d.audit)
                        require(j.pack(data2[0]['identity'])==j.pack(identity)
                                and data2[2]=='ACTIVE' and data2[3]==rec.D2_CHAIN
                                and len(data2[5])==2 and data2[5][0][1] is not None
                                and data2[5][1][1] is None and data2[6] is True
                                and not data2[4] and data2[7] is None)
                    finally:db.close()
                    require(verify_original() is True)
                    yield OriginalProof(base,d1path,data1,data2,ident_digest,d2hash,d1hash,verify_original)
                    require(verify_original() is True)
                finally:sibling.active=False
    except Exception:
        raise PermissionError('D2_ORIGINAL_RO_STOP_PRESERVE_ALL') from None

def _lease_guard(connection,lease):
    """No acquisition. A supplied callback alone is not sufficient."""
    require(callable(lease) and lease() is True and connection.autocommit is True)
    info=connection.info
    require(info.user=='general35_host' and info.dbname=='general_lab' and info.port==5432
            and type(info.host) is str and sha256(info.host.encode('ascii')).hexdigest()==HOST_PIN
            and bool(connection.pgconn.ssl_in_use))
    row=connection.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    pid=row[0]
    def guard():
        try:
            return (lease() is True and connection.autocommit is True
                    and connection.execute(SESSION_IDENTITY).fetchone()==(pid,True)
                    and connection.execute(LOCK_QUERY).fetchone()==(True,))
        except Exception:return False
    require(guard() is True)
    return guard

def _scope_space(broker,cycle,role):
    actor=cycle.ring.member(role);entry=broker.registry.get(actor)
    require(entry.agent_id==actor and entry.role==role and entry.status=='BOUND')
    return actor,digest([entry.agent_id,entry.memory_ref])+'/'

def _opaque_rows(rows,actor):
    """Independent GEN1 readback rows only; keep exact hash allowlist private."""
    require(type(rows) is list and len(rows)<=64)
    seen=set();out=set()
    for item in rows:
        require(type(item) is tuple and len(item)==3 and item[1]==actor and item[2]==actor)
        row=item[0]
        require(type(row) is list and len(row)==3 and type(row[0]) is str
                and type(row[1]) is int and 0<row[1]<=2**63-1 and type(row[2]) is dict
                and set(row[2])=={'ref'} and type(row[2]['ref']) is str)
        token(row[0]);token(row[2]['ref'])
        key=(row[0],row[1]);require(key not in seen);seen.add(key)
        if not HASH_REF.fullmatch(row[2]['ref']):
            pin=rec.legacy_pin(row);require(pin not in out);out.add(pin)
    return frozenset(out)

def _read_pg(connection,broker,cycle,q,lease):
    """Second independent scoped snapshot of exact pending receipt and memory
    bytes, plus independent GEN1 provenance for all nine opaque allowlists.
    No SQL dispatch, no table changes, no role grant or new connection."""
    require(lease() is True)
    role=ROLES[0]
    actor,prefix=_scope_space(broker,cycle,role)
    require(q['actor']==actor and q['space']+'/'==prefix and q['session']==cycle.sessions[role]
            and q['action']=='read_memory' and q['generation']==2)
    c=connection
    with c.transaction():
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        c.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
        c.execute("SET LOCAL TIME ZONE 'UTC'")
        c.execute("SET LOCAL lock_timeout TO '5s'")
        c.execute("SET LOCAL statement_timeout TO '15s'")
        require(c.execute('SHOW transaction_read_only').fetchone()==('on',))
        c.execute('SET LOCAL ROLE general35_broker')
        require(c.execute(ROLE_QUERY).fetchone()==(True,))
        official=c.execute(PENDING_RECEIPT,(actor,q['session'],q['request_sha256'])).fetchall()
        require(type(official) is list and len(official)==1 and type(official[0]) is tuple and len(official[0])==2)
        receipt,nonce=official[0]
        require(type(receipt) is dict and type(nonce) is str and nonce==q['nonce'])
        allow={};hist_count=0;raw=None
        for name in ROLES:
            a,space=_scope_space(broker,cycle,name)
            # Fixed enum only; no external SQL or caller-supplied role.
            c.execute('SET LOCAL ROLE general35_'+name)
            require(c.execute('SELECT current_user=%s',('general35_'+name,)).fetchone()==(True,))
            historical=c.execute(GEN1_ROWS,(a,space)).fetchall()
            allow[name]=_opaque_rows(historical,a);hist_count+=len(historical)
            if name==role:
                result=c.execute(MEMORY_TEXT,(actor,prefix)).fetchall()
                require(type(result) is list and len(result)==1 and type(result[0]) is tuple and len(result[0])==1)
                raw=result[0][0]
        require(hist_count==12 and len(allow[role])==2 and len(allow)==9)
        require(type(raw) is str and 0<len(raw.encode('utf-8'))<=16384
                and sha256(raw.encode('utf-8')).hexdigest()==receipt['result_sha256'])
        data=json.loads(raw)
        recovered={'receipt':receipt,'data':data,'result_text':raw}
    require(lease() is True)
    return recovered,nonce,MappingProxyType(allow)

@contextmanager
def read_carry(connection,broker,*,lease):
    """Yield private carry evidence only while original archive scope and same
    active TLS/advisory session are checked. Caller must pass an independently
    authorized, pinned broker. This creates no continuation journal."""
    try:
        require(type(broker) is Broker)
        guard=_lease_guard(connection,lease)
        with original_scope() as origin:
            require(guard() is True and origin.verify_original() is True)
            audit=origin.d2_audit;manifest=audit[0];plan=manifest['plan']
            prior=r._recover(origin.d1_audit,manifest['before'],chain=r.D1_CHAIN,
                             receipt_set=r.D1_RECEIPTS,observed_at=datetime.now(timezone.utc))
            cycle=r.Retention(prior,plan['nonce'],plan['sessions'])
            require(j.pack(d.plan(cycle))==j.pack(plan))
            check_binding(broker,cycle.ring)
            opened,opening=audit[5][0];read,pending=audit[5][1]
            require(opening is not None and pending is None)
            reader=HostReadback(connection,broker,cycle.ring)
            current=stable_snapshot(reader())
            require(type(reader._history) is str and re.fullmatch('[a-f0-9]{64}',reader._history))
            history=reader._history
            recovered,nonce,allow=_read_pg(connection,broker,cycle,read['parameter'],guard)
            check=stable_snapshot(reader())
            require(j.pack(current)==j.pack(check) and reader._history==history and
                    guard() is True and origin.verify_original() is True)
            summary=rec.reconcile(cycle,audit,origin.identity_digest,origin.file_digest,
                                  current,recovered,nonce,allow[ROLES[0]])
            require(summary['recovery_authorized'] is False and summary['writes']==0 and
                    summary['matched_committed_receipts']==2 and summary['remaining_effects']==34)
            yield CarryAdmission(origin,cycle,guard,j.pack(current),j.pack(opened),j.pack(opening),
                                 j.pack(read),j.pack(recovered),nonce,allow,history,j.pack(summary))
            require(guard() is True and origin.verify_original() is True)
    except Exception:
        raise PermissionError('D2_CARRY_STOP_READ_ONLY') from None
