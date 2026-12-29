"""Inactive candidate: one fixed prospective Forrageiras pilot journal.
No dispatch, native approval or grant supplied by construction; future protected
orchestrator must independently establish approval, lease, carry and actor.
An existing area is always a STOP, never reopened for effects.
"""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import os, re, sqlite3, sys
from core import p2_windows_store35 as nt, p2_retention_carry_host35 as host
from core.colony_postgres_broker import canonical
from core.ring9_runtime import require

ROLES=('engenharia','ciencias','operacoes','governanca','vigia','conselho')
AREAS={r:'GENERAL-P2-35-G4-R6-'+r.upper() for r in ROLES}
FIXTURE_AREAS={r:'GENERAL-P2-35-G4-R6-FIX-'+r.upper() for r in ROLES}
NAME='ring6.sqlite'
PHASES=('open','reserve','get','result','close')
DOMAIN='GENERAL35_G4_RING6_V1'
KEYS={'job','plan','review','approval_transport','before','code','possession','role'}
SCHEMA=(
    'CREATE TABLE ctl(id INTEGER PRIMARY KEY CHECK(id=1),meta BLOB NOT NULL) STRICT',
    'CREATE TABLE event(seq INTEGER PRIMARY KEY,phase TEXT NOT NULL,state TEXT NOT NULL,pin TEXT NOT NULL,chain TEXT NOT NULL) STRICT',
    'CREATE TABLE evidence(id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 10),raw BLOB NOT NULL CHECK(length(raw)<=16384),sha TEXT NOT NULL) STRICT',
)
def pin(v):
    require(type(v) is str and re.fullmatch('[a-f0-9]{64}',v));return v

def digest(v):return sha256(canonical(v)).hexdigest()

def meta_bytes(meta,ident):
    require(type(meta) is dict and set(meta)==KEYS and all(pin(v)==v for v in meta.values()))
    return canonical([DOMAIN,meta,ident])

def expected_step(seq):
    require(type(seq) is int and 0<=seq<10)
    return PHASES[seq//2], 'PENDING' if seq%2==0 else 'SETTLED'

def audit(db,meta):
    require(db.execute("SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        ==sorted([('table',stmt.split()[2].split('(')[0],stmt) for stmt in SCHEMA],key=lambda x:x[1]))
    require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)])
    require(db.execute('SELECT id,meta FROM ctl').fetchall()==[(1,meta)])
    rows=db.execute('SELECT seq,phase,state,pin,chain FROM event ORDER BY seq LIMIT 11').fetchall()
    require(type(rows) is list and len(rows)<=10)
    chain=sha256(meta).hexdigest()
    for i,r in enumerate(rows):
        require(type(r) is tuple and len(r)==5 and type(r[0]) is int and r[0]==i+1 and r[1:3]==expected_step(i))
        pin(r[3]);chain=digest([DOMAIN,chain,*r[:4]]);require(r[4]==chain)
    ev=db.execute('SELECT id,raw,sha FROM evidence ORDER BY id LIMIT 11').fetchall()
    require(len(ev)==len(rows))
    for i,e in enumerate(ev):
        require(e[0]==i+1 and type(e[1]) is bytes and 0<len(e[1])<=16384
                and sha256(e[1]).hexdigest()==e[2]==rows[i][3])
    return rows,chain

def append_event(db,meta,seq,phase,state,value,evidence=None):
    pin(value);require((phase,state)==expected_step(seq))
    rows,chain=audit(db,meta);require(len(rows)==seq)
    # Keep each exact bounded packet private for reconciliation; never log it.
    require(type(evidence) is bytes and 0<len(evidence)<=16384 and sha256(evidence).hexdigest()==value)
    db.execute('INSERT INTO evidence VALUES(?,?,?)',(seq+1,evidence,value))
    entry=(seq+1,phase,state,value)
    db.execute('INSERT INTO event VALUES(?,?,?,?,?)',(*entry,digest([DOMAIN,chain,*entry])))
    return audit(db,meta)

class PilotJournal:
    def __init__(self,base,origin,verify_files,lease,meta,role,*,fixture=False):
        require(type(role) is str and role in ROLES)
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and type(base) is nt.Store and base.active
                and base.directory.name==nt.AREA and base.retained is not None
                and base.retained_names()=={nt.ADMISSION})
        require(type(fixture) is bool)
        if fixture:
            require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
                and os.environ.get('GITHUB_EVENT_NAME')=='pull_request'
                and os.environ.get('RUNNER_NAME')!='GENERAL-LAB-WINDOWS')
        else:
            require(type(origin) is host.OriginalProof and origin.base is base
                and os.environ.get('RUNNER_ENVIRONMENT')=='self-hosted' and os.environ.get('RUNNER_NAME')=='GENERAL-LAB-WINDOWS')
        require(type(meta) is dict and set(meta)==KEYS and all(pin(v)==v for v in meta.values()))
        require(meta['role']==digest([DOMAIN,role]));self.role=role
        self.base=base;self.origin=origin;self.verify_files=verify_files;self.lease=lease
        self.input=dict(meta);self.meta=None;self.pid=os.getpid();self.halted=False
        self.stack=ExitStack();self.seq=0;self.path=base.directory.parent/(FIXTURE_AREAS[role] if fixture else AREAS[role])/NAME
        self.area=self.path.parent;self.sibling=None;self.created=False
        self.d1=base.verify(nt.JOURNAL);require(len(str(self.path)+'-journal')<248)
    def guard(self):
        require(not self.halted and os.getpid()==self.pid and self.base.active
                and self.base.verify(nt.JOURNAL,self.d1)==self.d1 and self.base.retained_names()=={nt.ADMISSION}
                and self.lease() is True and self.verify_files() is True and self.origin.verify_original() is True)
    def allocate(self):
        try:
            self.guard();require(not self.created and self.sibling is None);self.created=True
            api=self.base.api;api.create_directory(self.area,self.base.sid)
            h=self.stack.enter_context(api.hold(self.area,'DIRECTORY_ACL'))
            ent=nt._directory(api,h,self.base.sid,self.base.volume,private=True)
            refs=self.base.refs[:-1]+[(self.area,ent,{'private':True})]
            require(len({r[1][0] for r in refs})==len(refs) and ent[0]!=self.base.refs[-1][1][0]
                    and nt.acl._effective_directory_access(self.area,self.base.sid) is True)
            self.sibling=nt.Store(api,self.base.sid,self.area,refs,self.base.token,self.base.integrity)
            self.sibling.runtime=self.base.runtime;self.sibling.check();require(not os.listdir(self.area))
            for suffix in ('','-journal','-wal','-shm'):api.absent(self.area/(NAME+suffix),'TARGET_PRESENT')
            self.fid=api.create_database(self.path,self.base.sid,self.base.volume)
            self.ident=(self.fid,tuple(r[1][0] for r in refs));self.meta=meta_bytes(self.input,self.ident)
            self.verify(False)
            with self.tx(create=True) as db:
                for stmt in SCHEMA:db.execute(stmt)
                db.execute('INSERT INTO ctl VALUES(1,?)',(self.meta,))
            return digest(self.ident)
        except BaseException:self.halted=True;raise
    def verify(self,rollback):
        self.guard();require(self.created and self.sibling is not None and type(rollback) is bool)
        self.sibling.check();names={NAME}|({NAME+'-journal'} if rollback else set())
        require(set(os.listdir(self.area))==names)
        fid=self.sibling.file(self.path,'database')
        require((fid,tuple(r[1][0] for r in self.sibling.refs))==self.ident)
        if rollback:require(self.sibling.file(self.area/(NAME+'-journal'),'rollback')!=self.fid)
        self.guard();return self.ident
    @contextmanager
    def tx(self,*,create=False):
        try:
            self.verify(False);db=sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,isolation_level=None,timeout=5)
            try:
                nt.settings(db,readonly=False);require(nt._runtime(db)==self.base.runtime)
                db.execute('BEGIN IMMEDIATE')
                if not create:require(len(audit(db,self.meta)[0])==self.seq)
                # Distinct header value each transaction; require real sidecar before effect.
                version=41 if create else 42+self.seq
                db.execute('PRAGMA user_version='+str(version));self.verify(True)
                yield db
                data=audit(db,self.meta);self.verify(True);db.commit();self.verify(False)
            except BaseException:
                try:db.rollback()
                except BaseException:pass
                raise
            finally:db.close()
            rd=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
            try:
                nt.settings(rd,readonly=True);require(nt._runtime(rd)==self.base.runtime)
                rd.execute('PRAGMA query_only=ON');require(rd.execute('PRAGMA query_only').fetchone()==(1,))
                rd.execute('BEGIN');require(audit(rd,self.meta)==data)
            finally:rd.close()
            self.verify(False);self.seq=len(data[0])
        except BaseException:self.halted=True;raise
    def append(self,phase,state,value,evidence=None):
        try:
            with self.tx() as db:
                append_event(db,self.meta,self.seq,phase,state,value,evidence)
            return value
        except BaseException:self.halted=True;raise
    def summary(self):
        self.verify(False);rd=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
        try:
            nt.settings(rd,readonly=True);require(nt._runtime(rd)==self.base.runtime)
            rd.execute('PRAGMA query_only=ON');require(rd.execute('PRAGMA query_only').fetchone()==(1,))
            rd.execute('BEGIN');rows,chain=audit(rd,self.meta);require(len(rows)==self.seq==10)
        finally:rd.close()
        self.verify(False);return chain
    def close(self):
        self.halted=True
        if self.sibling is not None:self.sibling.active=False
        self.stack.close()

@contextmanager
def new_pilot(origin,verify_files,lease,meta,role):
    # Origin must be the already-held native file-only scope; no nested _BOUND.
    require(type(origin) is host.OriginalProof and origin.verify_original() is True)
    journal=PilotJournal(origin.base,origin,verify_files,lease,meta,role)
    try:journal.allocate();yield journal
    finally:journal.close()
