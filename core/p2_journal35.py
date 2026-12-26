"""Inactive GENERAL #35 P2 local admission journal, POSIX and private NTFS LAB only.

No live SQL, credentials or grants. Operator must supply an
existing authorized private directory and verified exclusive GEN2 host lease.
A single process owns a new journal; never reopen it for execution. No retry
after a possible PostgreSQL commit or journal failure, including process loss.
Hash chain detects accidental corruption, NOT rollback or hostile owner/admin.
The Windows guard requires an explicit protected area. Cross-host fencing and recovery
are separate gates. Never publish raw SQL, answers, private IDs or fence.
"""
from contextlib import contextmanager
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
import os,re,sqlite3,stat,json,threading
from core import p2_delivery35 as p
from core.p2_capture35 import capture_once
from core.ring9_runtime import ROLES,digest,require
from core.colony_postgres_broker import canonical

SCHEMA = """
CREATE TABLE control(
 slot INTEGER PRIMARY KEY CHECK(slot=1), manifest BLOB NOT NULL,
 manifest_hash TEXT NOT NULL, fence_hash TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('ACTIVE','STOP','COMPLETE')),
 chain TEXT NOT NULL, orphan_issue_pin TEXT, summary BLOB, summary_hash TEXT);
CREATE TABLE issue(
 ordinal INTEGER PRIMARY KEY, assessment_id TEXT NOT NULL UNIQUE,
 raw BLOB NOT NULL, pin TEXT NOT NULL);
CREATE TABLE operation(
 ordinal INTEGER PRIMARY KEY, request_hash TEXT NOT NULL UNIQUE, nonce TEXT NOT NULL UNIQUE,
 claim BLOB NOT NULL, claim_hash TEXT NOT NULL, result BLOB,
 result_hash TEXT, chain TEXT);
"""
TOTAL=p.DELTA['receipts']
FILENAME='p2-gen2-cycle1.sqlite'
def now(): return datetime.now(timezone.utc)
def sha(raw): return sha256(raw).hexdigest()
def pack(v): return canonical(v)
def unpack(raw):
    require(type(raw) is bytes and canonical(json.loads(raw))==raw)
    return json.loads(raw)
def plan(c):
    return {'id':c.id,'seal':c.ring.seal,'nonce':c.nonce,
            'actors':dict(c.ring.actors),'sessions':dict(c.sessions),'lesson':p.LESSON_REF,
            'old_pin':p.OLD_RECEIPT_PIN,'gen2_pin':p.BASE_RECEIPTS}

def ancestors(parent):
    """Pin every directory from root to the approved private parent. No untrusted
    write except root-owned sticky /tmp for disposable fixtures. This reduces
    mutable-ancestor risk, not a proof against hostile root/owner or SQLite
    pathname TOCTOU; there is no fd-backed SQLite VFS in this candidate.
    """
    require(os.name=='posix')
    parent=Path(parent).absolute()
    require(parent.resolve(strict=True)==parent)
    chain=[]; paths=list(reversed(parent.parents))+[parent]
    for directory in paths:
        d=directory.lstat(); mode=stat.S_IMODE(d.st_mode)
        require(stat.S_ISDIR(d.st_mode) and d.st_uid in (0,os.geteuid()))
        trusted_tmp=directory==Path('/tmp') and d.st_uid==0 and bool(mode&stat.S_ISVTX)
        require(not mode&0o022 or trusted_tmp)
        chain.append((str(directory),d.st_dev,d.st_ino,d.st_uid,mode))
    require(chain[-1][3:]==(os.geteuid(),0o700))
    return tuple(chain)

@contextmanager
def windows_area(*, anchor, admission=None):
    """Hold native directory handles for the entire caller's lease and I/O.
    This never provisions a directory or dispatches a broker operation.
    """
    require(os.name=='nt')
    from core import p2_windows_store35 as nt
    with nt.bound_area(anchor, admission=admission) as path:
        yield path

def _windows_store(path):
    from core import p2_windows_store35 as nt
    return nt.bound_store(path)

def _prepare_write(db,path,ident):
    if os.name=='nt':
        from core.p2_windows_store35 import prepare_write
        prepare_write(_windows_store(path),db,ident)

def _before_commit(db,path,ident):
    if os.name=='nt':
        # Every Windows writer pre-acquired a private sidecar.
        _windows_store(path).verify(FILENAME,ident,rollback=True)
    else:
        private(path,ident)

def private(path,expected=None,sidecars=True):
    """Refuse aliases; on Windows require an active native storage context."""
    if os.name=='nt':
        require(sidecars is True)
        return _windows_store(path).verify(FILENAME,expected)
    require(os.name=='posix')
    path=Path(path).absolute()
    require(path.name==FILENAME)
    chain=ancestors(path.parent)
    q=path.lstat()
    require(stat.S_ISREG(q.st_mode) and q.st_uid==os.geteuid() and q.st_nlink==1 and stat.S_IMODE(q.st_mode)==0o600)
    ident=(q.st_dev,q.st_ino),chain
    require(expected is None or expected==ident)
    if sidecars:
        seen={ident[0]}
        for ending in ('-journal','-wal','-shm'):
            other=path.with_name(path.name+ending)
            try: st=other.lstat()
            except FileNotFoundError: continue
            require(ending=='-journal' and stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid()
                    and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o600
                    and (st.st_dev,st.st_ino) not in seen)
            seen.add((st.st_dev,st.st_ino))
    require(ancestors(path.parent)==chain)
    return ident

def connect(path,ident,read_only=False):
    private(path,ident)
    db=sqlite3.connect(Path(path).absolute().as_uri()+('?mode=ro' if read_only else '?mode=rw'),
                       uri=True,timeout=5,isolation_level=None)
    try:
        private(path,ident)
        if os.name=='nt':
            from core.p2_windows_store35 import settings
            settings(db,readonly=read_only)
            return db
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA busy_timeout=5000')
        db.execute('PRAGMA temp_store=MEMORY')
        require(db.execute('PRAGMA journal_mode').fetchone()==('delete',))
        if not read_only:db.execute('PRAGMA synchronous=FULL')
        return db
    except BaseException:
        db.close();raise

def persist_claim(db, chain, n, parameter, raw):
    """Same durable pending record for a host admission or a scoped action.
    The caller owns authorization, transaction, lease and file guards.
    """
    require(db.in_transaction and type(n) is int and n>=0)
    obj=unpack(raw)
    require(obj['ordinal']==n and obj['parameter']==parameter)
    pin=digest([chain,sha(raw)])
    db.execute('INSERT INTO operation VALUES(?,?,?,?,?,NULL,NULL,NULL)',
               (n,parameter['request_sha256'],parameter['nonce'],raw,pin))

def audit(db):
    """Private full hash-chain readback; not an origin signature or anti-rollback."""
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(tables=={'control','issue','operation'})
    require(not db.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','view') OR (type='index' AND name NOT GLOB 'sqlite_autoindex_*')").fetchall())
    h=db.execute('SELECT manifest,manifest_hash,fence_hash,state,chain,orphan_issue_pin,summary,summary_hash FROM control WHERE slot=1').fetchall()
    require(len(h)==1)
    manifest,mpin,fence,state,chain,orphan,summary,summary_pin=h[0];require(sha(manifest)==mpin)
    m=unpack(manifest); previous=digest(['p2-journal-v1',mpin,fence])
    issues={};issue_seals={}
    for n,cid,raw,pin in db.execute('SELECT ordinal,assessment_id,raw,pin FROM issue ORDER BY ordinal'):
        ch=unpack(raw);require(0<=n<TOTAL and ch['assessment_id']==cid)
        issues[n]=ch;issue_seals[n]=(raw,pin)
    rows=[]; pending=False
    for n,rh,nonce,raw,cpin,result,rpin,snapshot in db.execute(
            'SELECT ordinal,request_hash,nonce,claim,claim_hash,result,result_hash,chain FROM operation ORDER BY ordinal'):
        require(n==len(rows) and n<TOTAL and not pending)
        claim=unpack(raw)
        require(claim['ordinal']==n and claim['parameter']['request_sha256']==rh and claim['parameter']['nonce']==nonce
                and digest([previous,sha(raw)])==cpin)
        if claim['challenge'] is not None:
            require(n in issues and pack(issues[n])==pack(claim['challenge']))
            iraw,ipin=issue_seals[n]
            require(ipin==digest([mpin,previous,n,issues[n]['assessment_id'],sha(iraw)]))
        else:require(n not in issues)
        if result is None:
            require(rpin is None and snapshot is None);pending=True;observed=None
        else:
            require(sha(result)==rpin and snapshot==digest([cpin,rpin]))
            observed=unpack(result);previous=snapshot
        rows.append((claim,observed))
    require(chain==previous and all(n<=len(rows) for n in issues))
    if len(rows) in issues:
        n=len(rows);iraw,ipin=issue_seals[n]
        require(not pending and orphan==ipin==digest([mpin,previous,n,issues[n]['assessment_id'],sha(iraw)]))
    else:require(orphan is None)
    require((state=='COMPLETE' and len(rows)==TOTAL and not pending and type(summary) is bytes and summary_pin==digest([chain,sha(summary)]))
            or (state in ('ACTIVE','STOP') and summary is None and summary_pin is None))
    return m,fence,state,chain,issues,rows,pending,summary

def inspect(path):
    """Read-only sanitized status after restart. Verify persisted path pin too."""
    db=None
    try:
        ident=private(path);db=connect(path,ident,True)
        db.execute('BEGIN')
        m,_,state,chain,issues,rows,pending,summary=audit(db)
        require(pack(m['identity'])==pack(ident));private(path,ident)
        return {'status':'COMPLETE' if state=='COMPLETE' else 'RECONCILE_READ_ONLY',
                'claimed':len(rows),'settled':len(rows)-int(pending),'issued':len(issues),
                'pending':pending,'chain':chain}
    except Exception:
        raise PermissionError('P2_JOURNAL_INSPECT_REFUSED') from None
    finally:
        if db is not None:db.close()

def _allocate_posix(path,parent):
    require(os.name=='posix')
    chain=ancestors(parent)
    # Directory-relative exclusive creation prevents a renamed parent pathname
    # from redirecting create. Recheck the complete ancestor chain after.
    pfd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        d=os.fstat(pfd)
        require((d.st_dev,d.st_ino,d.st_uid,stat.S_IMODE(d.st_mode))==chain[-1][1:])
        for ending in ('-journal','-wal','-shm'):
            try:os.stat(path.name+ending,dir_fd=pfd,follow_symlinks=False)
            except FileNotFoundError:continue
            raise PermissionError('P2_JOURNAL_SIDECAR_EXISTS')
        fd=os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=pfd)
        try:ident=((os.fstat(fd).st_dev,os.fstat(fd).st_ino),chain);os.fsync(fd)
        finally:os.close(fd)
        os.fsync(pfd)
    finally:os.close(pfd)
    return ident

class Journal:
    def __init__(self,path,cycle,lease,ident,fence):
        self.path=Path(path).absolute();self.cycle=cycle;self.lease=lease;self.ident=ident
        self._fence=fence;self._pid=os.getpid();self._local=threading.Lock();self._halted=False
    @classmethod
    def create(cls,path,cycle,before,lease):
        """Exclusive allocation only; existing files are NEVER opened for claims."""
        require(type(cycle) is p.Cycle and callable(lease) and lease() is True and os.name in ('posix','nt'))
        p.validate_start(cycle,before)
        path=Path(path).absolute();parent=path.parent
        require(path.name==FILENAME)
        if os.name=='nt':
            store=_windows_store(path)
            fid=store.allocate(FILENAME)
            ident=store.verify(FILENAME)
            require(ident[0]==fid)
        else:
            ident=_allocate_posix(path,parent)
        private(path,ident)
        token=token_hex(32); fence=sha(token.encode())
        raw=pack({'plan':plan(cycle),'before':before,'identity':ident});pin=sha(raw)
        db=connect(path,ident)
        try:
            db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
            _prepare_write(db,path,ident)
            db.execute('INSERT INTO control VALUES(1,?,?,?,?,?,NULL,NULL,NULL)',
                       (raw,pin,fence,'ACTIVE',digest(['p2-journal-v1',pin,fence])))
            require(lease() is True);_before_commit(db,path,ident);db.commit();private(path,ident)
        finally:db.close()
        return cls(path,cycle,lease,ident,token)
    @contextmanager
    def _tx(self):
        require(os.getpid()==self._pid and not self._halted and self.lease() is True)
        db=connect(self.path,self.ident)
        try:
            db.execute('BEGIN IMMEDIATE')
            data=audit(db)
            m,fence,state,*_=data
            require(state=='ACTIVE' and sha(self._fence.encode())==fence and pack(m['plan'])==pack(plan(self.cycle)) and pack(m['identity'])==pack(self.ident))
            _prepare_write(db,self.path,self.ident)
            yield db,data
            require(self.lease() is True);_before_commit(db,self.path,self.ident);db.commit();private(self.path,self.ident)
        except BaseException:
            db.rollback();raise
        finally:db.close()
    def _next(self,n):
        for role in ('micelio',)+p.LEARNERS:
            steps=p.steps(self.cycle,role,{s:{} for s in p.STAGES})
            if n<len(steps):
                action,args=steps[n]
                stage=p.STAGES[n-len(steps)+3] if len(steps)-3<=n<len(steps)-1 else None
                return role,action,args,stage
            n-=len(steps)
        raise PermissionError('P2_JOURNAL_COMPLETE_NO_RETRY')
    def assert_cycle(self,cycle,before):
        """Coordinator must match exact prospectively persisted cycle/baseline."""
        try:
            with self._local,self._tx() as (_,data):
                m,_,_,_,issues,rows,pending,_=data
                require(type(cycle) is p.Cycle and not issues and not rows and not pending
                        and pack(m)==pack({'plan':plan(cycle),'before':before,'identity':self.ident}))
            return True
        except Exception:return False
    def authorize_origin(self):
        """Micelio only after its exact open receipt is durably settled."""
        try:
            with self._local,self._tx() as (_,data):
                _,_,_,_,_,rows,pending,_=data
                require(not pending and len(rows)==1)
                claim,result=rows[0]
                require(claim['role']=='micelio' and claim['parameter']['action']=='open'
                        and self._next(len(rows))[:2]==('micelio','put_memory'))
                p._result(self.cycle,'micelio',claim['parameter'],result)
            return True
        except Exception:return False
    def issue(self,role,stage):
        """Persist challenge before actor receives it. No repeated issue."""
        with self._local,self._tx() as (db,data):
            m,_,_,chain,issues,rows,pending,_=data
            n=len(rows);require(not pending and n not in issues)
            r,_,_,s=self._next(n);require((r,s)==(role,stage) and stage in p.STAGES)
            issued_at=now()
            require(rows and rows[-1][1] is not None and issued_at>=p.assessment.utc(datetime.fromisoformat(rows[-1][1]['receipt']['recorded_at'])))
            c=self.cycle.challenge(role,stage,issued_at);raw=pack(c)
            pin=digest([sha(pack(m)),chain,n,c['assessment_id'],sha(raw)])
            db.execute('INSERT INTO issue VALUES(?,?,?,?)',(n,c['assessment_id'],raw,pin))
            db.execute('UPDATE control SET orphan_issue_pin=? WHERE slot=1',(pin,))
        return c
    def authorize_content(self,scope):
        """Exact settled read only; caller must hold lease and serialize final
        delivery. No durable URL/path/plugin authority, no broad resolution.
        """
        try:
            with self._local,self._tx() as (_,data):
                _,_,_,_,_,rows,pending,_=data
                require(not pending and rows)
                claim,result=rows[-1]
                role=claim['role']
                require(role in p.LEARNERS and claim['parameter']['action']=='read_messages')
                expected=p._target_delivery(self.cycle,role,claim['parameter'],result)
                require(scope==expected and self._next(len(rows))[:2]==(role,'ack'))
            return True
        except Exception:return False
    def _prior(self,rows,role):
        prior=();used=frozenset()
        for claim,result in rows:
            if claim['challenge'] is None:continue
            require(result is not None)
            ch=claim['challenge'];used|={ch['assessment_id']}
            if claim['role']!=role:continue
            stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
            grade,_=p.verify_signed_answer(self.cycle,role,ch,claim['answer'].encode(),claim['source'].encode(),
                                           claim['parameter'],now=stamp,prior=prior,used_ids=used-{ch['assessment_id']})
            prior+=(grade,)
        return prior,used
    def _claim(self,parameter,role,attempt):
        """Only called via capture_once's trusted admit callback after actual auth."""
        with self._tx() as (db,data):
            _,_,_,chain,issues,rows,pending,_=data
            n=len(rows);require(not pending)
            r,action,args,stage=self._next(n);require(r==role)
            ch=answer=source=None
            if stage:
                require(type(attempt) is tuple and len(attempt)==3 and n in issues)
                ch,raw,source_raw=attempt
                require(pack(ch)==pack(issues[n]) and ch['stage']==stage and source_raw==p.lesson_bytes())
                prior,used=self._prior(rows,role)
                _,args=p.verify_signed_answer(self.cycle,role,ch,raw,source_raw,parameter,
                                               now=now(),prior=prior,used_ids=used)
                answer=raw.decode();source=source_raw.decode()
            else:require(attempt is None and n not in issues)
            p._scope(self.cycle,role,parameter,action,args)
            raw=pack({'ordinal':n,'role':role,'parameter':parameter,'challenge':ch,'answer':answer,'source':source})
            persist_claim(db,chain,n,parameter,raw)
            if stage:db.execute('UPDATE control SET orphan_issue_pin=NULL WHERE slot=1')
        return n
    def _settle(self,n,captured):
        with self._tx() as (db,data):
            _,_,_,_,_,rows,pending,_=data
            require(pending and n==len(rows)-1 and type(captured) is dict and captured.keys()=={'parameter','result'})
            claim,_=rows[-1];parameter=claim['parameter'];result=captured['result']
            require(pack(captured['parameter'])==pack(parameter))
            p._result(self.cycle,claim['role'],parameter,result)
            stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
            require(parameter['issued']<=int(stamp.timestamp())<parameter['expires'])
            require(all(old is None or old['receipt']['receipt_id']!=result['receipt']['receipt_id'] for _,old in rows[:-1]))
            if parameter['action']=='read_messages':p._target_delivery(self.cycle,claim['role'],parameter,result)
            pin=db.execute('SELECT claim_hash FROM operation WHERE ordinal=?',(n,)).fetchone()[0]
            raw=pack(result);rh=sha(raw);chain=digest([pin,rh])
            require(db.execute('UPDATE operation SET result=?,result_hash=?,chain=? WHERE ordinal=? AND result IS NULL',
                               (raw,rh,chain,n)).rowcount==1)
            db.execute('UPDATE control SET chain=? WHERE slot=1',(chain,))
    def _stop_pending(self,n):
        # If lease is gone, do not force an update; pending itself fences restart.
        try:
            with self._tx() as (db,data):
                require(n==len(data[5])-1)
                db.execute("UPDATE control SET state='STOP' WHERE slot=1")
        except Exception:pass
    def perform(self,broker,request,role,attempt=None):
        """Exactly one signed request, claim durable before DB, settle after commit.
        No retry path. Caller must use the SAME PostgreSQL session holding the exclusive lease,
        via the existing BorrowedSession adapter; a separate broker connection
        is not equivalent. Host coordinator must enforce that identity.
        """
        with self._local:
            claimed=[]
            def admit(parameter):
                claimed.append(self._claim(parameter,role,attempt))
                require(self.lease() is True);private(self.path,self.ident)
                return True
            try:
                require(os.getpid()==self._pid and not self._halted and self.lease() is True)
                captured=capture_once(broker,request,admit)
                require(len(claimed)==1)
                self._settle(claimed[0],captured)
                return captured
            except Exception:
                if claimed:self._stop_pending(claimed[0])
                self._halted=True
                raise PermissionError('P2_JOURNAL_STOP_RECONCILE_ONLY') from None
    def finish(self,after):
        """Only independent readback from the existing host/owner verifier."""
        with self._local:
            try:
                with self._tx() as (db,data):
                    m,_,_,_,_,rows,pending,_=data
                    require(not pending and len(rows)==TOTAL)
                    operations={r:[] for r in ROLES};attempts={}
                    for claim,result in rows:
                        r=claim['role'];operations[r].append((claim['parameter'],result))
                        if claim['challenge'] is not None:
                            ch=claim['challenge'];attempts[r,ch['stage']]=(ch,claim['answer'].encode(),claim['source'].encode())
                    summary=p.verify_delta(self.cycle,m['before'],after,operations,attempts)
                    raw=pack(summary);chain=data[3]
                    db.execute("UPDATE control SET state='COMPLETE',summary=?,summary_hash=? WHERE slot=1",(raw,digest([chain,sha(raw)])))
                return summary
            except Exception:
                self._stop_pending(TOTAL-1);self._halted=True
                raise PermissionError('P2_JOURNAL_STOP_RECONCILE_ONLY') from None
