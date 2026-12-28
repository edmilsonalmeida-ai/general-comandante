"""Read-only fixed historical pilot journal classification; no PG or dispatch."""
import json,os,sqlite3,sys,socket
from hashlib import sha256
from contextlib import ExitStack
from core import d3_pilot_journal35 as j,d3_pilot_approval35 as a
from core import p2_retention_carry_host35 as host,p2_retention_inspect35 as inspector
from core import p2_windows_store35 as nt,p2_d3_carry_anchor35 as anchor
from core.colony_postgres_broker import canonical
from core.ring9_runtime import require
HIST_JOB=52386375952
HIST_WORKFLOW=472110565
HIST_HEAD='b0b887dfd28059074c407b2f28fba3874ff5e863'
HIST_SOURCE='c8d3d32c67bf3565caf3399e0bed9a33370d1aee65d547881f2974481361d68a'
CODE='8601a3a2a245f7a742ddffec4e7cddc71fa759e23434a49d64d1c1af6d10d813'
POSSESSION='403301fceb8d3aceb1a42c46cfca1e2c0744cc4b400f8bc6f487abfce11342e4'
def summarize(db,ident):
    rows=db.execute('SELECT id,meta FROM ctl LIMIT 2').fetchall()
    require(len(rows)==1 and rows[0][0]==1 and type(rows[0][1]) is bytes and 0<len(rows[0][1])<=4096)
    raw=rows[0][1]
    obj=a.parse(raw);require(type(obj) is list and len(obj)==3 and obj[0]==j.DOMAIN and canonical(obj)==raw)
    meta=obj[1];require(type(meta) is dict and set(meta)==j.KEYS and all(j.pin(v)==v for v in meta.values()))
    job=a.ExpectedJob(HIST_JOB,HIST_WORKFLOW,HIST_HEAD,HIST_SOURCE,a.scope_pin())
    require(meta['job']==job.id and meta['code']==CODE and meta['before']==anchor.CURRENT_PIN and meta['possession']==POSSESSION
        and raw==j.meta_bytes(meta,ident))
    wanted=j.digest(['G4-FORRAGEIRAS-PILOT-OWN-RUN',job.id,meta['approval_transport'],meta['plan'],'forrageiras',5104203,anchor.CURRENT_PIN,POSSESSION])
    require(meta['review']==wanted)
    events,chain=j.audit(db,raw)
    count=len(events);require(db.execute('PRAGMA user_version').fetchone()==(41+count,))
    expired_at_stop=None
    if count==1:
        payload=db.execute('SELECT raw FROM evidence WHERE id=1').fetchone()[0]
        obj=a.parse(payload);require(type(obj) is dict and canonical(obj)==payload
            and set(obj)=={'plan','phase','before','signed_request','request_sha256'}
            and obj['plan']==meta['plan'] and obj['phase']=='open' and obj['before']==anchor.CURRENT_PIN)
        frame=obj['signed_request']['frame']
        require(type(frame) is dict and frame['action']=='open' and type(frame['issued']) is int
                and type(frame['expires']) is int and 0<frame['expires']-frame['issued']<=120
                and j.digest(frame)==obj['request_sha256'])
        expired_at_stop=frame['expires']<=1798492720
    return {'status':'G4_PILOT_JOURNAL_READ_ONLY_MATCH','historical_run':HIST_JOB,'event_count':count,
        'pending_open_expired_at_stop':expired_at_stop,'pending':bool(count%2),'last_phase':events[-1][1] if events else 'NONE','last_state':events[-1][2] if events else 'NONE',
        'journal_chain_sha256':chain,'journal_identity_sha256':j.digest(ident),'metadata_sha256':sha256(raw).hexdigest(),
        'historical_job_verified':True,'plan_transport_pins_consistent_only':True,'native_reads_only':True,
        'provider_calls':0,'actual_get_calls':0,'writes':0,'dispatch_authorized':False,'recovery_authorized':False}
def inspect():
    require(sys.platform=='win32' and sys.flags.isolated==1 and sys.flags.dont_write_bytecode==1 and sys.flags.no_site==1 and socket.gethostname()=='DESKTOP-17H2JDJ')
    with host.original_scope() as origin:
        base=origin.base;area=base.directory.parent/j.AREA;path=area/j.NAME;api=base.api
        with ExitStack() as stack:
            ah=stack.enter_context(api.hold(area,'DIRECTORY_ACL'))
            # OPEN_EXISTING, read + READ_CONTROL + attributes, share-read only.
            fh=api.open(str(path),0x80000000|0x20080,1,None,3,0x00200080,None)
            require(fh not in (None,api.invalid));stack.callback(api.close,fh)
            mid=api.metadata(fh);require(0<mid['size']<=1024*1024)
            api.object_integrity(fh);nt.verify_acl(api.read_acl(fh),base.sid,'database')
            entry=nt._directory(api,ah,base.sid,base.volume,private=True)
            refs=base.refs[:-1]+[(area,entry,{'private':True})]
            require(len({x[1][0] for x in refs})==len(refs) and entry[0]!=base.refs[-1][1][0]
                    and nt.acl._effective_directory_access(area,base.sid) is True)
            sibling=nt.Store(api,base.sid,area,refs,base.token,base.integrity);sibling.runtime=base.runtime
            try:
                def snapshot():
                    sibling.check();require(origin.verify_original() is True and set(os.listdir(area))=={j.NAME})
                    fid=sibling.file(path,'database')
                    require(api.metadata(fh)==mid and nt.fs.metadata(mid,directory=False,volume=base.volume)==fid)
                    ident=(fid,tuple(x[1][0] for x in refs))
                    for suffix in ('-journal','-wal','-shm'):api.absent(area/(j.NAME+suffix),'TARGET_PRESENT')
                    with path.open('rb') as fp:raw=fp.read(1024*1024+1)
                    require(len(raw)==mid['size'] and raw[:16]==b'SQLite format 3\x00' and raw[18:20]==b'\x01\x01')
                    require(origin.verify_original() is True and api.metadata(fh)==mid)
                    return ident,sha256(raw).hexdigest()
                before=snapshot();db=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True,isolation_level=None,timeout=5)
                try:
                    nt.settings(db,readonly=True);require(nt._runtime(db)==base.runtime)
                    db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA query_only').fetchone()==(1,))
                    db.execute('BEGIN');result=summarize(db,before[0])
                finally:db.close()
                require(snapshot()==before and origin.verify_original() is True)
                return {**result,'journal_file_sha256':before[1],'native_acl_fileid_verified':True,'file_unchanged':True}
            finally:
                sibling.active=False
def launch():
    try:print(json.dumps(inspect(),sort_keys=True,separators=(',',':')),flush=True);return 0
    except nt.StoreStop as exc:
        print('G4_PILOT_JOURNAL_RO_STOP '+nt.reason(exc),flush=True);return 1
    except BaseException:
        print('G4_PILOT_JOURNAL_RO_STOP RECONCILE_ONLY',flush=True);return 1
