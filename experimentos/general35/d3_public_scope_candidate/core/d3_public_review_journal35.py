"""Inactive GENERAL #35 D3 fixture-only durable review journal.

POSIX disposable scratch only; native NTFS, provider dispatch, real owner
authority, host lease and cross-host/anti-rollback are NOT established.
No execution route or reopened writer. A committed pending claim is forever
unknown after owner-process loss; expiry never clears it. Hash chain is local
corruption detection, not a signature against a hostile owner/admin.
"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
import json,os,re,sqlite3,stat,threading
from core import d3_public_scope35 as scope
from core.p2_journal35 import ancestors
from core.colony_postgres_broker import canonical

FILENAME='d3-public-review.sqlite'
DOMAIN='general35-d3-fixture-journal-v1'
SCHEMA="""
CREATE TABLE control(slot INTEGER PRIMARY KEY CHECK(slot=1), meta BLOB NOT NULL,
  meta_hash TEXT NOT NULL, fence_hash TEXT NOT NULL, chain TEXT NOT NULL,
  claimed INTEGER NOT NULL CHECK(claimed BETWEEN 0 AND 7));
CREATE TABLE claims(ordinal INTEGER PRIMARY KEY CHECK(ordinal BETWEEN 0 AND 6),
 role TEXT NOT NULL UNIQUE, actor TEXT NOT NULL UNIQUE, session TEXT NOT NULL UNIQUE,
 task_nonce TEXT NOT NULL UNIQUE, request_nonce TEXT NOT NULL UNIQUE, request_hash TEXT NOT NULL UNIQUE,
 raw BLOB NOT NULL, claim_hash TEXT NOT NULL UNIQUE,
 state TEXT NOT NULL CHECK(state IN ('PENDING','REVIEWED_NO_DISPATCH','UNKNOWN_RECONCILE_ONLY')),
 settlement_hash TEXT);
"""
def require(ok):
    if not ok:raise PermissionError('D3_FIXTURE_JOURNAL_REFUSED')

def sha(raw):return sha256(raw).hexdigest()
def pin(x):return scope.pin(x)
def unpack(raw):
    require(type(raw) is bytes and canonical(json.loads(raw))==raw);return json.loads(raw)

def private(path,expected=None):
    require(os.name=='posix')
    path=Path(path).absolute();require(path.name==FILENAME)
    chain=ancestors(path.parent)
    row=path.lstat()
    require(stat.S_ISREG(row.st_mode) and row.st_uid==os.geteuid()
            and row.st_nlink==1 and stat.S_IMODE(row.st_mode)==0o600)
    ident=((row.st_dev,row.st_ino),chain)
    require(expected is None or expected==ident)
    seen={ident[0]}
    for ending in ('-journal','-wal','-shm'):
        other=path.with_name(path.name+ending)
        try:r=other.lstat()
        except FileNotFoundError:continue
        require(ending=='-journal' and stat.S_ISREG(r.st_mode) and r.st_uid==os.geteuid()
                and r.st_nlink==1 and stat.S_IMODE(r.st_mode)==0o600
                and (r.st_dev,r.st_ino) not in seen)
        seen.add((r.st_dev,r.st_ino))
    require(ancestors(path.parent)==chain)
    return ident

def allocate(path):
    require(os.name=='posix')
    path=Path(path).absolute();require(path.name==FILENAME)
    chain=ancestors(path.parent)
    pfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        row=os.fstat(pfd)
        require((row.st_dev,row.st_ino,row.st_uid,stat.S_IMODE(row.st_mode))==chain[-1][1:])
        for ending in ('-journal','-wal','-shm'):
            try:os.stat(path.name+ending,dir_fd=pfd,follow_symlinks=False)
            except FileNotFoundError:continue
            raise PermissionError('D3_FIXTURE_JOURNAL_REFUSED')
        fd=os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=pfd)
        try:
            row=os.fstat(fd);expected=((row.st_dev,row.st_ino),chain);os.fsync(fd)
        finally:os.close(fd)
        os.fsync(pfd)
    finally:os.close(pfd)
    return private(path,expected)

def connect(path,ident,read_only=False):
    private(path,ident)
    db=sqlite3.connect(Path(path).absolute().as_uri()+('?mode=ro' if read_only else '?mode=rw'),
                       uri=True,timeout=5,isolation_level=None)
    try:
        private(path,ident)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA busy_timeout=5000')
        db.execute('PRAGMA temp_store=MEMORY')
        require(db.execute('PRAGMA journal_mode').fetchone()==('delete',))
        if read_only:db.execute('PRAGMA query_only=ON')
        else:db.execute('PRAGMA synchronous=FULL')
        return db
    except BaseException:
        db.close();raise

def schema_check(db):
    # Exact SQLite CREATE TABLE source pins include constraints and column order.
    statements=[x.strip() for x in SCHEMA.split(';') if x.strip()]
    expected={'control':statements[0],'claims':statements[1]}
    tables=db.execute("SELECT name,tbl_name,sql FROM sqlite_master WHERE type='table'").fetchall()
    require(len(tables)==2 and all(name==table and expected.get(name)==sql for name,table,sql in tables))
    indexes=db.execute("SELECT name,tbl_name,sql FROM sqlite_master WHERE type='index'").fetchall()
    require(len(indexes)==7 and all(table=='claims' and sql is None and
            name in {'sqlite_autoindex_claims_'+str(i) for i in range(1,8)} for name,table,sql in indexes))
    require(not db.execute("SELECT name FROM sqlite_master WHERE type NOT IN ('table','index')").fetchall())
    require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)])

def state_digest(mpin,fence,chain,ordered):
    # Read-only unkeyed set digest: no signature, no anti-rollback assertion.
    return scope.hash_obj([DOMAIN,'ordered-state-set-v1',mpin,fence,chain,ordered])

def audit(db,ident):
    """Independent local structural readback; never grants authority."""
    schema_check(db)
    h=db.execute('SELECT slot,meta,meta_hash,fence_hash,chain,claimed FROM control').fetchall()
    require(len(h)==1 and h[0][0]==1)
    _,raw,mpin,fence,chain,count=h[0];require(sha(raw)==mpin);pin(fence)
    meta=unpack(raw)
    require(meta.keys()=={'domain','plan','plan_id','identity','owner_pid','anchor','fixture_only'}
            and meta['domain']==DOMAIN and meta['fixture_only'] is True
            and type(meta['owner_pid']) is int and meta['owner_pid']>0
            and canonical(meta['identity'])==canonical(ident))
    plan=meta['plan']
    require(meta['plan_id']==scope.hash_obj(plan) and plan['generation']==2
            and type(plan['generation']) is int and plan['domain']==scope.DOMAIN
            and plan['scope']==scope.SCOPE and plan['owner']==scope.OWNER
            and plan['max_calls_per_actor']==1 and plan['cost_micro_usd']==0)
    pin(plan['manifest']);pin(plan['seal']);pin(plan['code_pin'])
    require(type(plan['issued']) is int and type(plan['expires']) is int
            and 0<plan['expires']-plan['issued']<=scope.MAX_PLAN_TTL)
    require(type(plan['tasks']) is list and len(plan['tasks'])==7)
    tasks={t['role']:t for t in plan['tasks']}
    require(tuple(tasks)==tuple(scope.ASSIGNMENTS))
    for role,t in tasks.items():
        operation,municipality=scope.ASSIGNMENTS[role]
        require(t.keys()=={'role','actor','runtime','actor_public','session','operation','operands','nonce'}
                and t['operation']==operation and canonical(t['operands'])==canonical({'municipality':municipality}))
        pin(t['actor_public']);scope.uid(t['session'])
        require(type(t['nonce']) is str and scope.NONCE.fullmatch(t['nonce']))
    for name in ('actor','actor_public','session','nonce','runtime'):
        require(len({t[name] for t in tasks.values()})==7)
    anchor=meta['anchor'];require(anchor.keys()=={'owner_public_sha256','readback_public_sha256','evidence_sha256','code_pin'})
    require(all(pin(v) for v in anchor.values()) and anchor['code_pin']==plan['code_pin']
            and anchor['owner_public_sha256']!=anchor['readback_public_sha256'])
    prev=scope.hash_obj([DOMAIN,mpin,fence]);rows=[];ordered=[];stop=False
    for i,role,actor,session,tn,rn,rh,raw,cpin,state,ssettle in db.execute(
            'SELECT ordinal,role,actor,session,task_nonce,request_nonce,request_hash,raw,claim_hash,state,settlement_hash FROM claims ORDER BY ordinal'):
        require(i==len(rows) and not stop and role in tasks)
        t=tasks[role];claim=unpack(raw)
        required={'ordinal','plan_id','role','actor','session','task_nonce','request_nonce','request_hash',
                  'operation','operand_hash','generation','manifest','seal','review_hash','session_proof_hash',
                  'approval_evidence_sha256','fixture_only','dispatch_authorized'}
        require(claim.keys()==required and claim['ordinal']==i and claim['plan_id']==meta['plan_id']
                and claim['role']==role and actor==claim['actor']==t['actor']
                and session==claim['session']==t['session'] and tn==claim['task_nonce']==t['nonce']
                and rn==claim['request_nonce'] and type(rn) is str and re.fullmatch('[0-9a-f]{48}',rn)
                and rh==claim['request_hash'] and pin(rh)
                and claim['operation']==t['operation']
                and claim['operand_hash']==scope.hash_obj(t['operands'])
                and type(claim['generation']) is int and claim['generation']==2
                and claim['manifest']==plan['manifest'] and claim['seal']==plan['seal']
                and claim['approval_evidence_sha256']==anchor['evidence_sha256']
                and pin(claim['review_hash']) and pin(claim['session_proof_hash'])
                and claim['fixture_only'] is True and claim['dispatch_authorized'] is False)
        require(cpin==scope.hash_obj([prev,sha(raw)]))
        if state=='PENDING':require(ssettle is None);stop=True
        elif state in ('REVIEWED_NO_DISPATCH','UNKNOWN_RECONCILE_ONLY'):
            require(ssettle==scope.hash_obj([cpin,state,claim['review_hash']]))
            stop=state=='UNKNOWN_RECONCILE_ONLY'
        else:require(False)
        prev=cpin;rows.append((claim,state,cpin));ordered.append([i,cpin,state,ssettle])
    require(type(count) is int and count==len(rows)<=7 and chain==prev)
    for name in ('role','actor','session','task_nonce','request_nonce','request_hash'):
        require(len({r[0][name] for r in rows})==len(rows))
    return meta,fence,chain,rows,state_digest(mpin,fence,chain,ordered)

def inspect(path):
    """Read-only after crash/restart: pending means unknown, never usable."""
    db=None
    try:
        path=Path(path).absolute();ident=private(path);db=connect(path,ident,True);db.execute('BEGIN')
        _,_,chain,rows,states=audit(db,ident);private(path,ident)
        pending=sum(s=='PENDING' for _,s,_ in rows)
        unknown=sum(s=='UNKNOWN_RECONCILE_ONLY' for _,s,_ in rows)
        return {'status':'UNKNOWN_RECONCILE_ONLY' if pending or unknown else 'SYNTHETIC_REVIEW_ONLY',
                'claimed':len(rows),'reviewed':sum(s=='REVIEWED_NO_DISPATCH' for _,s,_ in rows),
                'pending':pending,'unknown':unknown,'chain':chain,'state_set_digest':states,'dispatch_authorized':False,
                'native_owner_approval_proven':False,'native_host_fence_proven':False}
    except Exception:raise PermissionError('D3_FIXTURE_JOURNAL_INSPECT_REFUSED') from None
    finally:
        if db is not None:db.close()

class ReviewJournal:
    """Create-only fixture writer, never a native admissions or execution API."""
    def __init__(self,path,ident,review,token):
        self._path=Path(path).absolute();self._ident=ident;self._review=review
        self._token=token;self._pid=os.getpid();self._halted=False;self._pending=None;self._lock=threading.Lock()
    @classmethod
    def create(cls,path,review):
        require(type(review) is scope.Review)
        review._verify_plan()
        require(all(review.state(role)=='UNREVIEWED' for role in scope.ASSIGNMENTS))
        path=Path(path).absolute();ident=allocate(path);token=token_hex(32);fence=sha(token.encode())
        anchor=review._anchor;plan=review._plan
        meta={'domain':DOMAIN,'plan':plan.body,'plan_id':plan.id,'identity':ident,'owner_pid':os.getpid(),
              'anchor':{'owner_public_sha256':sha(anchor.owner_public),'readback_public_sha256':sha(anchor.readback_public),
                        'evidence_sha256':anchor.evidence_sha,'code_pin':anchor.code_pin},'fixture_only':True}
        raw=canonical(meta);mpin=sha(raw)
        db=connect(path,ident)
        try:
            db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
            db.execute('INSERT INTO control VALUES(1,?,?,?,?,0)',(raw,mpin,fence,scope.hash_obj([DOMAIN,mpin,fence])))
            audit(db,ident);private(path,ident);db.commit()
        finally:db.close()
        return cls(path,ident,review,token)
    @contextmanager
    def _tx(self):
        db=None
        try:
            require(os.getpid()==self._pid and not self._halted)
            db=connect(self._path,self._ident)
            db.execute('BEGIN IMMEDIATE')
            data=audit(db,self._ident);meta,fence,_,_,_=data
            require(meta['owner_pid']==os.getpid() and fence==sha(self._token.encode())
                    and meta['plan_id']==self._review._plan.id
                    and canonical(meta['plan'])==canonical(self._review._plan.body))
            yield db,data
            audit(db,self._ident);private(self._path,self._ident);db.commit()
        except BaseException:
            self._halted=True
            if db is not None:
                try:db.rollback()
                except BaseException:pass
            raise
        finally:
            if db is not None:
                try:db.close()
                except BaseException:
                    self._halted=True;raise
    def claim(self,role,request,session_proof):
        """Atomically reserve an exact synthetic review. No dispatch or DB call."""
        with self._lock:
            try:
                require(self._pending is None)
                with self._tx() as (db,data):
                    meta,_,chain,rows,_=data
                    require(len(rows)<7 and all(s=='REVIEWED_NO_DISPATCH' for _,s,_ in rows)
                            and role not in {c['role'] for c,_,_ in rows})
                    # Freeze before verifying exact same request and proof.
                    request=unpack(canonical(request));session_proof=unpack(canonical(session_proof))
                    p=self._review._plan;t=p.task(role)
                    q=self._review._broker.prepare(request)
                    result=self._review.review_once(role,request,session_proof)
                    require(result['status']=='SYNTHETIC_SCOPE_REVIEW_MATCH'
                            and result['dispatch_authorized'] is False and result['request_sha256']==q['request_sha256'])
                    claim={'ordinal':len(rows),'plan_id':p.id,'role':role,'actor':t.actor,
                           'session':t.session,'task_nonce':t.nonce,'request_nonce':q['nonce'],
                           'request_hash':q['request_sha256'],'operation':t.operation,
                           'operand_hash':scope.hash_obj({'municipality':t.municipality}),
                           'generation':2,'manifest':p.manifest,'seal':p.seal,
                           'review_hash':scope.hash_obj(result),'session_proof_hash':scope.hash_obj(session_proof),
                           'approval_evidence_sha256':meta['anchor']['evidence_sha256'],
                           'fixture_only':True,'dispatch_authorized':False}
                    raw=canonical(claim);cpin=scope.hash_obj([chain,sha(raw)])
                    db.execute("INSERT INTO claims VALUES(?,?,?,?,?,?,?,?,?,'PENDING',NULL)",
                        (len(rows),role,t.actor,t.session,t.nonce,q['nonce'],q['request_sha256'],raw,cpin))
                    db.execute('UPDATE control SET chain=?,claimed=claimed+1 WHERE slot=1',(cpin,))
                self._pending=(role,cpin)
                return {'status':'SYNTHETIC_CLAIM_REVIEW_ONLY','role':role,'claim_hash':cpin,'dispatch_authorized':False}
            except BaseException as exc:
                self._halted=True
                if not isinstance(exc,Exception):raise
                raise PermissionError('D3_FIXTURE_JOURNAL_RECONCILE_ONLY') from None
    def _settle(self,role,state):
        with self._lock:
            try:
                require(state in ('REVIEWED_NO_DISPATCH','UNKNOWN_RECONCILE_ONLY')
                        and self._pending is not None and self._pending[0]==role)
                with self._tx() as (db,data):
                    _,_,_,rows,_=data
                    require(rows and rows[-1][1]=='PENDING')
                    claim,_,cpin=rows[-1]
                    require(claim['role']==role and self._pending==(role,cpin))
                    db.execute('UPDATE claims SET state=?,settlement_hash=? WHERE ordinal=? AND state=\'PENDING\'',
                              (state,scope.hash_obj([cpin,state,claim['review_hash']]),claim['ordinal']))
                self._pending=None
                if state=='UNKNOWN_RECONCILE_ONLY':
                    self._review.mark_unknown(role);self._halted=True
                return {'status':state,'dispatch_authorized':False}
            except BaseException as exc:
                self._halted=True
                if not isinstance(exc,Exception):raise
                raise PermissionError('D3_FIXTURE_JOURNAL_RECONCILE_ONLY') from None
    def settle_review(self,role):return self._settle(role,'REVIEWED_NO_DISPATCH')
    def mark_unknown(self,role):return self._settle(role,'UNKNOWN_RECONCILE_ONLY')
