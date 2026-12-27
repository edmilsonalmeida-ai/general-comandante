"""New disposable-hosted NTFS carry fixture. No production identities,
credentials, network, PG, or actual broker calls. Three crash boundaries.
"""
import copy,json,os,sqlite3,subprocess,sys
from contextlib import contextmanager,ExitStack
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
if not (sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
        and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_EVENT_NAME')=='pull_request'):
    sys.exit('CARRY_CI_ENVIRONMENT_ONLY')
root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root),str(root/'tests')]
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_windows_store35 as nt,p2_journal35 as j,p2_delivery35 as p
from core import p2_retention_storage35 as s,p2_retention_journal35 as d,p2_retention35 as r
from core import p2_retention_carry_storage35 as new,p2_retention_carry_journal35 as carry,p2_retention_reconcile35 as x,p2_retention_carry_host35 as host
from core.ring9_runtime import ROLES,digest
from core.colony_postgres_broker import canonical as bc
from core.p2_solver35 import canonical,solve
from test_p2_delivery35 import cycle,baseline_fixture,cycle_fixture,param,observed
from test_p2_journal35 import JournalTests

def check(ok):
    if not ok:raise RuntimeError('CARRY_CI_INVARIANT')
def refused(fn):
    try:fn()
    except (PermissionError,sqlite3.OperationalError):return
    raise RuntimeError('CARRY_CI_UNEXPECTED_ACCEPT')

mode=sys.argv[1];check(mode in ('complete','claim','settle') and len(sys.argv) in (2,4))
# Existing fixture D1 is assigned real local filesystem in parent.
case=JournalTests('test_complete_69_ordered_with_prospectively_issued_challenges')
case.c=cycle();case.before=baseline_fixture(case.c)
prior_pin=digest(sorted(case.before['receipts'],key=lambda x:x['receipt_id']))
with patch.object(p,'BASE_RECEIPTS',prior_pin):after,_,_=cycle_fixture(case.c,case.before)
stamp=r.NOT_BEFORE+timedelta(minutes=1)

def d1_audit(path):
    db=j.connect(path,j.private(path),True)
    try:
        db.execute('PRAGMA query_only=ON');a=j.audit(db)
        check(a[2]=='COMPLETE' and len(a[5])==69 and not a[6]);return a
    finally:db.close()
@contextmanager
def scope(b,c):
    with patch.object(p,'BASE_RECEIPTS',prior_pin),j.windows_area(anchor=b,admission=c) as path:
        a=d1_audit(path)
        with patch.object(s,'B_ANCHOR',b),patch.object(s,'C_ADMISSION',c),patch.object(r,'D1_CHAIN',a[3]),patch.object(r,'D1_RECEIPTS',j.unpack(a[7])['receipt_set_digest']),patch.object(d,'now',return_value=stamp):
            yield path,nt.bound_store(path),a
@contextmanager
def reopen(base,area,file):
    path=base.directory.parent/area
    with base.api.hold(path,'DIRECTORY_ACL') as h:
        entry=nt._directory(base.api,h,base.sid,base.volume,private=True)
        refs=base.refs[:-1]+[(path,entry,{'private':True})]
        sibling=nt.Store(base.api,base.sid,path,refs,base.token,base.integrity)
        try:
            sibling.check();check(set(os.listdir(path))=={file})
            fid=sibling.file(path/file,'database');ident=(fid,tuple(q[1][0] for q in refs))
            db=sqlite3.connect((path/file).as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
            try:
                nt.settings(db,readonly=True);db.execute('PRAGMA query_only=ON')
                check(nt._runtime(db)==base.runtime and db.execute('PRAGMA quick_check').fetchall()==[('ok',)])
                refused(lambda:db.execute("UPDATE control SET state='STOP'"))
                a=d.audit(db);check(j.pack(a[0]['identity'])==j.pack(ident))
                yield a,ident,path/file
                sibling.check();check(sibling.file(path/file,'database')==fid)
            finally:db.close()
        finally:sibling.active=False

def old_partial(b,c):
    with scope(b,c) as (path,base,a),s.retention_storage(base,lambda:True) as store:
        log=d.Ledger.create(store,path,after,lambda:True);cy=log.cycle;role=ROLES[0]
        q=param(cy,role,'open',{},stamp,10001);res=observed(cy,role,q,cy.sessions[role],stamp,50001)
        n=log._claim(q,role,None);log._settle(n,{'parameter':q,'result':res})
        q=param(cy,role,'read_memory',{},stamp,10002);log._claim(q,role,None)
        # The actual original D2 native file is intentionally retained pending.
        with store.connection(log.ident,readonly=True) as db:
            a=d.audit(db);check(len(a[5])==2 and a[6] and not a[4])

def carry_run(b,c):
    # Re-pin exclusively within this disposable fixture, then exercise the EXACT
    # production physical original-scope adapter across the new NTFS store.
    with scope(b,c) as (path,base,a),reopen(base,s.AREA,s.FILENAME) as (orig,orig_ident,orig_file):
        old_hash=sha256(orig_file.read_bytes()).hexdigest()
        orig_id=sha256(j.pack(orig_ident)).hexdigest();orig_chain=orig[3]
        d1chain=a[3];d1receipts=j.unpack(a[7])['receipt_set_digest']
    with patch.object(p,'BASE_RECEIPTS',prior_pin),patch.object(s,'B_ANCHOR',b),patch.object(s,'C_ADMISSION',c),patch.object(r,'D1_CHAIN',d1chain),patch.object(r,'D1_RECEIPTS',d1receipts),patch.object(d,'now',return_value=stamp),patch.object(x,'D2_CHAIN',orig_chain),patch.object(x,'D2_FILE',old_hash),patch.object(x,'D2_ID',orig_id),host.original_scope() as origin:
        path,base,a,orig=origin.d1_path,origin.base,origin.d1_audit,origin.d2_audit
        verify_original=origin.verify_original
        prior=r._recover(a,orig[0]['before'],chain=r.D1_CHAIN,receipt_set=r.D1_RECEIPTS,observed_at=stamp)
        plan=orig[0]['plan'];cy=r.Retention(prior,plan['nonce'],plan['sessions']);role=ROLES[0]
        op,ores=orig[5][0];claim,_=orig[5][1];q=claim['parameter']
        legacy=[['old-a',1,{'ref':'opaque-A'}],['old-b',1,{'ref':'opaque-B'}]]
        read=observed(cy,role,q,[[cy.prior.cycle.memory()['key'],1,{'ref':p.LESSON_REF}],*legacy],stamp,50002)
        pg=copy.deepcopy(cy.prior.baseline)
        pg['receipts'] += [ores['receipt'],read['receipt']]
        pg['sessions'].append({'session_id':cy.sessions[role],'agent_id':cy.ring.member(role),'closed':False})
        opaque={k:frozenset() for k in ROLES};opaque[role]=frozenset(x.legacy_pin(z) for z in legacy)
        with new.recovery_storage(base,lambda:True,verify_original) as store:
            key=Ed25519PrivateKey.generate();challenge=carry.possession_challenge(cy,pg,read,opaque,'b'*64)
            proof={'challenge':challenge,'signature':key.sign(bc(challenge)).hex()}
            log=carry.CarryLedger.create(store,cy,orig,pg,read,q['nonce'],opaque,lambda:True,verify_original,path,challenge,proof,key.public_key().public_bytes_raw().hex())
            seq=0
            for role in ROLES:
                ops=('put_memory','close') if role==ROLES[0] else ('open','read_memory','put_memory','close')
                for action in ops:
                    seq+=1;args={};attempt=None
                    if action=='put_memory':
                        source,ch=log.recover_and_issue(role);ans=canonical(solve(ch,json.loads(source)))
                        args=p.answer_args(cy,role,ch,sha256(ans).hexdigest());attempt=(ch,ans)
                    q=param(cy,role,action,args,stamp,20000+seq)
                    data=(cy.sessions[role] if action in ('open','close') else
                          [[cy.prior.cycle.memory()['key'],1,{'ref':p.LESSON_REF}]] if action=='read_memory' else {'key':args['key'],'version':1})
                    res=observed(cy,role,q,data,stamp,90000+seq)
                    n=log._claim(q,role,attempt)
                    if mode=='claim':verify_original();os._exit(0)
                    log._settle(n,{'parameter':q,'result':res})
                    if mode=='settle':verify_original();os._exit(0)
                    pg['receipts'].append(res['receipt'])
                    if action=='open':pg['sessions'].append({'session_id':cy.sessions[role],'agent_id':cy.ring.member(role),'closed':False})
                    elif action=='close':next(k for k in pg['sessions'] if k['session_id']==cy.sessions[role])['closed']=True
                    elif action=='put_memory':pg['memories'].append({'agent_id':cy.ring.member(role),'key':args['key'],'version':1,'ref':args['value']})
            check(seq==34);summary=log.finish(pg);check(summary['carried_receipts']==2 and summary['newly_executed_receipts']==34)
            verify_original()
def main():
    b=nt.initialize_probe(os.environ['GITHUB_RUN_ID'],os.environ['GITHUB_SHA'])
    with nt.storage() as base:
        marker=base.directory/nt.ADMISSION;fid=base.api.create_database(marker,base.sid,base.volume)
        marker.write_bytes(b'CARRY_HOSTED_SYNTHETIC_C_MARKER');c=nt.admission_pin(base,b,fid)
    with patch.object(p,'BASE_RECEIPTS',prior_pin),j.windows_area(anchor=b,admission=c) as path:
        case.path=path;case.test_complete_69_ordered_with_prospectively_issued_challenges();d1=d1_audit(path);prior_hash=sha256(path.read_bytes()).hexdigest()
    old_partial(b,c)
    with scope(b,c) as (path,base,a),reopen(base,s.AREA,s.FILENAME) as (orig,oid,op):
        orig_hash=sha256(op.read_bytes()).hexdigest();check(orig[6] and len(orig[5])==2)
    # Spawn distinct process for crash boundaries.
    if mode=='complete':carry_run(b,c)
    else:
        proc=subprocess.run([sys.executable,'-I','-B',__file__,mode,b,c],timeout=600);check(proc.returncode==0)
    with scope(b,c) as (path,base,a),reopen(base,s.AREA,s.FILENAME) as (orig,oid,op),reopen(base,new.AREA,new.FILENAME) as (out,nid,np):
        check(sha256(path.read_bytes()).hexdigest()==prior_hash and sha256(op.read_bytes()).hexdigest()==orig_hash)
        check(orig[6] and len(orig[5])==2 and out[2]==('COMPLETE' if mode=='complete' else 'ACTIVE'))
        check(len(out[5])==(36 if mode=='complete' else 3) and out[6] is (mode=='claim'))
        check(len(out[4])==(9 if mode=='complete' else 1))
        check(sum(result is not None for _,result in out[5])=={'complete':36,'claim':2,'settle':3}[mode])
        saved_hash=sha256(np.read_bytes()).hexdigest()
        with new.recovery_storage(base,lambda:True,lambda:True) as again:
            try:again.allocate()
            except nt.StoreStop as exc:check(nt.reason(exc)=='EXISTING_DIRECTORY')
            else:raise RuntimeError('CARRY_CI_DUPLICATE_ACCEPTED')
        with reopen(base,new.AREA,new.FILENAME) as (out_again,nid_again,np_again):
            check(out_again==out and nid_again==nid and sha256(np_again.read_bytes()).hexdigest()==saved_hash)
        check(sha256(path.read_bytes()).hexdigest()==prior_hash and sha256(op.read_bytes()).hexdigest()==orig_hash)
    print('D2_CARRY_HOSTED_NTFS_SYNTHETIC_OK boundary='+mode+' original_unchanged=1 duplicate_denied=1 read_only=1')
try:
    if len(sys.argv)==4:carry_run(sys.argv[2],sys.argv[3]);sys.exit('CARRY_CI_CRASH_NOT_REACHED')
    main()
except Exception:sys.exit('CARRY_CI_FAIL_CLOSED')
