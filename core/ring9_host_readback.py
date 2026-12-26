"""Read-only GEN2 audit via the existing restricted host connection.

No connection creation, credential access, new grants, enrollment, or DB writes.
The trusted caller must hold the already-authorized host advisory lock from the
existing session launcher, and authenticate the registry and executor channels.
"""
from core.ring9_runtime import ROLES, check_binding, require, digest

OLD_RECEIPT_PIN = '8c196a7b52a4ada1011c73ddfc11d6968acac8736b75fc8ed80cd91c96fdcb90'

LOCK_QUERY = """SELECT EXISTS (SELECT FROM pg_catalog.pg_locks WHERE
 locktype='advisory' AND pid=pg_backend_pid() AND classid=350026::oid AND
 objid=350035::oid AND objsubid=2 AND mode='ExclusiveLock' AND granted)"""

ROLE_QUERY = """SELECT session_user='general35_host' AND current_database()='general_lab'
 AND current_user='general35_broker' AND EXISTS (SELECT 1 FROM pg_catalog.pg_roles
 WHERE rolname=session_user AND rolcanlogin AND NOT (rolinherit OR rolsuper OR rolbypassrls
 OR rolcreaterole OR rolcreatedb OR rolreplication))"""

RECEIPT_QUERY = """SELECT count(*), encode(sha256(convert_to(coalesce(string_agg(
 encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex'),'' ORDER BY r.receipt_id),''),'UTF8')),'hex')
 FROM general_colony35.broker_receipt r WHERE generation=1"""

# Each query has a fixed schema and returns private data to the host only. No
# message data or role IDs should be emitted to CI or a public repository.
ROWS = {
 'sessions': "SELECT jsonb_build_object('session_id',session_id,'agent_id',agent_id,'closed',closed_at IS NOT NULL) FROM general_colony35.session WHERE broker_generation=2",
 'receipts': "SELECT to_jsonb(r)-'nonce' FROM general_colony35.broker_receipt r WHERE generation=2",
 'messages': "SELECT jsonb_build_object('message_id',m.message_id,'sender',m.sender,'recipient',m.recipient,'reply_to',m.reply_to,'payload',m.payload) FROM general_colony35.message m JOIN general_colony35.session s ON s.session_id=m.sender_session WHERE s.broker_generation=2",
 'acks': "SELECT jsonb_build_object('message_id',a.message_id,'recipient',a.recipient) FROM general_colony35.ack a JOIN general_colony35.session s ON s.session_id=a.recipient_session WHERE s.broker_generation=2",
}
OLD = {
 'sessions': "SELECT to_jsonb(s) FROM general_colony35.session s WHERE broker_generation=1 ORDER BY s.session_id",
 'messages': "SELECT to_jsonb(m) FROM general_colony35.message m JOIN general_colony35.session s ON s.session_id=m.sender_session WHERE s.broker_generation=1 ORDER BY m.message_id",
 'acks': "SELECT to_jsonb(a) FROM general_colony35.ack a JOIN general_colony35.session s ON s.session_id=a.recipient_session WHERE s.broker_generation=1 ORDER BY a.message_id",
}
MEMORY_NEW = """SELECT jsonb_build_object('agent_id',m.agent_id,'key',substr(m.memory_key,66),'version',m.version,'ref',m.payload->>'ref')
 FROM general_colony35.memory m JOIN general_colony35.session s ON s.session_id=m.session_id WHERE s.broker_generation=2"""
MEMORY_OLD = """SELECT to_jsonb(m) FROM general_colony35.memory m JOIN general_colony35.session s
 ON s.session_id=m.session_id WHERE s.broker_generation=1 ORDER BY m.agent_id,m.memory_key,m.version"""

class HostReadback:
    """One repeatable-read snapshot per call, cycling only existing role scopes.

    Historical private state digest is retained in-memory and must be identical
    after the cycle. The historical receipt pin is fixed to the audited LAB receipt
    (isolated tests provide their own different pin explicitly). A caller must
    not use a newly observed arbitrary value as the actual LAB pin.
    """
    def __init__(self, connection, broker, ring, *, expected_old_receipt_digest=OLD_RECEIPT_PIN):
        check_binding(broker,ring)
        self.connection,self.broker,self.ring=connection,broker,ring
        self.expected_old_receipt_digest=expected_old_receipt_digest
        self._history=None
    def _rows(self, sql):
        return [r[0] for r in self.connection.execute(sql).fetchall()]
    def __call__(self):
        c=self.connection; ring=self.ring
        check_binding(self.broker,ring)
        require(c.autocommit and c.execute(LOCK_QUERY).fetchone()==(True,))
        with c.transaction():
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            c.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
            c.execute("SET LOCAL TIME ZONE 'UTC'")
            c.execute("SET LOCAL lock_timeout TO '5s'")
            c.execute("SET LOCAL statement_timeout TO '15s'")
            c.execute('SET LOCAL ROLE general35_broker')
            require(c.execute(ROLE_QUERY).fetchone()==(True,))
            epochs=c.execute('SELECT generation,epoch,seal FROM general_colony35.broker_epoch ORDER BY generation').fetchall()
            require(len(epochs)==2 and epochs[0][0]==1 and epochs[1]==(2,self.broker.auth.epoch,ring.seal))
            members=c.execute("SELECT m.agent_id,m.principal,i.authority,m.revoked_at FROM general_colony35.broker_member m JOIN general_colony35.identity i USING(agent_id,principal) WHERE m.generation=2").fetchall()
            require(len(members)==9 and set(members)=={(ring.member(role),'general35_'+role,'postgres-role',None) for role in ROLES})
            require(c.execute('SELECT count(*) FROM general_colony35.identity').fetchone()==(9,))
            require(c.execute('SELECT count(*) FROM general_colony35.broker_member WHERE generation=1').fetchone()==(2,))
            count, oldhash=c.execute(RECEIPT_QUERY).fetchone();require(count==77 and oldhash==self.expected_old_receipt_digest)
            old={k:self._rows(sql) for k,sql in OLD.items()}
            require({k:len(v) for k,v in old.items()}=={'sessions':13,'messages':4,'acks':4})
            require(all(r['closed_at'] is not None for r in old['sessions']))
            current={k:self._rows(sql) for k,sql in ROWS.items()}
            current['memories']=[];old['memory']=[]
            for role in ROLES:
                # role is from the fixed, verified enum, never user data.
                c.execute('SET LOCAL ROLE general35_'+role)
                require(c.execute('SELECT current_user=%s',('general35_'+role,)).fetchone()==(True,))
                own=self._rows(MEMORY_NEW);hist=self._rows(MEMORY_OLD)
                require(all(row['agent_id']==ring.member(role) for row in own+hist))
                current['memories'].extend(own);old['memory'].extend(hist)
            require(len(old['memory'])==12)
            history=digest(old)
            if self._history is None:self._history=history
            else:require(history==self._history)
            return {'seal':ring.seal,'old_receipt_count':count,'old_receipt_digest':oldhash,**current}
