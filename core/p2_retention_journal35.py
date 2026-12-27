"""D2 journal logic candidate; no provider or connection creation.
Only protected operator may supply D2 store and authenticated broker lease.
D1 journal never written. Separate 36-operation admission, no retry.
"""
from contextlib import contextmanager
from datetime import datetime,timezone
from hashlib import sha256
from secrets import token_hex
from uuid import uuid4
import os,threading
from core import p2_journal35 as j,p2_delivery35 as p,p2_retention35 as r
from core.p2_capture35 import capture_once
from core.ring9_runtime import ROLES,digest,require
from core.colony_postgres_broker import canonical

OPS=('open','read_memory','put_memory','close')
TOTAL=36
def now():return datetime.now(timezone.utc)
def plan(c):
    return {'id':c.id,'d1':c.prior.cycle.id,'d1_chain':c.prior.chain,
            'd1_receipts':c.prior.receipt_set,'seal':c.ring.seal,'nonce':c.nonce,
            'actors':dict(c.ring.actors),'sessions':dict(c.sessions)}
def expected(n):
    require(type(n) is int and 0<=n<TOTAL)
    return ROLES[n//4],OPS[n%4]
def lookup_binding(cycle_id,role,read_claim,read_result):
    q=read_claim['parameter'];receipt=read_result['receipt']
    require(read_claim['role']==role and q['action']=='read_memory'
            and receipt['action']=='read_memory' and receipt['request_sha256']==q['request_sha256'])
    return {'cycle':cycle_id,'role':role,'read_request_sha256':q['request_sha256'],
            'read_result_sha256':receipt['result_sha256'],'read_receipt_id':receipt['receipt_id'],
            'source_ref':p.LESSON_REF}

def audit(db):
    """Dedicated 36-op exact hash chain. Never reinterpret D1 COMPLETE."""
    require({x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}=={'control','issue','operation'})
    require(not db.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','view') OR (type='index' AND name NOT GLOB 'sqlite_autoindex_*')").fetchall())
    rows0=db.execute('SELECT manifest,manifest_hash,fence_hash,state,chain,orphan_issue_pin,summary,summary_hash FROM control WHERE slot=1').fetchall()
    require(len(rows0)==1)
    raw,mpin,fence,state,chain,orphan,summary,sp=rows0[0];require(j.sha(raw)==mpin)
    m=j.unpack(raw);previous=digest(['p2-retention-journal-v1',mpin,fence])
    issues={};seals={}
    for n,cid,chraw,pin in db.execute('SELECT ordinal,assessment_id,raw,pin FROM issue ORDER BY ordinal'):
        role,action=expected(n);proof=j.unpack(chraw)
        require(type(proof) is dict and proof.keys()=={'challenge','lookup'})
        ch=proof['challenge']
        require(action=='put_memory' and ch['assessment_id']==cid and ch['stage']=='retention' and ch['role']==role)
        issues[n]=proof;seals[n]=(chraw,pin)
    rows=[];pending=False
    for n,rh,nonce,cr,cp,res,rp,snap in db.execute('SELECT ordinal,request_hash,nonce,claim,claim_hash,result,result_hash,chain FROM operation ORDER BY ordinal'):
        require(n==len(rows) and not pending)
        role,action=expected(n);claim=j.unpack(cr)
        require(type(claim) is dict and claim.keys()=={'ordinal','role','parameter','challenge','answer','source'}
                and claim['ordinal']==n and claim['role']==role and claim['parameter']['action']==action
                and claim['parameter']['request_sha256']==rh and claim['parameter']['nonce']==nonce
                and digest([previous,j.sha(cr)])==cp)
        if action=='put_memory':
            require(n in issues and j.pack(issues[n]['challenge'])==j.pack(claim['challenge'])
                    and n>0 and rows[-1][1] is not None
                    and issues[n]['lookup']==lookup_binding(m['plan']['id'],role,*rows[-1])
                    and type(claim['answer']) is str and type(claim['source']) is str)
            iraw,ipin=seals[n]
            require(ipin==digest([mpin,previous,n,issues[n]['challenge']['assessment_id'],j.sha(iraw)]))
        else:require(n not in issues and claim['challenge'] is None and claim['source'] is None and claim['answer'] is None)
        if res is None:
            require(rp is None and snap is None);pending=True;observed=None
        else:
            require(j.sha(res)==rp and snap==digest([cp,rp]));observed=j.unpack(res);previous=snap
        rows.append((claim,observed))
    require(chain==previous and all(n<=len(rows) for n in issues))
    if len(rows) in issues:
        n=len(rows);iraw,ipin=seals[n]
        require(not pending and n>0 and rows[-1][1] is not None and issues[n]['lookup']==lookup_binding(m['plan']['id'],expected(n)[0],*rows[-1])
                and orphan==ipin==digest([mpin,previous,n,issues[n]['challenge']['assessment_id'],j.sha(iraw)]))
    else:require(orphan is None)
    require((state=='COMPLETE' and len(rows)==TOTAL and len(issues)==9 and not pending
             and type(summary) is bytes and sp==digest([chain,j.sha(summary)]))
            or (state in ('ACTIVE','STOP') and summary is None and sp is None))
    return m,fence,state,chain,issues,rows,pending,summary

def used_ids(cycle,rows):
    return cycle.prior.used|frozenset(q['challenge']['assessment_id'] for q,res in rows if q['challenge'] is not None and res is not None)
def verify_op(cycle,claim,result,previous,used):
    role=claim['role'];n=claim['ordinal'];rr,op=expected(n);q=claim['parameter']
    require(role==rr)
    if op=='read_memory':
        scope=r.validate_own_memory_receipt(cycle,role,q,result)
        require(scope.actor==cycle.ring.member(role))
    elif op=='put_memory':
        ch=claim['challenge'];answer=claim['answer'].encode();source=claim['source'].encode()
        require(previous is not None and p.assessment.utc(datetime.fromisoformat(ch['issued_at']))>=previous)
        stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
        r.verify_retention(cycle,role,ch,answer,source,q,now=stamp,used_ids=used)
        p._result(cycle,role,q,result)
    else:
        p._scope(cycle,role,q,op,{})
        p._result(cycle,role,q,result)
    stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
    require(q['issued']<=int(stamp.timestamp())<q['expires'] and stamp>=r.NOT_BEFORE
            and (previous is None or stamp>=previous))
    return stamp

def verify_delta(cycle,before,after,rows,issues):
    require(type(cycle) is r.Retention and j.pack(before)==j.pack(cycle.prior.baseline)
            and type(after) is dict and after.keys()==before.keys() and len(rows)==TOTAL
            and all(after[k]==before[k] for k in ('seal','old_receipt_count','old_receipt_digest')))
    extra={}
    for k in p.BASE:
        old,new=p._index(k,before[k]),p._index(k,after[k])
        require(all(i in new and canonical(new[i])==canonical(v) for i,v in old.items()))
        extra[k]=[v for i,v in new.items() if i not in old]
        require(len(extra[k])==r.D2_DELTA[k])
    require(type(issues) is dict and issues.keys()=={n for n in range(TOTAL) if n%4==2})
    require(len({q['parameter']['nonce'] for q,_ in rows})==TOTAL)
    used=cycle.prior.used;receipts=[];memory={};previous=None
    for n,(claim,result) in enumerate(rows):
        require(claim['ordinal']==n and result is not None)
        if n in issues:
            proof=issues[n]
            require(type(proof) is dict and proof.keys()=={'challenge','lookup'}
                    and j.pack(proof['challenge'])==j.pack(claim['challenge'])
                    and proof['lookup']==lookup_binding(cycle.id,claim['role'],*rows[n-1]))
        previous=verify_op(cycle,claim,result,previous,used)
        receipts.append(result['receipt'])
        if claim['challenge'] is not None:
            used|={claim['challenge']['assessment_id']}
            role=claim['role'];args=claim['parameter']['args']
            row={'agent_id':cycle.ring.member(role),'key':args['key'],'version':1,'ref':args['value']}
            memory[(row['agent_id'],row['key'],1)]=row
    require(len(used)==27 and len({q['request_sha256'] for q in receipts})==TOTAL)
    p._same_index(p._index('sessions',extra['sessions']),{cycle.sessions[role]:{'session_id':cycle.sessions[role],'agent_id':cycle.ring.member(role),'closed':True} for role in ROLES})
    p._same_index(p._index('receipts',extra['receipts']),p._index('receipts',receipts))
    p._same_index(p._index('memories',extra['memories']),memory)
    return {'status':'P2_D2_TECHNICAL_RETENTION_READBACK_MATCH','generation':2,**r.D2_DELTA,
            'retention_assessments':9,'receipt_set_digest':digest(sorted(receipts,key=lambda v:v['receipt_id'])),
            'memory_backed_retention_proven':True,'unaided_recall_proven':False,
            'semantic_learning_proven':False,'plugins_proven':False,'global_homologation':False}

class Ledger:
    """Storage adapter expected only from separately reviewed fixed native scope.
    Each write checks current lease, identity, protected rollback sidecar.
    No reopen constructor for operations, one-shot create only.
    """
    def __init__(self,store,cycle,lease,ident,fence):
        self.store,self.cycle,self.lease,self.ident,self.fence=store,cycle,lease,ident,fence
        self.pid=os.getpid();self.halted=False;self.guard=threading.Lock();self._delivered={}
    @classmethod
    def create(cls,store,d1_path,current,lease):
        require(lease() is True)
        prior=r.read_d1(d1_path,current,lease=lease,observed_at=now())
        cycle=r.Retention(prior,token_hex(16),{role:str(uuid4()) for role in ROLES})
        require(lease() is True)
        ident=store.allocate()
        token=token_hex(32);fence=j.sha(token.encode())
        raw=j.pack({'plan':plan(cycle),'before':cycle.prior.baseline,'identity':ident});pin=j.sha(raw)
        with store.connection(ident,readonly=False) as db:
            db.executescript('BEGIN IMMEDIATE;'+j.SCHEMA)
            store.prepare_write(db,ident)
            db.execute('INSERT INTO control VALUES(1,?,?,?,?,?,NULL,NULL,NULL)',
                       (raw,pin,fence,'ACTIVE',digest(['p2-retention-journal-v1',pin,fence])))
            require(lease() is True);store.verify(ident,rollback=True);db.commit();store.verify(ident);require(lease() is True)
        created=cls(store,cycle,lease,ident,token);created.d1_path=d1_path
        return created
    def _check(self,data):
        m,fence,state,*_=data
        require(state=='ACTIVE' and fence==j.sha(self.fence.encode()) and
                j.pack(m)==j.pack({'plan':plan(self.cycle),'before':self.cycle.prior.baseline,'identity':self.ident}))
    @contextmanager
    def _tx(self):
        require(os.getpid()==self.pid and not self.halted and self.lease() is True)
        with self.store.connection(self.ident,readonly=False) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                data=audit(db);self._check(data);self.store.prepare_write(db,self.ident)
                yield db,data
                require(self.lease() is True);self.store.verify(self.ident,rollback=True);db.commit();self.store.verify(self.ident);require(self.lease() is True)
            except BaseException:
                db.rollback();raise
    def _latest_read(self,role):
        """Protected caller owns guard; no raw scope supplied by an actor."""
        require(os.getpid()==self.pid and not self.halted and self.lease() is True)
        with self.store.connection(self.ident,readonly=True) as db:
            db.execute('BEGIN');data=audit(db);self._check(data)
            _,_,_,_,issues,rows,pending,_=data;n=len(rows)
            require(not pending and n not in issues and rows and expected(n)==(role,'put_memory')
                    and rows[-1][0]['parameter']['action']=='read_memory')
            claim,result=rows[-1];scope=r.validate_own_memory_receipt(self.cycle,role,claim['parameter'],result)
            self.store.verify(self.ident);require(self.lease() is True)
            return claim,result,scope
    def recover_and_issue(self,role):
        """Durable causal bridge: settled signed own read -> actual D1 RO ->
        persisted prospective challenge/lookup binding -> release source bytes.
        No actor-provided scope or raw source; no cached-source fallback.
        """
        try:
            with self.guard:
                claim,result,scope=self._latest_read(role)
                require(role not in self._delivered)
                def authorized(s):
                    a,b,c=self._latest_read(role)
                    return s==scope==c and j.pack(a)==j.pack(claim) and j.pack(b)==j.pack(result)
                source=r.resolve_own_memory(self.cycle,role,claim['parameter'],result,d1_path=self.d1_path,
                                            lease=self.lease,authorize=authorized)
                with self._tx() as (db,data):
                    m,_,_,chain,issues,rows,pending,_=data;n=len(rows)
                    require(not pending and n not in issues and expected(n)==(role,'put_memory')
                            and j.pack(rows[-1])==j.pack((claim,result)))
                    ch=self.cycle.challenge(role,now())
                    stamp=p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))
                    require(p.assessment.utc(datetime.fromisoformat(ch['issued_at']))>=stamp)
                    proof={'challenge':ch,'lookup':lookup_binding(self.cycle.id,role,claim,result)}
                    raw=j.pack(proof);pin=digest([j.sha(j.pack(m)),chain,n,ch['assessment_id'],j.sha(raw)])
                    db.execute('INSERT INTO issue VALUES(?,?,?,?)',(n,ch['assessment_id'],raw,pin))
                    db.execute('UPDATE control SET orphan_issue_pin=? WHERE slot=1',(pin,))
                require(self.lease() is True)
                self._delivered[role]=(ch,source)
                require(self.lease() is True)
                return source,ch
        except Exception:self.halted=True;raise PermissionError('D2_STOP_RECONCILE_ONLY') from None
    def _claim(self,parameter,role,attempt):
        with self._tx() as (db,data):
            _,_,_,chain,issues,rows,pending,_=data;n=len(rows);rr,op=expected(n)
            require(not pending and rr==role)
            ch=answer=source=None
            if op=='put_memory':
                require(type(attempt) is tuple and len(attempt)==2 and n in issues and role in self._delivered)
                ch,ar=attempt;prior_ch,sr=self._delivered[role]
                require(j.pack(ch)==j.pack(issues[n]['challenge'])==j.pack(prior_ch))
                _,args=r.verify_retention(self.cycle,role,ch,ar,sr,parameter,now=now(),used_ids=used_ids(self.cycle,rows))
                answer=ar.decode();source=sr.decode()
            else:require(attempt is None and n not in issues);args={}
            p._scope(self.cycle,role,parameter,op,args)
            raw=j.pack({'ordinal':n,'role':role,'parameter':parameter,'challenge':ch,'answer':answer,'source':source})
            j.persist_claim(db,chain,n,parameter,raw)
            if ch is not None:db.execute('UPDATE control SET orphan_issue_pin=NULL WHERE slot=1')
        return n
    def _settle(self,n,captured):
        with self._tx() as (db,data):
            _,_,_,_,_,rows,pending,_=data
            require(pending and n==len(rows)-1 and type(captured) is dict and captured.keys()=={'parameter','result'})
            claim,_=rows[-1];q,result=captured['parameter'],captured['result']
            require(j.pack(q)==j.pack(claim['parameter']))
            previous=None if n==0 else p.assessment.utc(datetime.fromisoformat(rows[-2][1]['receipt']['recorded_at']))
            verify_op(self.cycle,claim,result,previous,used_ids(self.cycle,rows[:-1]))
            require(all(res['receipt']['receipt_id']!=result['receipt']['receipt_id'] for _,res in rows[:-1]))
            cp=db.execute('SELECT claim_hash FROM operation WHERE ordinal=?',(n,)).fetchone()[0]
            raw=j.pack(result);rh=j.sha(raw);chain=digest([cp,rh])
            require(db.execute('UPDATE operation SET result=?,result_hash=?,chain=? WHERE ordinal=? AND result IS NULL',
                               (raw,rh,chain,n)).rowcount==1)
            db.execute('UPDATE control SET chain=? WHERE slot=1',(chain,))
    def perform(self,broker,request,role,attempt=None):
        with self.guard:
            claimed=[]
            def admit(q):
                claimed.append(self._claim(q,role,attempt));require(self.lease() is True);self.store.verify(self.ident);return True
            try:
                require(os.getpid()==self.pid and not self.halted and self.lease() is True)
                captured=capture_once(broker,request,admit)
                require(len(claimed)==1);self._settle(claimed[0],captured)
                if captured['parameter']['action']=='put_memory':self._delivered.pop(role)
                require(self.lease() is True)
                return captured
            except Exception:
                # Pending or settled-but-uncertain state fences any restart.
                self.halted=True;raise PermissionError('D2_STOP_RECONCILE_ONLY') from None
    def finish(self,after):
        try:
            with self.guard,self._tx() as (db,data):
                m,_,_,chain,issues,rows,pending,_=data
                require(len(rows)==TOTAL and len(issues)==9 and not pending)
                summary=verify_delta(self.cycle,m['before'],after,rows,issues);raw=j.pack(summary)
                db.execute("UPDATE control SET state='COMPLETE',summary=?,summary_hash=? WHERE slot=1",(raw,digest([chain,j.sha(raw)])))
            return summary
        except Exception:self.halted=True;raise PermissionError('D2_STOP_RECONCILE_ONLY') from None
