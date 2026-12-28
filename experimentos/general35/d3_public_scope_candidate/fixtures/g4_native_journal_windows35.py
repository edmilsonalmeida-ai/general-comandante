"""Disposable hosted Windows only: #126 G4 native journal seam.
No real identities, network, PostgreSQL, provider or operational allocation.
Synthetic process-loss and original-custody fence; not a native lease proof.
"""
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
from core import p2_windows_store35 as nt,d3_native_journal35 as n
from core import d3_public_scope35 as scope
from test_d3_public_scope35 import D3Review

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

def worker(mode,b,c):
    with prior(b,c) as (base,same):
        fixture=D3Review();fixture.setUp()
        trusted=[True]
        def fence():return trusted[0] and same()
        with n.hosted_fixture_storage(base,fence) as store:
            journal=n.NativeFixtureJournal.create(store,fixture.review)
            for role in scope.ASSIGNMENTS:
                q=fixture.request(role);proof=fixture.readback(q,role)
                if mode=='fence':
                    trusted[0]=False
                    refused(lambda:journal.claim(role,q,proof))
                    check(journal._halted and store.halted)
                    refused(lambda:journal.claim(role,q,proof))
                    break
                result=journal.claim(role,q,proof)
                check(result['dispatch_authorized'] is False)
                if mode=='claim':
                    check(same() and fixture.calls==0);os._exit(0)
                journal.settle_review(role)
                if mode=='settle':
                    check(same() and fixture.calls==0);os._exit(0)
            check(same());fixture.tearDown()

def main(mode):
    b,c=initialize()
    with prior(b,c) as (base,same):original=snapshot(base)
    if mode in ('claim','settle'):
        child=subprocess.run([sys.executable,'-I','-B',__file__,mode,b,c],
            capture_output=True,timeout=90)
        check(child.returncode==0)
    else:worker(mode,b,c)
    with prior(b,c) as (base,same):
        check(snapshot(base)==original)
        actual=n.inspect_hosted_fixture(base)
        expected={'complete':(7,7,0),'claim':(1,0,1),'settle':(1,1,0),'fence':(0,0,0)}[mode]
        check((actual['claimed'],actual['reviewed'],actual['pending'])==expected)
        check(actual['status']==('UNKNOWN_RECONCILE_ONLY' if mode=='claim' else 'SYNTHETIC_REVIEW_ONLY'))
        check(actual['dispatch_authorized'] is False and actual['native_host_fence_proven'] is False)
        path=base.directory.parent/n.FIXTURE_AREA/n.FILENAME
        db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None)
        try:
            db.execute('PRAGMA query_only=ON')
            try:db.execute('UPDATE control SET claimed=0')
            except sqlite3.OperationalError as exc:
                check(exc.sqlite_errorcode==sqlite3.SQLITE_READONLY)
            else:raise RuntimeError('G4_NTFS_READONLY_WRITE_ACCEPTED')
        finally:db.close()
        original_file=(base.file(path,'database'),sha256(path.read_bytes()).hexdigest())
        with n.hosted_fixture_storage(base,same) as duplicate:
            try:duplicate.allocate()
            except nt.StoreStop as exc:check(nt.reason(exc)=='EXISTING_DIRECTORY')
            else:raise RuntimeError('G4_NTFS_DUPLICATE_ACCEPTED')
        check(n.inspect_hosted_fixture(base)==actual)
        check((base.file(path,'database'),sha256(path.read_bytes()).hexdigest())==original_file)
        check(snapshot(base)==original)
        check(not (base.directory.parent/n.NATIVE_AREA).exists())
    print('G4_HOSTED_NTFS_FIXTURE_OK boundary='+mode+' claimed='+str(actual['claimed'])
          +' reviewed='+str(actual['reviewed'])+' pending='+str(actual['pending'])
          +' original_unchanged=1 duplicate_denied=1 read_only=1 native_authority=0 provider_calls=0')

try:
    check(len(sys.argv) in (2,4) and sys.argv[1] in ('complete','claim','settle','fence'))
    if len(sys.argv)==4:
        check(sys.argv[1] in ('claim','settle'));worker(sys.argv[1],sys.argv[2],sys.argv[3])
        sys.exit('G4_NTFS_CRASH_NOT_REACHED')
    main(sys.argv[1])
except nt.StoreStop as exc:
    sys.exit('G4_NTFS_STOP '+nt.reason(exc))
except Exception:
    sys.exit('G4_NTFS_FAIL_CLOSED')
