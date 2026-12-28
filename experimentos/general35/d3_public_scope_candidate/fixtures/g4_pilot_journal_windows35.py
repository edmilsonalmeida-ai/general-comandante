"""Hosted Windows only: actual NTFS pilot journal, synthetic packets, no effects."""
import os,sys,sqlite3,subprocess
from pathlib import Path
from hashlib import sha256
from contextlib import contextmanager
if not (sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
        and os.environ.get('GITHUB_EVENT_NAME')=='pull_request'
        and os.environ.get('RUNNER_NAME')!='GENERAL-LAB-WINDOWS'):
    sys.exit('G4_NTFS_HOSTED_ONLY')
root=Path(__file__).resolve().parents[4]
candidate=root/'experimentos/general35/d3_public_scope_candidate'
sys.path[:0]=[str(root),str(root/'tests'),str(candidate/'tests')]
import core
core.__path__=[str(candidate/'core')]+list(core.__path__)
from core import p2_windows_store35 as nt,d3_pilot_journal35 as n
from types import SimpleNamespace

def check(ok):
    if not ok:raise RuntimeError('G4_NTFS_INVARIANT')
def refused(fn):
    try:fn()
    except PermissionError:return
    raise RuntimeError('G4_NTFS_UNEXPECTED_ACCEPT')

def snapshot(base):
    ident=base.verify(nt.JOURNAL)
    return ident,tuple((base.file(base.directory/name,'database'),
        sha256((base.directory/name).read_bytes()).hexdigest())
        for name in (nt.PROBE,nt.ADMISSION,nt.JOURNAL))

def initialize():
    b=nt.initialize_probe(os.environ['GITHUB_RUN_ID'],os.environ['GITHUB_SHA'])
    with nt.storage() as base:
        path=base.directory/nt.ADMISSION
        fid=base.api.create_database(path,base.sid,base.volume)
        path.write_bytes(b'G4_HOSTED_SYNTHETIC_C_MARKER')
        c=nt.admission_pin(base,b,fid)
    with nt.bound_area(b,admission=c) as path:
        base=nt.bound_store(path);base.allocate(nt.JOURNAL)
        ident=base.verify(nt.JOURNAL)
        db=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,isolation_level=None)
        try:
            nt.settings(db,readonly=False)
            db.execute('BEGIN IMMEDIATE');nt.prepare_write(base,db,ident)
            db.execute('CREATE TABLE synthetic_prior(value INTEGER)')
            db.execute('INSERT INTO synthetic_prior VALUES(77)')
            base.verify(nt.JOURNAL,ident,rollback=True)
            db.commit();base.verify(nt.JOURNAL,ident)
        finally:db.close()
    return b,c

@contextmanager
def prior(b,c):
    with nt.bound_area(b,admission=c) as path:
        base=nt.bound_store(path);before=snapshot(base)
        def same():return snapshot(base)==before
        yield base,same
        check(same())

META={k:'a'*64 for k in n.KEYS}
def inspect(base,same):
    area=base.directory.parent/n.FIXTURE_AREA;path=area/n.NAME;api=base.api
    with api.hold(area,'DIRECTORY_ACL') as h,api.hold(path,'FILE_CHANGE') as fh:
        entry=nt._directory(api,h,base.sid,base.volume,private=True)
        refs=base.refs[:-1]+[(area,entry,{'private':True})]
        check(len({r[1][0] for r in refs})==len(refs) and nt.acl._effective_directory_access(area,base.sid) is True)
        sib=nt.Store(api,base.sid,area,refs,base.token,base.integrity);sib.runtime=base.runtime
        try:
            sib.check();fid=sib.file(path,'database')
            check(nt.fs.metadata(api.metadata(fh),directory=False,volume=base.volume)==fid and set(os.listdir(area))=={n.NAME})
            ident=(fid,tuple(r[1][0] for r in refs))
            db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None)
            try:
                nt.settings(db,readonly=True);check(nt._runtime(db)==base.runtime)
                db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
                rows,chain=n.audit(db,n.meta_bytes(META,ident))
                try:db.execute('DELETE FROM event')
                except sqlite3.OperationalError as e:check(e.sqlite_errorcode==sqlite3.SQLITE_READONLY)
                else:raise RuntimeError('WRITE_ACCEPTED')
            finally:db.close()
            check(sib.file(path,'database')==fid and same())
            return len(rows),chain,sha256(path.read_bytes()).hexdigest(),n.digest(ident)
        finally:sib.active=False
def worker(mode,b,c):
    with prior(b,c) as (base,same):
        trusted=[True]
        origin=SimpleNamespace(verify_original=same)
        def fence():return trusted[0] and same()
        journal=n.PilotJournal(base,origin,same,fence,META,fixture=True)
        try:
            journal.allocate()
            for i in range(10):
                phase,state=n.expected_step(i);packet=n.canonical({'synthetic':True,'ordinal':i+1})
                if mode=='fence':
                    trusted[0]=False
                    refused(lambda:journal.append(phase,state,sha256(packet).hexdigest(),packet))
                    check(journal.halted);break
                journal.append(phase,state,sha256(packet).hexdigest(),packet)
                if (mode=='claim' and i==4) or (mode=='settle' and i==5):
                    check(same());os._exit(0)
            if mode=='complete':check(journal.seq==10 and len(journal.summary())==64)
        finally:journal.close()
def main(mode):
    b,c=initialize()
    with prior(b,c) as (base,same):original=snapshot(base)
    if mode in ('claim','settle'):
        child=subprocess.run([sys.executable,'-I','-B',__file__,mode,b,c],capture_output=True,timeout=120)
        check(child.returncode==0)
    else:worker(mode,b,c)
    with prior(b,c) as (base,same):
        actual=inspect(base,same);check(actual[0]=={'complete':10,'claim':5,'settle':6,'fence':0}[mode] and snapshot(base)==original)
        dup=n.PilotJournal(base,SimpleNamespace(verify_original=same),same,same,META,fixture=True)
        try:
            try:dup.allocate()
            except nt.StoreStop as exc:check(nt.reason(exc)=='EXISTING_DIRECTORY')
            else:raise RuntimeError('DUPLICATE_ACCEPTED')
        finally:dup.close()
        check(inspect(base,same)==actual and not (base.directory.parent/n.AREA).exists())
    print('G4_PILOT_NTFS_FIXTURE_OK boundary='+mode+' events='+str(actual[0])+' original_unchanged=1 duplicate_denied=1 read_only=1 native_authority=0 actual_get_calls=0 provider_calls=0')
try:
    check(len(sys.argv) in (2,4) and sys.argv[1] in ('complete','claim','settle','fence'))
    if len(sys.argv)==4:
        check(sys.argv[1] in ('claim','settle'));worker(sys.argv[1],sys.argv[2],sys.argv[3]);sys.exit('CRASH_NOT_REACHED')
    main(sys.argv[1])
except nt.StoreStop as exc:sys.exit('G4_PILOT_NTFS_STOP '+nt.reason(exc))
except Exception:sys.exit('G4_PILOT_NTFS_FAIL_CLOSED')
