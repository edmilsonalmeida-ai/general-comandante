"""Separate continuation ledger: 2 carried historical effects, 34 new.
No reopening for effect execution. Requires reviewed native storage, actual
lease, trusted reconciled evidence and verified signer before source release.
"""
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from secrets import token_hex
import os,threading,re
from core import p2_journal35 as j,p2_delivery35 as p,p2_retention35 as r,p2_retention_journal35 as d
from core import p2_retention_reconcile35 as x
from core.p2_capture35 import capture_once
from core.colony_postgres_broker import canonical
from core.ring9_runtime import ROLES,digest,require
from core.colony_content_resolver35 import resolve_content

DOMAIN='general35-d2-carry-forward-v1'
POSSESSION='general35-d2-carry-signer-v1'
def carry_plan(cycle,pg_current,pg_read,opaque):
    rec=pg_read['receipt']
    return digest({'domain':DOMAIN,'cycle':cycle.id,'original_chain':x.D2_CHAIN,'original_file':x.D2_FILE,
                   'original_identity':x.D2_ID,'current':digest(pg_current),'read_request':rec['request_sha256'],
                   'read_result':rec['result_sha256'],'read_receipt':rec['receipt_id'],
                   'opaque':{role:sorted(opaque[role]) for role in ROLES}})
def possession_challenge(cycle,pg_current,pg_read,opaque,nonce):
    rec=pg_read['receipt'];role=ROLES[0]
    require(type(nonce) is str and re.fullmatch('[a-f0-9]{64}',nonce))
    return {'domain':POSSESSION,'cycle':cycle.id,'role':role,'actor':cycle.ring.member(role),
            'session':cycle.sessions[role],'nonce':nonce,'plan_sha256':carry_plan(cycle,pg_current,pg_read,opaque),
            'request_sha256':rec['request_sha256'],'result_sha256':rec['result_sha256'],'receipt_id':rec['receipt_id']}
def verify_possession(cycle,pg_current,pg_read,opaque,challenge,proof,public):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    require(type(challenge) is dict and challenge==possession_challenge(cycle,pg_current,pg_read,opaque,challenge['nonce'])
            and type(proof) is dict and set(proof)=={'challenge','signature'} and proof['challenge']==challenge
            and type(proof['signature']) is str and re.fullmatch('[a-f0-9]{128}',proof['signature'])
            and type(public) is str and re.fullmatch('[a-f0-9]{64}',public))
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(public)).verify(bytes.fromhex(proof['signature']),canonical(challenge))
    return digest({'challenge':challenge,'signature':proof['signature'],'public':public})

def record(claim,result):
    return [j.sha(j.pack(claim)),j.sha(j.pack(result))]
def timestamp(result):
    return p.assessment.utc(datetime.fromisoformat(result['receipt']['recorded_at']))

def verify_op(cycle,claim,result,previous,used,opaque):
    role=claim['role'];n=claim['ordinal'];rr,op=d.expected(n);q=claim['parameter']
    require(role==rr)
    if op=='read_memory':
        x.verify_read(cycle,role,q,result,opaque[role])
    else:
        d.verify_op(cycle,claim,result,previous,used)
    stamp=timestamp(result)
    require(q['issued']<=int(stamp.timestamp())<q['expires'] and stamp>=r.NOT_BEFORE
            and (previous is None or stamp>=previous))
    return stamp

def verify_final(cycle,before,after,rows,issues,opaque):
    """Composite proof against original pre-D2 baseline, not a fresh 36-op run."""
    require(j.pack(before)==j.pack(cycle.prior.baseline)
            and type(after) is dict and after.keys()==before.keys() and len(rows)==36
            and all(after[k]==before[k] for k in ('seal','old_receipt_count','old_receipt_digest')))
    extra={}
    for k in p.BASE:
        old,new=p._index(k,before[k]),p._index(k,after[k])
        require(all(i in new and canonical(new[i])==canonical(v) for i,v in old.items()))
        extra[k]=[v for i,v in new.items() if i not in old]
        require(len(extra[k])==r.D2_DELTA[k])
    require(type(issues) is dict and issues.keys()=={n for n in range(36) if n%4==2})
    require(len({q['parameter']['nonce'] for q,_ in rows})==36)
    used=cycle.prior.used;receipts=[];memory={};previous=None
    for n,(claim,result) in enumerate(rows):
        require(claim['ordinal']==n and result is not None)
        if n in issues:
            proof=issues[n]
            require(type(proof) is dict and proof.keys()=={'challenge','lookup'}
                    and j.pack(proof['challenge'])==j.pack(claim['challenge'])
                    and proof['lookup']==d.lookup_binding(cycle.id,claim['role'],*rows[n-1]))
        previous=verify_op(cycle,claim,result,previous,used,opaque)
        receipts.append(result['receipt'])
        if claim['challenge'] is not None:
            used|={claim['challenge']['assessment_id']}
            role=claim['role'];args=claim['parameter']['args']
            row={'agent_id':cycle.ring.member(role),'key':args['key'],'version':1,'ref':args['value']}
            memory[(row['agent_id'],row['key'],1)]=row
    require(len(used)==27 and len({q['request_sha256'] for q in receipts})==36)
    p._same_index(p._index('sessions',extra['sessions']),{cycle.sessions[role]:{'session_id':cycle.sessions[role],'agent_id':cycle.ring.member(role),'closed':True} for role in ROLES})
    p._same_index(p._index('receipts',extra['receipts']),p._index('receipts',receipts))
    p._same_index(p._index('memories',extra['memories']),memory)
    return {'status':'P2_D2_CARRY_COMPOSITE_MATCH','generation':2,**r.D2_DELTA,
            'carried_receipts':2,'newly_executed_receipts':34,'retention_assessments':9,
            'receipt_set_digest':digest(sorted(receipts,key=lambda v:v['receipt_id'])),
            'memory_backed_retention_proven':True,'unaided_recall_proven':False,
            'semantic_learning_proven':False,'plugins_proven':False,'global_homologation':False}

class CarryLedger:
    def __init__(self,store,cycle,lease,ident,fence,manifest,opaque,original_verify,d1_path):
        self.store,self.cycle,self.lease,self.ident,self.fence=store,cycle,lease,ident,fence
        self.manifest=manifest;self.opaque=opaque;self.original_verify=original_verify;self.d1_path=d1_path
        self.pid=os.getpid();self.halted=False;self.guard=threading.Lock();self._delivered={}
    def _guard(self):
        require(os.getpid()==self.pid and not self.halted and self.lease() is True and self.original_verify() is True)
    @classmethod
    def create(cls,store,cycle,original,pg_current,pg_read,pg_nonce,opaque,lease,original_verify,d1_path,challenge,proof,public):
        """Only a new file, carrying existing read evidence without dispatch."""
        require(type(opaque) is dict and set(opaque)==set(ROLES)
                and all(type(v) is frozenset for v in opaque.values())
                and lease() is True and original_verify() is True)
        # The native caller already verified file/identity against these exact pins.
        result=x.reconcile(cycle,original,x.D2_ID,x.D2_FILE,pg_current,pg_read,pg_nonce,opaque[ROLES[0]])
        require(result['status']=='D2_PENDING_READ_EXACT_MATCH' and result['recovery_authorized'] is False)
        possession=verify_possession(cycle,pg_current,pg_read,opaque,challenge,proof,public)
        m,_,_,_,_,rows,_,_=original
        carried=[(rows[0][0],rows[0][1]),(rows[1][0],pg_read)]
        identity=store.allocate();require(lease() is True and original_verify() is True)
        # Domain and every original byte-hash bind the new chain; retained records
        # are evidence copies, not new effect claims or new PG receipts.
        witness={'domain':DOMAIN,'admission':result,'carried':[record(*v) for v in carried],
                 'opaque':{role:sorted(opaque[role]) for role in ROLES},'pg_before_carry_sha256':digest(pg_current),
                 'possession_sha256':possession,'plan_sha256':challenge['plan_sha256']}
        manifest={'plan':d.plan(cycle),'before':cycle.prior.baseline,'identity':identity,'carry':witness}
        fence=token_hex(32);pin=j.sha(j.pack(manifest));fp=j.sha(fence.encode())
        chain=digest(['p2-retention-journal-v1',pin,fp])
        with store.connection(identity,readonly=False) as db:
            db.executescript('BEGIN IMMEDIATE;'+j.SCHEMA)
            store.prepare_write(db,identity)
            db.execute('INSERT INTO control VALUES(1,?,?,?,?,?,NULL,NULL,NULL)',(j.pack(manifest),pin,fp,'ACTIVE',chain))
            for n,(claim,res) in enumerate(carried):
                q=claim['parameter'];raw=j.pack(claim)
                j.persist_claim(db,chain,n,q,raw);cp=digest([chain,j.sha(raw)])
                rr=j.pack(res);rp=j.sha(rr);chain=digest([cp,rp])
                require(db.execute('UPDATE operation SET result=?,result_hash=?,chain=? WHERE ordinal=? AND result IS NULL',(rr,rp,chain,n)).rowcount==1)
            db.execute('UPDATE control SET chain=? WHERE slot=1',(chain,))
            require(lease() is True and original_verify() is True);store.verify(identity,rollback=True)
            db.commit();store.verify(identity);require(lease() is True and original_verify() is True)
        out=cls(store,cycle,lease,identity,fence,j.pack(manifest),{k:frozenset(v) for k,v in opaque.items()},original_verify,d1_path)
        with out.ro() as data: require(len(data[5])==2 and not data[6])
        return out
    def _check(self,data):
        m,fence,state,_,_,rows,*_=data
        require(state=='ACTIVE' and fence==j.sha(self.fence.encode()) and j.pack(m)==self.manifest
                and len(rows)>=2 and all(res is not None for _,res in rows[:2])
                and [record(*row) for row in rows[:2]]==m['carry']['carried'])
    @contextmanager
    def ro(self):
        self._guard()
        with self.store.connection(self.ident,readonly=True) as db:
            db.execute('BEGIN');data=d.audit(db);self._check(data);yield data
            self.store.verify(self.ident);self._guard()
    @contextmanager
    def _tx(self):
        self._guard()
        with self.store.connection(self.ident,readonly=False) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                data=d.audit(db);self._check(data);self.store.prepare_write(db,self.ident)
                yield db,data;self._guard();self.store.verify(self.ident,rollback=True)
                db.commit();self.store.verify(self.ident);self._guard()
            except BaseException:
                db.rollback();raise
    def latest(self,role):
        with self.ro() as data:
            _,_,_,_,issues,rows,pending,_=data;n=len(rows)
            require(not pending and n not in issues and d.expected(n)==(role,'put_memory'))
            claim,result=rows[-1];require(claim['parameter']['action']=='read_memory')
            scope,_=x.verify_read(self.cycle,role,claim['parameter'],result,self.opaque[role])
            return claim,result,scope
    def recover_and_issue(self,role):
        """Caller must first verify fresh signer possession for carried role."""
        try:
            with self.guard:
                claim,result,scope=self.latest(role);require(role not in self._delivered)
                def authorized(s):
                    a,b,c=self.latest(role);return s==c==scope and j.pack(a)==j.pack(claim) and j.pack(b)==j.pack(result)
                source=resolve_content(scope,authorized,lambda s:r._read_scoped_source(self.d1_path,self.cycle,role,s,self.lease))
                with self._tx() as (db,data):
                    m,_,_,chain,issues,rows,pending,_=data;n=len(rows)
                    require(not pending and n not in issues and d.expected(n)==(role,'put_memory') and j.pack(rows[-1])==j.pack((claim,result)))
                    ch=self.cycle.challenge(role,d.now());require(p.assessment.utc(datetime.fromisoformat(ch['issued_at']))>=timestamp(result))
                    proof={'challenge':ch,'lookup':d.lookup_binding(self.cycle.id,role,claim,result)}
                    raw=j.pack(proof);pin=digest([j.sha(j.pack(m)),chain,n,ch['assessment_id'],j.sha(raw)])
                    db.execute('INSERT INTO issue VALUES(?,?,?,?)',(n,ch['assessment_id'],raw,pin))
                    db.execute('UPDATE control SET orphan_issue_pin=? WHERE slot=1',(pin,))
                self._guard();self._delivered[role]=(ch,source);self._guard();return source,ch
        except Exception:self.halted=True;raise PermissionError('D2_CARRY_STOP_RECONCILE_ONLY') from None
    def _claim(self,parameter,role,attempt):
        with self._tx() as (db,data):
            _,_,_,chain,issues,rows,pending,_=data;n=len(rows);rr,op=d.expected(n)
            require(n>=2 and not pending and rr==role)
            ch=answer=source=None
            if op=='put_memory':
                require(type(attempt) is tuple and len(attempt)==2 and n in issues and role in self._delivered)
                ch,ar=attempt;prior_ch,sr=self._delivered[role]
                require(j.pack(ch)==j.pack(issues[n]['challenge'])==j.pack(prior_ch))
                _,args=r.verify_retention(self.cycle,role,ch,ar,sr,parameter,now=d.now(),used_ids=d.used_ids(self.cycle,rows))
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
            verify_op(self.cycle,claim,result,timestamp(rows[-2][1]),d.used_ids(self.cycle,rows[:-1]),self.opaque)
            require(all(res['receipt']['receipt_id']!=result['receipt']['receipt_id'] for _,res in rows[:-1]))
            cp=db.execute('SELECT claim_hash FROM operation WHERE ordinal=?',(n,)).fetchone()[0]
            raw=j.pack(result);rh=j.sha(raw);chain=digest([cp,rh])
            require(db.execute('UPDATE operation SET result=?,result_hash=?,chain=? WHERE ordinal=? AND result IS NULL',(raw,rh,chain,n)).rowcount==1)
            db.execute('UPDATE control SET chain=? WHERE slot=1',(chain,))
    def perform(self,broker,request,role,attempt=None):
        with self.guard:
            claimed=[]
            def admit(q):
                claimed.append(self._claim(q,role,attempt));self._guard();self.store.verify(self.ident);return True
            try:
                self._guard();captured=capture_once(broker,request,admit);require(len(claimed)==1)
                self._settle(claimed[0],captured)
                if captured['parameter']['action']=='put_memory':self._delivered.pop(role)
                self._guard();return captured
            except Exception:self.halted=True;raise PermissionError('D2_CARRY_STOP_RECONCILE_ONLY') from None
    def finish(self,after):
        try:
            with self.guard,self._tx() as (db,data):
                _,_,_,chain,issues,rows,pending,_=data
                require(len(rows)==36 and len(issues)==9 and not pending)
                result=verify_final(self.cycle,self.cycle.prior.baseline,after,rows,issues,self.opaque)
                raw=j.pack(result);db.execute('UPDATE control SET state=?,summary=?,summary_hash=? WHERE slot=1',('COMPLETE',raw,digest([chain,j.sha(raw)])))
            return result
        except Exception:self.halted=True;raise PermissionError('D2_CARRY_STOP_RECONCILE_ONLY') from None
