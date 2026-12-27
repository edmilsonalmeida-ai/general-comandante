"""Disposable GitHub-hosted Windows fixture only. Synthetic D1 and local
capture; no PostgreSQL, live identity, provider, or authenticated lease.
Tests actual NTFS/SQLite D2 storage and journal, not operational retention.
"""
import copy,json,os,sqlite3,subprocess,sys
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

if not (sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted"
        and os.environ.get("GITHUB_EVENT_NAME")=="pull_request"):
    sys.exit("D2_CI_ENVIRONMENT_ONLY")
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root),str(root/"tests")]
from core import p2_windows_store35 as nt,p2_journal35 as j,p2_delivery35 as p
from core import p2_retention_storage35 as s,p2_retention_journal35 as d,p2_retention35 as r
from core.ring9_runtime import ROLES,digest
from core.p2_solver35 import canonical,solve
from test_p2_delivery35 import cycle,baseline_fixture,cycle_fixture,param,observed
from test_p2_journal35 import JournalTests

def check(ok):
    if not ok:raise RuntimeError("D2_CI_INVARIANT")

def refused(fn):
    try:fn()
    except (PermissionError,sqlite3.OperationalError):return
    raise RuntimeError("D2_CI_UNEXPECTED_ACCEPT")

mode=sys.argv[1]
check(mode in ("complete","claim","settle","pending_read") and len(sys.argv) in (2,4))
case=JournalTests("test_complete_69_ordered_with_prospectively_issued_challenges")
case.c=cycle();case.before=baseline_fixture(case.c)
prior_pin=digest(sorted(case.before["receipts"],key=lambda x:x["receipt_id"]))
with patch.object(p,"BASE_RECEIPTS",prior_pin):
    after,_,_=cycle_fixture(case.c,case.before)
stamp=r.NOT_BEFORE+timedelta(minutes=1)

def d1_audit(path):
    db=j.connect(path,j.private(path),True)
    try:
        db.execute("PRAGMA query_only=ON")
        check(db.execute("PRAGMA query_only").fetchone()==(1,))
        refused(lambda:db.execute("UPDATE control SET state='STOP'"))
        a=j.audit(db)
        check(a[2]=="COMPLETE" and len(a[5])==69 and not a[6])
        return a
    finally:db.close()

@contextmanager
def scope(b,c):
    with patch.object(p,"BASE_RECEIPTS",prior_pin),j.windows_area(anchor=b,admission=c) as path:
        a=d1_audit(path)
        with patch.object(s,"B_ANCHOR",b),patch.object(s,"C_ADMISSION",c),patch.object(r,"D1_CHAIN",a[3]),patch.object(r,"D1_RECEIPTS",j.unpack(a[7])["receipt_set_digest"]),patch.object(d,"now",return_value=stamp):
            yield path,nt.bound_store(path)

@contextmanager
def reopen(base):
    # Independent read-only inspection. No production storage allocation,
    # no recovery or adoption of an existing journal as a writer.
    path=base.directory.parent/s.AREA
    with base.api.hold(path,"DIRECTORY_ACL") as h:
        entry=nt._directory(base.api,h,base.sid,base.volume,private=True)
        refs=base.refs[:-1]+[(path,entry,{"private":True})]
        check(len({x[1][0] for x in refs})==len(refs) and entry[0]!=base.refs[-1][1][0])
        sibling=nt.Store(base.api,base.sid,path,refs,base.token,base.integrity)
        try:
            sibling.check();check(set(os.listdir(path))=={s.FILENAME})
            fid=sibling.file(path/s.FILENAME,"database")
            ident=(fid,tuple(x[1][0] for x in refs))
            db=sqlite3.connect((path/s.FILENAME).as_uri()+"?mode=ro",uri=True,isolation_level=None,timeout=5)
            try:
                nt.settings(db,readonly=True);db.execute("PRAGMA query_only=ON")
                check(nt._runtime(db)==base.runtime and db.execute("PRAGMA quick_check").fetchall()==[("ok",)])
                refused(lambda:db.execute("UPDATE control SET state='STOP'"))
                a=d.audit(db);check(j.pack(a[0]["identity"])==j.pack(ident))
                yield a
                sibling.check();check(sibling.file(path/s.FILENAME,"database")==fid)
            finally:db.close()
        finally:sibling.active=False

def make(b,c):
    with scope(b,c) as (path,base),s.retention_storage(base,lambda:True) as store:
        pin=sha256(path.read_bytes()).hexdigest()
        log=d.Ledger.create(store,path,after,lambda:True)
        extra=copy.deepcopy(after);seq=0
        def operation(role,action,args,attempt=None,settle=True):
            nonlocal seq
            seq+=1;cycle2=log.cycle
            q=param(cycle2,role,action,args,stamp,10000+seq)
            data=(cycle2.sessions[role] if action in ("open","close") else
                  [[case.c.memory()["key"],1,{"ref":p.LESSON_REF}]] if action=="read_memory"
                  else {"key":args["key"],"version":1})
            result=observed(cycle2,role,q,data,stamp,50000+seq)
            n=log._claim(q,role,attempt)
            if settle:log._settle(n,{"parameter":q,"result":result})
            extra["receipts"].append(result["receipt"])
            if action=="close":extra["sessions"].append({"session_id":cycle2.sessions[role],"agent_id":cycle2.ring.member(role),"closed":True})
            if action=="put_memory":extra["memories"].append({"agent_id":cycle2.ring.member(role),"key":args["key"],"version":1,"ref":args["value"]})
        if mode!="complete":
            operation("general","open",{},settle=mode in ("settle","pending_read"))
            if mode=="pending_read":
                operation("general","read_memory",{},settle=False)
            # Terminate after actual committed admission/settlement and closed SQLite.
            os._exit(0)
        for role in ROLES:
            operation(role,"open",{});operation(role,"read_memory",{})
            source,ch=log.recover_and_issue(role)
            ans=canonical(solve(ch,json.loads(source)))
            args=p.answer_args(log.cycle,role,ch,sha256(ans).hexdigest())
            operation(role,"put_memory",args,(ch,ans));operation(role,"close",{})
        summary=log.finish(extra);check(summary["receipts"]==36 and summary["retention_assessments"]==9)
        check(sha256(path.read_bytes()).hexdigest()==pin and d1_audit(path)[2]=="COMPLETE")

def main():
    b=nt.initialize_probe(os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    # Synthetic C-shaped marker: real protected CREATE_NEW and binding only.
    # Explicitly NOT a PostgreSQL C lease result or authentic C receipt.
    with nt.storage() as base:
        marker=base.directory/nt.ADMISSION
        fid=base.api.create_database(marker,base.sid,base.volume)
        marker.write_bytes(b"D2_HOSTED_SYNTHETIC_C_MARKER")
        c=nt.admission_pin(base,b,fid)
    with patch.object(p,"BASE_RECEIPTS",prior_pin),j.windows_area(anchor=b,admission=c) as path:
        case.path=path
        case.test_complete_69_ordered_with_prospectively_issued_challenges()
        check(d1_audit(path)[2]=="COMPLETE")
        prior=sha256(path.read_bytes()).hexdigest()
    if mode=="complete":make(b,c)
    else:
        result=subprocess.run([sys.executable,"-I","-B","-S",__file__,mode,b,c],timeout=600)
        check(result.returncode==0)
    if mode=="pending_read":
        from core import p2_retention_inspect35 as inspector
        with scope(b,c) as (path,base):
            audited=d1_audit(path)
            chain=audited[3]
            receipts=j.unpack(audited[7])["receipt_set_digest"]
            second=base.directory.parent/s.AREA/s.FILENAME
            pin=sha256(second.read_bytes()).hexdigest()
            check(sha256(path.read_bytes()).hexdigest()==prior)
        with (patch.object(p,"BASE_RECEIPTS",prior_pin),patch.object(s,"B_ANCHOR",b),
              patch.object(s,"C_ADMISSION",c),patch.object(r,"D1_CHAIN",chain),
              patch.object(r,"D1_RECEIPTS",receipts),patch.object(inspector,"datetime") as clock):
            clock.now.return_value=stamp
            with inspector._private_snapshot() as (report,cycle2,original):
                check(report["pending"] and report["claims"]==2 and report["settled"]==1)
                check(report["issued"]==0 and report["last_settled"]=="open")
                check(report["journal_sha256"]==pin and report["file_identity_sha256"]==sha256(j.pack(original[0]["identity"])).hexdigest())
                check(original[5][1][1] is None and d.plan(cycle2)==original[0]["plan"])
            with inspector.inspect_scope() as public:
                check(public==report and not public["pg_readback_verified"] and not public["recovery_authorized"])
        with scope(b,c) as (path,base):
            check(sha256(path.read_bytes()).hexdigest()==prior and sha256(second.read_bytes()).hexdigest()==pin)
        print("D2_HOSTED_NTFS_SYNTHETIC_OK boundary=pending_read d1_unchanged=1 d2_unchanged=1 read_only=1")
        return
    with scope(b,c) as (path,base):
        check(sha256(path.read_bytes()).hexdigest()==prior)
        with reopen(base) as a:
            check(a[2]==("COMPLETE" if mode=="complete" else "ACTIVE"))
            check(len(a[5])==(36 if mode=="complete" else 1))
            check(len(a[4])==(9 if mode=="complete" else 0) and a[6] is (mode=="claim"))
            readback=a
        with s.retention_storage(base,lambda:True) as storage:
            try:d.Ledger.create(storage,path,after,lambda:True)
            except nt.StoreStop as exc:check(nt.reason(exc)=="EXISTING_DIRECTORY")
            else:raise RuntimeError("D2_CI_DUPLICATE_ACCEPT")
        with reopen(base) as a:check(a==readback)
        check(sha256(path.read_bytes()).hexdigest()==prior and d1_audit(path)[2]=="COMPLETE")
    print("D2_HOSTED_NTFS_SYNTHETIC_OK boundary="+mode+" d1_unchanged=1 duplicate_denied=1 read_only=1")

try:
    if len(sys.argv)==4:
        make(sys.argv[2],sys.argv[3])
        sys.exit("D2_CI_CRASH_NOT_REACHED")
    main()
except Exception:
    sys.exit("D2_CI_FAIL_CLOSED")
