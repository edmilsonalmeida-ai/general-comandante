"""Inactive D3 file-only custody seam following a full readonly preflight.

Uses the SAME existing authenticated TLS/backend/advisory lease. Preserves D1,
D2, B/C and completed carry files with no-delete native handles across the
transition. No PG mutation, no allocation, no native D3 authority. Future
caller MUST independently validate incremental PG before/after actual effects.
"""
from contextlib import contextmanager,ExitStack
from hashlib import sha256
import os,sqlite3,sys,threading
from core import p2_d3_carry_anchor35 as anchor,p2_retention_carry_host35 as host
from core import p2_retention_storage35 as prior,p2_retention_carry_storage35 as carry
from core import p2_retention_journal35 as d,p2_retention_inspect35 as inspector,p2_windows_store35 as nt
from core import p2_journal35 as j,p2_retention_reconcile35 as rec
from core.colony_postgres_broker import Broker
from core.ring9_runtime import require,digest

CARRY_FILE='f99b8d86601d9f146268b3aa59ac6f141ee273ac73892ca6c3cc205b0bc71e73'
CARRY_ID='631fcfe0768e5e0299cd3e214ec73a390503c722acc4dc049e3d51a06ad31205'

def check_preflight(receipt):
    """No TOFU or new baseline: exact previously published prospective pins."""
    expected={'status':'D3_CARRY_ANCHOR_READONLY','source_d2_run':anchor.D2_RUN,
              'prospective_carry_file_sha256':CARRY_FILE,
              'prospective_carry_identity_sha256':CARRY_ID,
              'd2_chain_sha256':anchor.D2_CHAIN,'d2_receipt_set_sha256':anchor.D2_RECEIPTS,
              'd2_carried_receipt_set_sha256':anchor.D2_CARRIED,
              'snapshot_sha256':anchor.CURRENT_PIN,'snapshot_receipts_sha256':anchor.CURRENT_RECEIPTS,
              **anchor.COUNTS,'historical':77,'carry_anchor_is_prospective':True,
              'native_owner_approval_proven':False,'native_actor_sessions_proven':False,
              'protected_host_attestation_proven':False,'dispatch_authorized':False,
              'writes':0,'provider_calls':0}
    # Internal structured receipt ONLY. Outer workflow metadata is distinct
    # evidence; never accept arbitrary extra claims or coerce booleans/numbers.
    require(type(receipt) is dict and set(receipt)==set(expected)
            and all(type(receipt[k]) is type(v) and receipt[k]==v for k,v in expected.items()))
    return True

def check_carry(data,identity,original):
    """Structural repeat readback only, exact external chain and receipt pins.
    Complete semantic/PG verification already happened in completed_scope.
    """
    m,_,state,chain,issues,rows,pending,summary=data
    require(state=='COMPLETE' and chain==anchor.D2_CHAIN and pending is False
            and len(rows)==36 and len(issues)==9 and type(summary) is bytes
            and type(m) is dict and m.keys()=={'plan','before','identity','carry'}
            and j.pack(m['identity'])==j.pack(identity)
            and j.pack(m['plan'])==j.pack(original[0]['plan'])
            and j.pack(m['before'])==j.pack(original[0]['before'])
            and all(r is not None for _,r in rows))
    witness=m['carry'];admission=witness['admission']
    require(admission['original_chain']==rec.D2_CHAIN and admission['file_sha256']==rec.D2_FILE
            and admission['file_identity_sha256']==rec.D2_ID
            and admission['pending_receipt_set_sha256']==anchor.D2_CARRIED
            and admission['recovery_authorized'] is False
            and j.pack(rows[0])==j.pack(original[5][0])
            and j.pack(rows[1][0])==j.pack(original[5][1][0])
            and original[5][1][1] is None
            and [[j.sha(j.pack(rows[n][0])),j.sha(j.pack(rows[n][1]))] for n in (0,1)]==witness['carried'])
    first=digest(sorted([rows[n][1]['receipt'] for n in (0,1)],key=lambda q:q['receipt_id']))
    full=digest(sorted([result['receipt'] for _,result in rows],key=lambda q:q['receipt_id']))
    result=j.unpack(summary)
    require(first==anchor.D2_CARRIED and full==anchor.D2_RECEIPTS
            and result['receipt_set_digest']==full
            and result['status']=='P2_D2_CARRY_COMPOSITE_MATCH'
            and type(result['carried_receipts']) is int and result['carried_receipts']==2
            and type(result['newly_executed_receipts']) is int and result['newly_executed_receipts']==34
            and result['plugins_proven'] is False and result['global_homologation'] is False)
    return True

class _Held:
    """Bridge no-delete metadata handles from the initial preflight to
    reacquired file-only scope. Never exposes raw file contents or handles.
    Same-owner hostile write/restore or external admin cannot be ruled out;
    repeated hashes and exact native metadata checks detect observed drift.
    """
    def __init__(self,stack,observed,guard):
        base=observed.base
        require(type(base) is nt.Store and base.active and guard() is True
                and observed.guard() is True and observed.verify_files() is True)
        self.api=base.api;self.sid=base.sid;self.volume=base.volume
        self.token=base.token;self.integrity=base.integrity;self.guard=guard;self.active=True
        self.dirs=[];self.files=[];self.pid=os.getpid()
        for path,entry,options in base.refs:
            h=stack.enter_context(self.api.hold(path,'DIRECTORY_CHANGE'))
            require(nt._directory(self.api,h,self.sid,self.volume,**options)==entry)
            self.dirs.append((path,h,entry,dict(options)))
        for area in (base.directory.parent/prior.AREA,base.directory.parent/carry.AREA):
            h=stack.enter_context(self.api.hold(area,'DIRECTORY_CHANGE'))
            entry=nt._directory(self.api,h,self.sid,self.volume,private=True)
            require(nt.acl._effective_directory_access(area,self.sid) is True)
            self.dirs.append((area,h,entry,{'private':True}))
        require(len({v[2][0] for v in self.dirs})==len(self.dirs))
        for path in (base.directory/nt.PROBE,base.directory/nt.ADMISSION,base.directory/nt.JOURNAL,
                     base.directory.parent/prior.AREA/prior.FILENAME,
                     base.directory.parent/carry.AREA/carry.FILENAME):
            h=stack.enter_context(self.api.hold(path,'FILE_CHANGE'))
            fid=self._file(h);pin=inspector.file_hash(path,self.api,fid,self.volume)
            self.files.append((path,h,fid,pin))
        require(len({v[2] for v in self.files})==len(self.files)
                and self.files[-1][3]==CARRY_FILE)
        self.verify()
        require(observed.verify_files() is True and observed.guard() is True)
    def _file(self,h):
        fid=nt.fs.metadata(self.api.metadata(h),directory=False,volume=self.volume)
        self.api.object_integrity(h);nt.verify_acl(self.api.read_acl(h),self.sid,'database')
        return fid
    def verify(self):
        require(self.active and os.getpid()==self.pid and self.guard() is True
                and self.api.token()==self.token and self.api.process_integrity()==self.integrity)
        for path,h,entry,options in self.dirs:
            require(nt._directory(self.api,h,self.sid,self.volume,**options)==entry)
            with self.api.hold(path,'DIRECTORY_CHANGE') as fresh:
                require(nt._directory(self.api,fresh,self.sid,self.volume,**options)==entry)
        for path,h,fid,pin in self.files:
            require(self._file(h)==fid)
            with self.api.hold(path,'FILE_CHANGE') as fresh:
                require(self._file(fresh)==fid)
            require(inspector.file_hash(path,self.api,fid,self.volume)==pin)
        require(self.guard() is True);return True

def _latch(check):
    """Permanent failure/close latch with a linearized success recheck.

    Running the (potentially slow) native check outside the lock lets another
    failure or close invalidate an in-flight check. The final locked recheck
    is the success linearization point; closure before it always denies.
    """
    active=True;lock=threading.Lock()
    def close():
        nonlocal active
        with lock:active=False
    def verify():
        try:
            with lock:require(active)
            require(check() is True)
            with lock:
                require(active)
                return True
        except BaseException:
            close();raise
    return verify,close

@contextmanager
def file_only_after_preflight(connection,broker,*,lease):
    """Fresh pre-effect complete preflight, then retain only a file verifier.

    Same connection guard is established BEFORE the complete preflight and
    checked through both contexts. Do not call once D3 changes exist. Future
    caller must perform independent incremental PG checks; this function
    never confers authority or permits an effect. Callback expires at exit.
    """
    try:
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and type(broker) is Broker)
        guard=host._lease_guard(connection,lease);require(guard() is True)
        with ExitStack() as bridge_stack:
            bridge=None
            try:
                with anchor.completed_scope(connection,broker,lease=guard) as observed:
                    require(check_preflight(observed.receipt()) and guard() is True)
                    bridge=_Held(bridge_stack,observed,guard)
                    require(bridge.verify() is True and observed.verify_files() is True)
                # completed_scope exits only after the unchanged 267/77
                # independent PG snapshot. Bridge no-delete handles stay open.
                require(bridge.verify() is True and guard() is True)
                with host.original_scope() as origin:
                    base=origin.base;api=base.api;area=base.directory.parent/carry.AREA;path=area/carry.FILENAME
                    require(guard() is True and origin.verify_original() is True)
                    with api.hold(area,'DIRECTORY_ACL') as ah,api.hold(path,'FILE_CHANGE') as fh:
                        entry=nt._directory(api,ah,base.sid,base.volume,private=True)
                        refs=base.refs[:-1]+[(area,entry,{'private':True})]
                        require(len({v[1][0] for v in refs})==len(refs)
                                and nt.acl._effective_directory_access(area,base.sid) is True)
                        sibling=nt.Store(api,base.sid,area,refs,base.token,base.integrity)
                        try:
                            def inventory():
                                sibling.check();require(set(os.listdir(area))=={carry.FILENAME})
                                fid=sibling.file(path,'database')
                                require(nt.fs.metadata(api.metadata(fh),directory=False,volume=base.volume)==fid)
                                return fid
                            fid=inventory();ident=(fid,tuple(v[1][0] for v in refs))
                            require(sha256(j.pack(ident)).hexdigest()==CARRY_ID
                                    and inspector.file_hash(path,api,fid,base.volume)==CARRY_FILE)
                            db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
                            try:
                                nt.settings(db,readonly=True);require(nt._runtime(db)==base.runtime)
                                require(check_carry(host._read_audit(db,d.audit),ident,origin.d2_audit))
                            finally:db.close()
                            def current_files():
                                return (bridge.verify() is True and guard() is True
                                        and origin.verify_original() is True and inventory()==fid
                                        and inspector.file_hash(path,api,fid,base.volume)==CARRY_FILE
                                        and inventory()==fid and guard() is True)
                            verify_files,close_files=_latch(current_files)
                            try:
                                require(verify_files() is True);yield verify_files
                                require(verify_files() is True)
                            finally:close_files()
                        finally:sibling.active=False
                require(bridge.verify() is True and guard() is True)
            finally:
                if bridge is not None:bridge.active=False
    except Exception:
        raise PermissionError('D3_FILE_ANCHOR_STOP_RECONCILE_READ_ONLY') from None
