"""Focused synthetic contract tests, no native Windows or PostgreSQL."""
import json,unittest
from contextlib import contextmanager
from types import SimpleNamespace
from hashlib import sha256
from unittest.mock import patch
from core import p2_retention_carry_host35 as h
from core import p2_retention_reconcile35 as rec
from core.ring9_runtime import ROLES,digest

class Result:
    def __init__(self,rows):self.rows=rows
    def fetchall(self):return self.rows
    def fetchone(self):return self.rows[0]

class FixtureConnection:
    def __init__(self):
        self.info=SimpleNamespace(user='general35_host',dbname='general_lab',port=5432,host='fixture.neon.tech')
        self.pgconn=SimpleNamespace(ssl_in_use=True)
        self.autocommit=True;self.pid=501;self.lock=True;self.role='general35_host';self.log=[]
        self.identity_ok=True;self.readonly=True;self.in_tx=False
        self.actors={r:'fixture-'+r for r in ROLES};self.entries={
            a:SimpleNamespace(agent_id=a,role=r,status='BOUND',memory_ref='memory-'+r) for r,a in self.actors.items()}
        self.broker=SimpleNamespace(registry=SimpleNamespace(get=lambda a:self.entries[a]))
        self.cycle=SimpleNamespace(ring=SimpleNamespace(member=lambda r:self.actors[r]),
                                   sessions={r:'session-'+r for r in ROLES})
        self.actor=self.actors[ROLES[0]]
        self.prefix=digest([self.actor,self.entries[self.actor].memory_ref])+'/'
        self.historical={a:[] for a in self.actors.values()}
        for role in ROLES[:2]:
            a=self.actors[role]
            self.historical[a]=[([f'legacy-{i}',1,{'ref':f'opaque-{i}' if i<2 else 'sha256:'+'a'*64}],a,a)
                                   for i in range(6)]
        rows=[z[0] for z in self.historical[self.actor]]+[['target',1,{'ref':'sha256:'+'b'*64}]]
        self.raw=json.dumps(rows,ensure_ascii=True,sort_keys=True)
        self.receipt={'result_sha256':sha256(self.raw.encode()).hexdigest()}
        self.nonce='c'*48
        self.q={'actor':self.actor,'space':self.prefix[:-1],'session':self.cycle.sessions[ROLES[0]],
                'action':'read_memory','generation':2,'request_sha256':'d'*64,'nonce':self.nonce}
    @contextmanager
    def transaction(self):
        assert not self.in_tx
        self.in_tx=True
        try:yield
        finally:self.in_tx=False;self.role='general35_host'
    def execute(self,sql,args=None):
        self.log.append((sql,args))
        if sql==h.SESSION_IDENTITY:return Result([(self.pid,self.identity_ok)])
        if sql==h.LOCK_QUERY:return Result([(self.lock,)])
        assert self.in_tx,sql
        if sql.startswith('SET TRANSACTION'):
            assert sql=='SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'
        elif sql.startswith('SET LOCAL ROLE '):self.role=sql.split()[-1]
        elif sql.startswith('SET LOCAL '):pass
        elif sql=='SHOW transaction_read_only':return Result([('on' if self.readonly else 'off',)])
        elif sql==h.ROLE_QUERY:return Result([(self.role=='general35_broker',)])
        elif sql=='SELECT current_user=%s':return Result([(args==(self.role,),)])
        elif sql==h.PENDING_RECEIPT:
            assert self.role=='general35_broker' and args==(self.actor,self.q['session'],self.q['request_sha256'])
            return Result([(self.receipt,self.nonce)])
        elif sql==h.GEN1_ROWS:
            a,prefix=args;r=self.entries[a].role
            assert self.role=='general35_'+r and prefix==digest([a,self.entries[a].memory_ref])+'/'
            return Result(self.historical[a])
        elif sql==h.MEMORY_TEXT:
            assert self.role=='general35_'+ROLES[0] and args==(self.actor,self.prefix)
            return Result([(self.raw,)])
        else:raise AssertionError("Unexpected SQL")
        return Result([])

class CarryScopeTests(unittest.TestCase):
    def test_scope_and_opaque_map(self):
        c=FixtureConnection()
        result,nonce,allow=h._read_pg(c,c.broker,c.cycle,c.q,lambda:True)
        self.assertEqual(result['result_text'],c.raw)
        self.assertEqual(nonce,c.nonce)
        self.assertEqual(set(allow),set(ROLES))
        self.assertEqual(allow[ROLES[0]],frozenset(rec.legacy_pin(row) for row,_,_ in c.historical[c.actor][:2]))
        self.assertEqual([len(allow[r]) for r in ROLES],[2,2,0,0,0,0,0,0,0])
        with self.assertRaises(TypeError):allow[ROLES[0]]=frozenset()
        self.assertNotIn('dispatch', '\\n'.join(q for q,_ in c.log))
        self.assertFalse(c.in_tx)
    def test_no_other_scope_or_nonce(self):
        for key,value in [('space','f'*64),('actor','other'),('session','wrong'),('action','put_memory'),('generation',1),('nonce','e'*48)]:
            c=FixtureConnection()
            with self.subTest(key=key),self.assertRaises(PermissionError):
                h._read_pg(c,c.broker,c.cycle,{**c.q,key:value},lambda:True)
    def test_invalid_history_or_result_not_accepted(self):
        for mutate in (lambda c:c.historical[c.actor].pop(),
                       lambda c:c.historical[c.actor].__setitem__(0,(['x',1,{'ref':'bad with spaces'}],c.actor,c.actor)),
                       lambda c:c.historical[c.actor].__setitem__(0,(['x',1,{'ref':'opaque'}],c.actor,'other')),
                       lambda c:setattr(c,'raw',c.raw+' '),
                       lambda c:setattr(c,'readonly',False)):
            c=FixtureConnection();mutate(c)
            with self.assertRaises((PermissionError,ValueError)):h._read_pg(c,c.broker,c.cycle,c.q,lambda:True)
    def test_lease_is_independent_real_connection_probe(self):
        c=FixtureConnection()
        with patch.object(h,'HOST_PIN',sha256(c.info.host.encode()).hexdigest()):
            guard=h._lease_guard(c,lambda:True);self.assertTrue(guard())
            c.pid+=1;self.assertFalse(guard());c.pid-=1
            c.lock=False;self.assertFalse(guard());c.lock=True
            c.identity_ok=False;self.assertFalse(guard())
        c=FixtureConnection()
        with patch.object(h,'HOST_PIN',sha256(c.info.host.encode()).hexdigest()):
            c.pgconn.ssl_in_use=False
            with self.assertRaises(PermissionError):h._lease_guard(c,lambda:True)
    def test_receipt_scope_ro_lease_loss(self):
        c=FixtureConnection();calls=[True,False]
        with self.assertRaises(PermissionError):h._read_pg(c,c.broker,c.cycle,c.q,lambda:calls.pop(0))
    def test_opaque_not_self_authorized(self):
        actor='fixture'
        with self.assertRaises(PermissionError):h._opaque_rows([(['k',1,{'ref':'legacy'}],actor,'another')],actor)
        with self.assertRaises(PermissionError):h._opaque_rows([(['k',1,{'ref':'legacy'}],actor,actor)]*2,actor)
        self.assertEqual(h._opaque_rows([(['k',1,{'ref':'sha256:'+'0'*64}],actor,actor)],actor),frozenset())
