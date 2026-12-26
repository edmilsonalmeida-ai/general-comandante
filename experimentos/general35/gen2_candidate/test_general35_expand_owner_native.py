"""Opt-in isolated fixture: no caller URL, secrets, network listener or live DB."""
import os, subprocess,tempfile,unittest,time,contextlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
import test_general35_expand_owner as local
from scripts import general35_expand_owner as g
from core.colony_postgres_broker import Authenticator,Binding,Broker,sign,SETUP,DISPATCH,canonical
from core.colony_registry import ColonyRegistry
ROOT=Path(__file__).resolve().parent/"dependencies/native_fixture"
PINS={"tests/fixtures/colony35_p0.sql":"708a8b789a353a39e62489267f7d023e01ade7fd7c2cda3d7e3a840f9e87503a",
      "sql/general35_send_message.sql":"33c6307a3fc3dae28c9b2544f9a44afa36545bac86da6c8114f42bc3eade6ac1",
      "sql/general35_rotation_guard.sql":"6faed0c3445a956619df30a8cfa7fa62249c6633763cb431f4c9425d3cdc7d92",
      "sql/general35_rotation_audit.sql":"fd04f8b30eb47e413f7672a6e2e0216b93180ff9fc738fbff06299796e93ec7a"}

@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"),"Native isolated PostgreSQL unavailable; not a PASS")
class Native(unittest.TestCase):
    def test_rotation(self):self.scenario(race=False)
    def test_committed_writer_race(self):self.scenario(race=True)
    def scenario(self,*,race):
        import hashlib,psycopg
        self.assertTrue(os.getuid()>0)
        self.assertFalse(any(k.upper().startswith("PG") for k in os.environ))
        bin=Path(os.environ["GENERAL35_TEST_PG_BIN"]).resolve(strict=True)
        f=local.Test();f.setUp();self.addCleanup(f.doCleanups)
        with tempfile.TemporaryDirectory(prefix="g35gen2-fixture-") as path:
            data=Path(path)/"data"
            def pg(tool,*args):
                subprocess.run([str(bin/tool),*map(str,args)],env={"PATH":"/usr/bin:/bin","LANG":"C"},timeout=40,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
            pg("initdb","-D",data,"-U","postgres","--auth-local=trust","--auth-host=reject","--no-locale","-E","UTF8")
            pg("pg_ctl","-D",data,"-l",Path(path)/"log","-o",f"-k {path} -c listen_addresses='' -c unix_socket_permissions=0700","-w","start")
            try:
                def connect(user,dbname="general_lab",**kwargs):
                    return psycopg.connect(host=path,port=5432,dbname=dbname,user=user,connect_timeout=5,**kwargs)
                with connect("postgres","postgres",autocommit=True) as db:db.execute("CREATE DATABASE general_lab")
                with connect("postgres",autocommit=True) as db:
                    for name,pin in PINS.items():
                        raw=(ROOT/name).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),pin);db.execute(raw.decode())
                    with db.transaction():
                        db.execute("INSERT INTO general_colony35.broker_epoch(generation,epoch,seal) VALUES (1,%s,%s)",(g.review.EPOCH,f.old["seal"]))
                        for actor,row in f.old["principals"].items():
                            db.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",(actor,row[0]))
                            db.execute("INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,%s,%s)",(actor,row[0]))
                    def broker(p):
                        rg=ColonyRegistry(p["manifest"],inventory_path=f.inventory)
                        auth=Authenticator({a:bytes.fromhex(row[1]) for a,row in p["principals"].items()},
                                           audience=g.review.AUDIENCE,epoch=p["epoch"],generation=p["generation"],manifest_digest=rg.digest)
                        return Broker(lambda:connect("general35_host"),auth,rg,{e.agent_id:Binding(e.agent_id,"general35_"+e.role,e.runtime_binding) for e in rg.list_agents()})
                    old=broker(f.old);actors={r:f.pins[r]["actor"] for r in ("general","micelio")}
                    sessions={r:str(uuid4()) for r in actors}
                    def run(r,op,**args):return old.execute(sign(f.keys[r],old.seal,actors[r],sessions[r],op,args))
                    for r in actors:
                        run(r,"open")
                        for i in range(6):run(r,"put_memory",key=f"fixture-{i}",version=1,value="ref")
                    for _ in range(2):
                        q,a=str(uuid4()),str(uuid4())
                        run("general","send",peer=actors["micelio"],message_id=q,value="q")
                        run("micelio","reply",peer=actors["general"],message_id=a,reply_to=q,value="a")
                        run("general","ack",message_id=a)
                        run("micelio","ack",message_id=q)
                    for r in actors:run(r,"close")
                    for i in range(11):
                        r="general" if i%2==0 else "micelio";sessions[r]=str(uuid4())
                        run(r,"open")
                        for _ in range(3 if i<9 else 2):run(r,"read_memory")
                        run(r,"close")
                    with db.transaction():
                        db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                        db.execute("SET TRANSACTION READ ONLY")
                        db.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
                        db.execute("SET LOCAL TIME ZONE 'UTC'")
                        schema_pin=g.schema_fingerprint(db)
                        snapshot=db.execute(g.SNAPSHOT_SQL).fetchone()[0]
                    self.assertEqual({k:r[0] for k,r in snapshot.items()},g.COUNTS)
                    if not race:
                        class RollbackDDL(Exception): pass
                        cases=(
                           ('column_definition', ('ALTER TABLE general_colony35.memory ALTER COLUMN version SET DEFAULT 1',)),
                           ('column_definition', ('ALTER TABLE general_colony35.memory ALTER COLUMN payload DROP NOT NULL',)),
                           ('column_definition', ('ALTER TABLE general_colony35.broker_receipt ALTER COLUMN action TYPE varchar(64)',)),
                           ('constraints', ('ALTER TABLE general_colony35.memory DROP CONSTRAINT memory_version_check', 'ALTER TABLE general_colony35.memory ADD CONSTRAINT memory_version_check CHECK (version>=0)')),
                           ('indexes', ('DROP INDEX general_colony35.broker_receipt_actor','CREATE INDEX broker_receipt_actor ON general_colony35.broker_receipt(agent_id,generation)')),
                        )
                        for field, statements in cases:
                            with self.subTest(field=field):
                                with self.assertRaises(RollbackDDL):
                                    with db.transaction():
                                        db.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
                                        db.execute("SET LOCAL TIME ZONE 'UTC'")
                                        original=db.execute(g.SCHEMA_SQL).fetchone()[0]
                                        for stmt in statements: db.execute(stmt)
                                        changed=db.execute(g.SCHEMA_SQL).fetchone()[0]
                                        self.assertNotEqual(changed[field],original[field])
                                        self.assertNotEqual(g.schema_fingerprint(db),schema_pin)
                                        with self.assertRaises(PermissionError): g._guards(db,schema_pin)
                                        raise RollbackDDL()
                                with db.transaction():
                                    db.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
                                    db.execute("SET LOCAL TIME ZONE 'UTC'")
                                    self.assertEqual(g.schema_fingerprint(db),schema_pin)
                    args=dict(read_private=f.read,epoch=f.epoch,proposal_pin=f.proposalpin,snapshot_pin=g.review.digest(snapshot),schema_pin=schema_pin,inventory=f.inventory)
                    if race:
                        # A signed producer commits while rotate is waiting for the
                        # same epoch lock. The locked snapshot must reject it.
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            def rotate_other():
                                with connect("postgres",autocommit=True) as other:
                                    return g.rotate(other,invoke_private=f.invoke,confirmed=True,**args)
                            with connect("general35_host") as held:
                                for statement in SETUP: held.execute(statement)
                                session=str(uuid4())
                                param=old.prepare(sign(f.keys["general"],old.seal,actors["general"],session,"open",{}))
                                old.validate_result(param,held.execute(DISPATCH,(canonical(param).decode(),)).fetchone()[0])
                                future=pool.submit(rotate_other)
                                deadline=time.monotonic()+2
                                while time.monotonic()<deadline:
                                    if db.execute("SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted AND mode='ShareRowExclusiveLock' AND relation='general_colony35.broker_epoch'::regclass)").fetchone()[0]:
                                        break
                                    time.sleep(.02)
                                else:self.fail("No real rotation waiter")
                            # held commit succeeded; count/receipt digest drift
                            # invalidates the approved rotation snapshot.
                            with self.assertRaises(PermissionError):future.result(timeout=8)
                        self.assertEqual(db.execute("SELECT max(generation) FROM general_colony35.broker_epoch").fetchone()[0],1)
                        self.assertEqual(db.execute("SELECT count(*) FROM general_colony35.broker_receipt").fetchone()[0],78)
                        self.assertEqual(db.execute("SELECT count(*) FROM general_colony35.rotation_receipt_seal").fetchone()[0],0)
                        return
                    orig=g._state
                    def reject(*a):
                        orig(*a)
                        if a[3]==2:raise PermissionError("fixture rollback")
                    with patch.object(g,"_state",reject):
                        with self.assertRaises(PermissionError):g.rotate(db,invoke_private=f.invoke,confirmed=True,**args)
                    self.assertEqual(db.execute("SELECT max(generation) FROM general_colony35.broker_epoch").fetchone()[0],1)
                    # Simulate response loss *after* successful physical COMMIT.
                    class LostOwner:
                        def __init__(self,c):self.c=c;self.n=0
                        def __getattr__(self,k):return getattr(self.c,k)
                        @contextlib.contextmanager
                        def transaction(self):
                            self.n+=1
                            with self.c.transaction():yield
                            if self.n==2:raise TimeoutError("fixture lost committed response")
                    with self.assertRaises(TimeoutError):
                        g.rotate(LostOwner(db),invoke_private=f.invoke,confirmed=True,**args)
                    with connect("postgres",autocommit=True) as independent:
                        result=g.inspect_transition(independent,**args)
                    self.assertEqual(result["members_verified"],9)
                    self.assertEqual(g.inspect_transition(db,**args),result)
                    with self.assertRaises(PermissionError):g.rotate(db,invoke_private=f.invoke,confirmed=True,**args)
                    # No real data: verify stale seal rejected and new generation can see prior memory.
                    with self.assertRaises(psycopg.Error):run("general","open")
                    new=broker(f.new)
                    # Nine distinct signers; each sees only own old memory or empty
                    # new namespace. Forged actor with another key must be rejected.
                    for role in f.roles:
                        actor=f.pins[role]["actor"];session=str(uuid4())
                        other=next(r for r in f.roles if r!=role)
                        with self.assertRaises(PermissionError):
                            new.execute(sign(f.keys[other],new.seal,actor,session,"open",{}))
                        def action(op,**kw):return new.execute(sign(f.keys[role],new.seal,actor,session,op,kw))
                        action("open")
                        expected=6 if role in ("general","micelio") else 0
                        self.assertEqual(len(action("read_memory")["data"]),expected)
                        action("put_memory",key="gen2-private",version=1,value=role)
                        rows=action("read_memory")["data"]
                        self.assertEqual(len(rows),expected+1)
                        self.assertEqual([r for r in rows if r[0]=="gen2-private"],[["gen2-private",1,{"ref":role}]])
                        action("close")
            finally:pg("pg_ctl","-D",data,"-m","fast","-w","stop")

if __name__=="__main__":unittest.main()
