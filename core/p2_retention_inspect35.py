"""Post-STOP read-only inspection. Never creates, repairs, or resumes a journal."""
from contextlib import contextmanager
from hashlib import sha256
from datetime import datetime, timezone
import os, re, sqlite3, sys
from core import p2_journal35 as j, p2_retention35 as r, p2_retention_journal35 as d
from core import p2_windows_store35 as nt, p2_retention_storage35 as st
from core.ring9_runtime import require

def summarize(data, identity, d1, *, now):
    return _validate_snapshot(data, identity, d1, now=now)[0]


def _validate_snapshot(data, identity, d1, *, now):
    manifest,_,state,chain,issues,rows,pending,_=data
    require(type(manifest) is dict and set(manifest)=={'plan','before','identity'})
    require(j.pack(manifest['identity'])==j.pack(identity))
    require(type(chain) is str and re.fullmatch('[0-9a-f]{64}',chain))
    require(state in ('ACTIVE','STOP') and len(rows) in (2,3))
    require(type(pending) is bool and len(issues)<=1)
    prior=r._recover(d1,manifest['before'],chain=r.D1_CHAIN,receipt_set=r.D1_RECEIPTS,observed_at=now)
    plan=manifest['plan']
    cycle=r.Retention(prior,plan['nonce'],plan['sessions'])
    require(j.pack(d.plan(cycle))==j.pack(plan))
    elapsed=[]
    for n,(claim,result) in enumerate(rows):
        role,action=d.expected(n)
        require(claim['role']==role and claim['parameter']['action']==action)
        if result is not None:
            require(n==len(elapsed))
            elapsed.append(action)
    require(elapsed in (['open'],['open','read_memory']))
    require(pending==(len(elapsed)<len(rows)))
    require(len(rows)==len(elapsed)+int(pending))
    require(not issues or (set(issues)=={2} and len(elapsed)==2))
    require(len(rows)!=3 or (pending and set(issues)=={2}))
    return {'status':'D2_LOCAL_INSPECTION_ONLY','journal_state':state,
            'chain_sha256':chain,'file_identity_sha256':sha256(j.pack(identity)).hexdigest(),
            'claims':len(rows),'settled':len(elapsed),'issued':len(issues),
            'pending':pending,'last_settled':elapsed[-1],
            'd1_chain_verified':True,'d1_receipt_set_verified':True,
            'pg_readback_verified':False,'recovery_authorized':False,'writes':0}, cycle

def file_hash(path, api, expected, volume):
    # Held metadata handle blocks deletion; this hash is read-only and bounded.
    with api.hold(path,'FILE_CHANGE') as h:
        meta=api.metadata(h)
        require(nt.fs.metadata(meta,directory=False,volume=volume)==expected and
                0<meta['size']<=32*1024*1024)
        with path.open('rb') as f:
            raw=f.read(32*1024*1024+1)
        require(len(raw)==meta['size'])
        return sha256(raw).hexdigest()

@contextmanager
def inspect_scope():
    """Public inspector. Only its original, sanitized summary can leave this scope."""
    with _private_snapshot() as (report, _, __):
        yield report


@contextmanager
def _private_snapshot():
    """For trusted in-process comparison only. Never print or serialize the tuple."""
    require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
    with j.windows_area(anchor=st.B_ANCHOR,admission=st.C_ADMISSION) as d1path:
        base=nt.bound_store(d1path)
        require(base.retained is not None and base.retained[1:]==(st.B_ANCHOR,st.C_ADMISSION)
                and base.retained_names()=={nt.ADMISSION})
        d1id=base.verify(nt.JOURNAL)
        area=base.directory.parent/st.AREA; path=area/st.FILENAME
        api=base.api
        with api.hold(area,'DIRECTORY_ACL') as h:
            entry=nt._directory(api,h,base.sid,base.volume,private=True)
            refs=base.refs[:-1]+[(area,entry,{'private':True})]
            require(len({x[1][0] for x in refs})==len(refs) and entry[0]!=base.refs[-1][1][0])
            require(nt.acl._effective_directory_access(area,base.sid) is True)
            sibling=nt.Store(api,base.sid,area,refs,base.token,base.integrity)
            # Any sidecar or unknown entry => refuse, never SQLite recovery.
            def verify():
                sibling.check();base.verify(nt.JOURNAL,d1id)
                require(base.retained_names()=={nt.ADMISSION} and set(os.listdir(area))=={st.FILENAME})
                return sibling.file(path,'database')
            fid=verify();identity=(fid,tuple(x[1][0] for x in refs))
            before=file_hash(path,api,fid,base.volume);old=file_hash(d1path,api,d1id[0],base.volume)
            try:
                require(verify()==fid)
                # D1 is read only. No lease is fabricated: this certifies local
                # archive consistency, not a live PG lease or readback.
                db1=j.connect(d1path,d1id,True)
                try:
                    db1.execute('PRAGMA query_only=ON');require(db1.execute('PRAGMA query_only').fetchone()==(1,))
                    db1.execute('BEGIN');data1=j.audit(db1);require(j.pack(data1[0]['identity'])==j.pack(d1id))
                finally:db1.close()
                require(verify()==fid)
                db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
                try:
                    nt.settings(db,readonly=True);require(nt._runtime(db)==base.runtime)
                    db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA query_only').fetchone()==(1,))
                    db.execute('BEGIN');data=d.audit(db)
                    result,cycle=_validate_snapshot(data,identity,data1,now=datetime.now(timezone.utc))
                finally:db.close()
                require(verify()==fid and file_hash(path,api,fid,base.volume)==before and
                        file_hash(d1path,api,d1id[0],base.volume)==old)
                report={**result,'journal_sha256':before,'d1_unchanged':True,'explicit_acl':True}
                try:
                    yield report,cycle,data
                finally:
                    # A comparison may involve a database round-trip. Recheck both
                    # physical archives and their guards before releasing the scope.
                    require(verify()==fid and file_hash(path,api,fid,base.volume)==before
                            and file_hash(d1path,api,d1id[0],base.volume)==old)
                    nt.check_marker(base,anchor=st.B_ANCHOR)
            finally:sibling.active=False
