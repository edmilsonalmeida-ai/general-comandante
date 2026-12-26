"""Disposable native PostgreSQL test; synthetic identities only, no live URL or secrets."""
import os, subprocess, tempfile, unittest, queue, threading
from contextlib import contextmanager
from unittest.mock import patch
from pathlib import Path
from uuid import uuid4
import test_general35_expand_owner as fixture
from scripts import general35_expand_owner as g
from core.colony_postgres_broker import Authenticator, Binding, Broker, sign, canonical
from core.colony_registry import ColonyRegistry
from core.ring9_runtime import ROLES, Ring, EXPECTED, execute_plan, worker, send_frame, recv_frame
from core.ring9_host_readback import HostReadback
from core.ring9_actor_session import serve
from core.ring9_host_session import coordinate
from test_general35_expand_owner_native import ROOT, PINS

class NativeRing(unittest.TestCase):
    def test_ring(self):
        import hashlib, psycopg
        self.assertTrue(os.getuid() > 0)
        self.assertFalse(any(k.upper().startswith('PG') for k in os.environ))
        bin = Path(os.environ['GENERAL35_TEST_PG_BIN']).resolve(strict=True)
        f=fixture.Test(); f.setUp(); self.addCleanup(f.doCleanups)
        with tempfile.TemporaryDirectory(prefix='g35ring9-fixture-') as path:
            data=Path(path)/'data'
            def pg(tool,*args):
                subprocess.run([str(bin/tool),*map(str,args)],env={'PATH':'/usr/bin:/bin','LANG':'C'},timeout=40,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
            pg('initdb','-D',data,'-U','postgres','--auth-local=trust','--auth-host=reject','--no-locale','-E','UTF8')
            pg('pg_ctl','-D',data,'-l',Path(path)/'log','-o',f"-k {path} -c listen_addresses='' -c unix_socket_permissions=0700",'-w','start')
            try:
                def connect(user,dbname='general_lab',**kwargs):
                    return psycopg.connect(host=path,port=5432,dbname=dbname,user=user,connect_timeout=5,**kwargs)
                with connect('postgres','postgres',autocommit=True) as db:db.execute('CREATE DATABASE general_lab')
                with connect('postgres',autocommit=True) as db:
                    for name,pin in PINS.items():
                        raw=(ROOT/name).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),pin);db.execute(raw.decode())
                    with db.transaction():
                        db.execute('INSERT INTO general_colony35.broker_epoch(generation,epoch,seal) VALUES (1,%s,%s)',(g.review.EPOCH,f.old['seal']))
                        for actor,row in f.old['principals'].items():
                            db.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",(actor,row[0]))
                            db.execute('INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,%s,%s)',(actor,row[0]))
                    def broker(p):
                        rg=ColonyRegistry(p['manifest'],inventory_path=f.inventory)
                        auth=Authenticator({a:bytes.fromhex(row[1]) for a,row in p['principals'].items()},audience=g.review.AUDIENCE,epoch=p['epoch'],generation=p['generation'],manifest_digest=rg.digest)
                        return Broker(lambda:connect('general35_host'),auth,rg,{e.agent_id:Binding(e.agent_id,'general35_'+e.role,e.runtime_binding) for e in rg.list_agents()})
                    # Historical fixture is created with the existing signed API, not fabricated rows.
                    old=broker(f.old); pair={r:f.pins[r]['actor'] for r in ('general','micelio')}; sessions={r:str(uuid4()) for r in pair}
                    def run(r,op,**args):return old.execute(sign(f.keys[r],old.seal,pair[r],sessions[r],op,args))
                    for r in pair:
                        run(r,'open')
                        for i in range(6):run(r,'put_memory',key=f'fixture-{i}',version=1,value='ref')
                    for _ in range(2):
                        q,a=str(uuid4()),str(uuid4());run('general','send',peer=pair['micelio'],message_id=q,value='q')
                        run('micelio','reply',peer=pair['general'],message_id=a,reply_to=q,value='a');run('general','ack',message_id=a);run('micelio','ack',message_id=q)
                    for r in pair:run(r,'close')
                    for i in range(11):
                        r='general' if i%2==0 else 'micelio';sessions[r]=str(uuid4());run(r,'open')
                        for _ in range(3 if i<9 else 2):run(r,'read_memory')
                        run(r,'close')
                    with db.transaction():
                        db.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED');db.execute('SET TRANSACTION READ ONLY')
                        db.execute('SET LOCAL search_path TO pg_catalog, pg_temp');db.execute("SET LOCAL TIME ZONE 'UTC'")
                        schema_pin=g.schema_fingerprint(db);snapshot=db.execute(g.SNAPSHOT_SQL).fetchone()[0]
                    self.assertEqual({k:r[0] for k,r in snapshot.items()},g.COUNTS)
                    args=dict(read_private=f.read,epoch=f.epoch,proposal_pin=f.proposalpin,snapshot_pin=g.review.digest(snapshot),schema_pin=schema_pin,inventory=f.inventory)
                    self.assertEqual(g.rotate(db,invoke_private=f.invoke,confirmed=True,**args)['members_verified'],9)
                    new=broker(f.new); ring=Ring(new.seal,{r:f.pins[r]['actor'] for r in ROLES})
                    @contextmanager
                    def channel(role,phase,session):
                        to_host,to_worker=queue.Queue(),queue.Queue(); errors=[]
                        def invoke():
                            try:
                                serve(ring,role,phase,session,f.keys[role],lambda n:to_worker.get(timeout=8),to_host.put)
                            except BaseException as exc:errors.append(exc)
                        thread=threading.Thread(target=invoke,daemon=True);thread.start()
                        try:yield (lambda n:to_host.get(timeout=8),to_worker.put)
                        finally:thread.join(10)
                        self.assertFalse(thread.is_alive())
                        if errors:raise errors[0]
                    def readback():
                        # Independent disposable-owner connection, read-only, UTC. Full DB rows,
                        # not the host's returned receipt list. This owner is NOT the real LAB owner.
                        with connect('postgres',autocommit=True) as audit, audit.transaction():
                            audit.execute('SET TRANSACTION READ ONLY');audit.execute("SET LOCAL TIME ZONE 'UTC'")
                            audit.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
                            count, oldhash=audit.execute("""SELECT count(*), encode(sha256(convert_to(coalesce(string_agg(encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex'),'' ORDER BY r.receipt_id),''),'UTF8')),'hex') FROM general_colony35.broker_receipt r WHERE generation=1""").fetchone()
                            self.assertEqual(audit.execute('SELECT receipt_count,receipt_digest FROM general_colony35.rotation_receipt_seal WHERE generation=1 AND next_generation=2').fetchone(),(count,oldhash))
                            def rows(sql):return [r[0] for r in audit.execute(sql).fetchall()]
                            return dict(seal=audit.execute('SELECT seal FROM general_colony35.broker_epoch WHERE generation=2').fetchone()[0],old_receipt_count=count,old_receipt_digest=oldhash,
                                sessions=rows("SELECT jsonb_build_object('session_id',session_id,'agent_id',agent_id,'closed',closed_at IS NOT NULL) FROM general_colony35.session WHERE broker_generation=2"),
                                receipts=rows("SELECT to_jsonb(r)-'nonce' FROM general_colony35.broker_receipt r WHERE generation=2"),
                                messages=rows("SELECT jsonb_build_object('message_id',m.message_id,'sender',m.sender,'recipient',m.recipient,'reply_to',m.reply_to,'payload',m.payload) FROM general_colony35.message m JOIN general_colony35.session s ON s.session_id=m.sender_session WHERE s.broker_generation=2"),
                                acks=rows("SELECT jsonb_build_object('message_id',a.message_id,'recipient',a.recipient) FROM general_colony35.ack a JOIN general_colony35.session s ON s.session_id=a.recipient_session WHERE s.broker_generation=2"),
                                memories=rows("SELECT jsonb_build_object('agent_id',m.agent_id,'key',substr(m.memory_key,66),'version',m.version,'ref',m.payload->>'ref') FROM general_colony35.memory m JOIN general_colony35.session s ON s.session_id=m.session_id WHERE s.broker_generation=2"))
                    # Real restricted host role, same connection-level lock as the
                    # existing LAB launcher; comparison against independent owner readback.
                    with connect('general35_host',autocommit=True) as host:
                        class Borrowed:
                            def __init__(self,c):self.c=c
                            def __getattr__(self,k):return getattr(self.c,k)
                            @property
                            def autocommit(self):return self.c.autocommit
                            @autocommit.setter
                            def autocommit(self,v):self.c.autocommit=v
                            def close(self):self.c.autocommit=True
                        new=Broker(lambda:Borrowed(host),new.auth,new.registry,new.bindings)
                        pin=readback()['old_receipt_digest']
                        snapshotter=HostReadback(host,new,ring,expected_old_receipt_digest=pin)
                        with self.assertRaises(PermissionError):snapshotter()
                        with self.assertRaises(PermissionError):coordinate(host,new,ring,channel)
                        host.execute('SELECT pg_advisory_lock(350026,350035)')
                        with self.assertRaises(PermissionError):HostReadback(host,new,ring,expected_old_receipt_digest='0'*64)()
                        def verified_snapshot():
                            own,independent=snapshotter(),readback()
                            for k in own:
                                if isinstance(own[k],list):self.assertEqual(sorted(own[k],key=canonical),sorted(independent[k],key=canonical))
                                else:self.assertEqual(own[k],independent[k])
                            return own
                        # Patch exclusively the synthetic historical pin/owner comparison;
                        # exercise the existing host coordinator and actor endpoints.
                        with patch("core.ring9_host_session.HostReadback",return_value=verified_snapshot):
                            summary=coordinate(host,new,ring,channel)
                        self.assertEqual(summary['status'],'TECHNICAL_READBACK_MATCH')
                        self.assertEqual({k:summary[k] for k in EXPECTED},EXPECTED)
                        self.assertEqual(summary['historical_receipts_preserved'],77)
                        self.assertFalse(summary['global_homologation'])
                        with self.assertRaises(PermissionError):execute_plan(new,ring,channel,lambda:str(uuid4()),verified_snapshot)
                        self.assertEqual(len(verified_snapshot()['receipts']),162)
                    print('GEN2_RING9_NATIVE_FIXTURE_PASS sessions=27 receipts=162 messages=18 acks=18 memories=9 gen1=77 providers=0 host_readback=verified endpoints=verified')
            finally:pg('pg_ctl','-D',data,'-m','fast','-w','stop')
if __name__=='__main__':unittest.main()
