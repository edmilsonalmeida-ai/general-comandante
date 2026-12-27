"""Inactive D3 native NTFS storage adapter and synthetic journal integration.

Production allocation is deliberately disabled: native owner/run/session/nonce
authority and PG incremental admission are not installed. A synthetic Review
can only exercise the distinct hosted-fixture area, never the future D3 area.
No dispatch, new grants, ACL edits to existing objects, or data/identity changes.
"""
from contextlib import contextmanager,ExitStack
from hashlib import sha256
from secrets import token_hex
import os,sqlite3,sys
from core import p2_windows_store35 as nt,p2_d3_carry_anchor35 as anchor
from core import d3_public_review_journal35 as j,d3_public_scope35 as scope
from core.ring9_runtime import require
from core.colony_postgres_broker import canonical

NATIVE_AREA='GENERAL-P2-35-D3-PUBLIC-REVIEW'
FIXTURE_AREA='GENERAL-P2-35-D3-REVIEW-FIXTURE'
FILENAME=j.FILENAME
CARRY_FILE_PIN='f99b8d86601d9f146268b3aa59ac6f141ee273ac73892ca6c3cc205b0bc71e73'
CARRY_ID_PIN='631fcfe0768e5e0299cd3e214ec73a390503c722acc4dc049e3d51a06ad31205'

def fixed_anchor(value):
    """Verify the prospective native pin only. Not a grant, not authority."""
    expected={'status':'D3_CARRY_ANCHOR_READONLY','source_d2_run':anchor.D2_RUN,
              'prospective_carry_file_sha256':CARRY_FILE_PIN,
              'prospective_carry_identity_sha256':CARRY_ID_PIN,
              'snapshot_sha256':anchor.CURRENT_PIN,'snapshot_receipts_sha256':anchor.CURRENT_RECEIPTS,
              'd2_chain_sha256':anchor.D2_CHAIN,'d2_receipt_set_sha256':anchor.D2_RECEIPTS,
              'd2_carried_receipt_set_sha256':anchor.D2_CARRIED,
              **anchor.COUNTS,'historical':77,'carry_anchor_is_prospective':True,
              'dispatch_authorized':False,'native_owner_approval_proven':False,
              'native_actor_sessions_proven':False,'protected_host_attestation_proven':False,
              'writes':0,'provider_calls':0}
    # Accept internal exact receipt only, not additive outer claims/artifacts.
    require(type(value) is dict and set(value)==set(expected)
            and all(type(value[k]) is type(v) and value[k]==v for k,v in expected.items()))
    return True

@contextmanager
def native_storage(connection,broker,*,lease):
    """Actual host would have to add independently reviewed native admission.
    No allocation, no bypass: never use synthetic owner/session fixture authority.
    Not an executable workflow. Do not re-run the earlier native preflight merely
    to observe this known dependency.
    """
    # Do not repeat the previously successful read-only preflight just to
    # observe this known missing authority. A future protected entrypoint must
    # independently check fixed_anchor and exact physical pins/lease before
    # allocation; no live path exists yet.
    raise PermissionError('D3_NATIVE_AUTHORITY_NOT_INSTALLED')
    yield  # pragma: no cover -- context-manager shape, no live route

def _hosted_fixture():
    return (sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
            and os.environ.get('RUNNER_NAME')!='GENERAL-LAB-WINDOWS'
            and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
            and os.environ.get('GITHUB_EVENT_NAME')=='pull_request')

class FixtureStorage:
    """Fixed disposable NTFS sibling. Does not accept a live area parameter.

    Reuses previous native Store creation/ACL/runtime checks. Hosted fixture
    status is not a production trust root; no live workflow imports this class.
    """
    def __init__(self,base,verify_original):
        require(_hosted_fixture() and type(base) is nt.Store and base.active
                and base.directory.name==nt.AREA and base.retained is not None
                and callable(verify_original) and base.retained_names()=={nt.ADMISSION})
        self.base=base;self.original=verify_original;self.pid=os.getpid()
        self.directory=base.directory.parent/FIXTURE_AREA;self.api=base.api
        require(self.directory.name!=NATIVE_AREA and len(str(self.directory/(FILENAME+'-journal')))<248)
        self.id1=base.verify(nt.JOURNAL);self.stack=ExitStack()
        self.active=True;self.halted=False;self.created=False;self.sibling=None;self.identity=None
        self._guard()
    def _guard(self):
        require(_hosted_fixture() and self.active and not self.halted and os.getpid()==self.pid
                and self.base.active and self.original() is True
                and self.base.verify(nt.JOURNAL,self.id1)==self.id1
                and self.base.retained_names()=={nt.ADMISSION})
    def close(self):
        self.active=False
        if self.sibling is not None:self.sibling.active=False
        self.stack.close()
    def allocate(self):
        try:
            self._guard();require(not self.created and self.sibling is None);self.created=True
            self.api.create_directory(self.directory,self.base.sid)
            h=self.stack.enter_context(self.api.hold(self.directory,'DIRECTORY_ACL'))
            entry=nt._directory(self.api,h,self.base.sid,self.base.volume,private=True)
            refs=self.base.refs[:-1]+[(self.directory,entry,{'private':True})]
            require(len({v[1][0] for v in refs})==len(refs) and entry[0]!=self.base.refs[-1][1][0]
                    and nt.acl._effective_directory_access(self.directory,self.base.sid) is True)
            self.sibling=nt.Store(self.api,self.base.sid,self.directory,refs,self.base.token,self.base.integrity)
            self.sibling.runtime=self.base.runtime;self.sibling.check();self._guard()
            require(not set(os.listdir(self.directory)))
            for suffix in ('','-journal','-wal','-shm'):
                self.api.absent(self.directory/(FILENAME+suffix),'TARGET_PRESENT')
            fid=self.api.create_database(self.directory/FILENAME,self.base.sid,self.base.volume)
            self.identity=(fid,tuple(v[1][0] for v in refs));self.verify(self.identity)
            return self.identity
        except BaseException:self.halted=True;raise
    def verify(self,ident,*,rollback=False):
        self._guard();require(self.created and self.sibling is not None and ident==self.identity and type(rollback) is bool)
        self.sibling.check();expected={FILENAME}
        if rollback:expected.add(FILENAME+'-journal')
        require(set(os.listdir(self.directory))==expected)
        fid=self.sibling.file(self.directory/FILENAME,'database')
        require(ident==(fid,tuple(v[1][0] for v in self.sibling.refs)))
        if rollback:require(self.sibling.file(self.directory/(FILENAME+'-journal'),'rollback')!=fid)
        self._guard();return ident
    @contextmanager
    def connection(self,ident,*,readonly):
        require(type(readonly) is bool);self.verify(ident)
        db=sqlite3.connect((self.directory/FILENAME).as_uri()+('?mode=ro' if readonly else '?mode=rw'),
                           uri=True,isolation_level=None,timeout=5)
        try:
            self.verify(ident);nt.settings(db,readonly=readonly)
            require(nt._runtime(db)==self.base.runtime)
            if readonly:
                db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA query_only').fetchone()==(1,))
            yield db
        finally:db.close()
    def prepare_write(self,db,ident):
        self._guard();require(db.in_transaction and nt._runtime(db)==self.base.runtime)
        db.execute('PRAGMA user_version=39');self.verify(ident,rollback=True)

@contextmanager
def hosted_fixture_storage(base,verify_original):
    store=FixtureStorage(base,verify_original)
    try:yield store
    finally:store.close()

class NativeFixtureJournal(j.ReviewJournal):
    """Same prospective synthetic claim/settle methods, native storage seam.

    No actual D3 authorization. Only FixtureStorage type and synthetic Review.
    """
    def __init__(self,store,ident,review,token):
        super().__init__(store.directory/FILENAME,ident,review,token);self.store=store
    @classmethod
    def create(cls,store,review):
        require(_hosted_fixture() and type(store) is FixtureStorage and type(review) is scope.Review)
        review._verify_plan();require(all(review.state(role)=='UNREVIEWED' for role in scope.ASSIGNMENTS))
        token=token_hex(32);fence=j.sha(token.encode());a=review._anchor;p=review._plan
        try:
            ident=store.allocate()
            meta={'domain':j.DOMAIN,'plan':p.body,'plan_id':p.id,'identity':ident,'owner_pid':os.getpid(),
                  'anchor':{'owner_public_sha256':j.sha(a.owner_public),'readback_public_sha256':j.sha(a.readback_public),
                            'evidence_sha256':a.evidence_sha,'code_pin':a.code_pin},'fixture_only':True}
            raw=canonical(meta);mpin=j.sha(raw)
            with store.connection(ident,readonly=False) as db:
                try:
                    db.execute('BEGIN IMMEDIATE');store.prepare_write(db,ident)
                    for statement in j.SCHEMA.split(';'):
                        if statement.strip():db.execute(statement)
                    db.execute('INSERT INTO control VALUES(1,?,?,?,?,0)',
                               (raw,mpin,fence,scope.hash_obj([j.DOMAIN,mpin,fence])))
                    j.audit(db,ident);store.verify(ident,rollback=True);db.commit();store.verify(ident)
                except BaseException:
                    try:db.rollback()
                    except BaseException:pass
                    raise
            return cls(store,ident,review,token)
        except BaseException:store.halted=True;raise
    @contextmanager
    def _tx(self):
        db=None
        try:
            require(os.getpid()==self._pid and not self._halted)
            with self.store.connection(self._ident,readonly=False) as db:
                try:
                    db.execute('BEGIN IMMEDIATE');data=j.audit(db,self._ident);meta,fence,_,_,_=data
                    require(meta['owner_pid']==os.getpid() and fence==j.sha(self._token.encode())
                            and meta['plan_id']==self._review._plan.id
                            and canonical(meta['plan'])==canonical(self._review._plan.body))
                    self.store.prepare_write(db,self._ident)
                    yield db,data
                    j.audit(db,self._ident);self.store.verify(self._ident,rollback=True)
                    db.commit();self.store.verify(self._ident)
                except BaseException:
                    try:db.rollback()
                    except BaseException:pass
                    raise
        except BaseException:self._halted=True;self.store.halted=True;raise

def inspect_hosted_fixture(base):
    """Read-only independent reopening of the fixture, never recovery/writes."""
    require(_hosted_fixture() and type(base) is nt.Store and base.active
            and base.retained_names()=={nt.ADMISSION});base.verify(nt.JOURNAL)
    area=base.directory.parent/FIXTURE_AREA;path=area/FILENAME
    with base.api.hold(area,'DIRECTORY_ACL') as h,base.api.hold(path,'FILE_CHANGE') as fh:
        entry=nt._directory(base.api,h,base.sid,base.volume,private=True)
        refs=base.refs[:-1]+[(area,entry,{'private':True})]
        require(len({v[1][0] for v in refs})==len(refs) and
                nt.acl._effective_directory_access(area,base.sid) is True)
        sibling=nt.Store(base.api,base.sid,area,refs,base.token,base.integrity)
        try:
            def identity():
                sibling.check();require(set(os.listdir(area))=={FILENAME})
                fid=sibling.file(path,'database')
                require(nt.fs.metadata(base.api.metadata(fh),directory=False,volume=base.volume)==fid)
                return fid,tuple(v[1][0] for v in refs)
            ident=identity();db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
            try:
                nt.settings(db,readonly=True);require(nt._runtime(db)==base.runtime)
                db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA query_only').fetchone()==(1,))
                db.execute('BEGIN');_,_,chain,rows,states=j.audit(db,ident)
                require(identity()==ident)
                pending=sum(s=='PENDING' for _,s,_ in rows);unknown=sum(s=='UNKNOWN_RECONCILE_ONLY' for _,s,_ in rows)
                return {'status':'UNKNOWN_RECONCILE_ONLY' if pending or unknown else 'SYNTHETIC_REVIEW_ONLY',
                        'claimed':len(rows),'reviewed':sum(s=='REVIEWED_NO_DISPATCH' for _,s,_ in rows),
                        'pending':pending,'unknown':unknown,'chain':chain,'state_set_digest':states,
                        'dispatch_authorized':False,'native_owner_approval_proven':False,'native_host_fence_proven':False}
            finally:db.close()
        finally:sibling.active=False
