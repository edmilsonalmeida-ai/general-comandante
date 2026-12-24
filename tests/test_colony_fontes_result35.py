"""Autonomous public-task result journal tests. No provider calls."""
import json, os, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from core.colony_fontes44 import ColonyTools, reservation
from core.colony_fontes_result35 import DurablePublicTools, PublicResultJournal, AutonomyRefused
from core.colony_postgres_broker import sign
from general_executor.tools_registry44 import TOOLS
import test_colony_fontes44 as fixture
import test_broker35_authenticated as auth
import test_broker35_native as native

NAME="ibge_municipality_get"
ARGS={"municipality":5107040}
OUTPUT={"ok":True,"result":{"code":5107040,"name":"Synthetic fixture only"}}
ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(auth.HAS_ED,"requires cryptography")
class DurablePublicTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"private.sqlite3"
        self.b,self.keys=fixture.lab(lambda:self.fail("unexpected DB use"))
        self.sid=uuid4()
        self.host=ColonyTools(self.b,allowed=frozenset([NAME]),approved=frozenset([TOOLS[NAME][0]]))
        self.j=PublicResultJournal(self.db);self.d=DurablePublicTools(self.host,self.j)
    def packet(self,task="a",actor="general",args=ARGS,name=NAME):
        return sign(self.keys[actor],self.b.seal,actor,self.sid,"put_memory",reservation(task,name,args))
    def result_for(self,packet,task):
        p=self.b.prepare(packet)
        return self.b.validate_result(p,auth.result_for(p,{"key":"fontes44."+task,"version":1}))
    def test_recovery_new_process_and_replay_no_dispatch(self):
        packet=self.packet()
        with patch.object(self.b,"execute",return_value=self.result_for(packet,"a")) as admit,patch("core.colony_fontes44.safe_call",return_value=OUTPUT) as call:
            first=self.d.run(packet,"a",NAME,ARGS,expected_actor="general")
            with self.assertRaisesRegex(AutonomyRefused,"no_redispatch"):
                self.d.run(self.packet(),"a",NAME,ARGS,expected_actor="general")
            with self.assertRaisesRegex(AutonomyRefused,"task_actor_mismatch"):
                self.d.run(self.packet(actor="micelio"),"a",NAME,ARGS,expected_actor="general")
            with self.assertRaisesRegex(AutonomyRefused,"no_redispatch"):
                self.d.run(self.packet(actor="micelio"),"a",NAME,ARGS,expected_actor="micelio")
            self.assertEqual(admit.call_count,1);self.assertEqual(call.call_count,1)
        output=subprocess.run([sys.executable,"-c","import json,sys;from core.colony_fontes_result35 import PublicResultJournal;print(json.dumps(PublicResultJournal(sys.argv[1]).recover_for_host('a')))",str(self.db)],cwd=ROOT,capture_output=True,text=True,check=True,timeout=15)
        self.assertEqual(json.loads(output.stdout),first["receipt"])
        self.assertFalse(first["receipt"]["agent_delivery_verified"])
    def test_uncertain_result_never_retries(self):
        packet=self.packet()
        with patch.object(self.b,"execute",return_value=self.result_for(packet,"a")) as admit,patch("core.colony_fontes44.safe_call",side_effect=RuntimeError("lost result")) as call:
            with self.assertRaises(RuntimeError):self.d.run(packet,"a",NAME,ARGS,expected_actor="general")
            with self.assertRaisesRegex(AutonomyRefused,"pending_no_redispatch"):PublicResultJournal(self.db).recover_for_host("a")
            with self.assertRaisesRegex(AutonomyRefused,"no_redispatch"):DurablePublicTools(self.host,PublicResultJournal(self.db)).run(self.packet(),"a",NAME,ARGS,expected_actor="general")
            self.assertEqual(admit.call_count,1);self.assertEqual(call.call_count,1)
    def test_known_error_receipt_is_not_success_and_blocks_retry(self):
        packet=self.packet()
        with patch.object(self.b,"execute",return_value=self.result_for(packet,"a")) as admit,patch("core.colony_fontes44.safe_call",return_value={"ok":False,"error":"transport_failed"}) as call:
            out=self.d.run(packet,"a",NAME,ARGS,expected_actor="general")
            self.assertIs(out["receipt"]["operation_succeeded"],False)
            self.assertEqual(out["receipt"]["state"],"COMPLETE")
            self.assertIs(self.j.recover_for_host("a")["operation_succeeded"],False)
            with self.assertRaisesRegex(AutonomyRefused,"no_redispatch"):
                self.d.run(self.packet(),"a",NAME,ARGS,expected_actor="general")
            self.assertEqual(admit.call_count,1);self.assertEqual(call.call_count,1)
    def test_corrupt_envelope_refused(self):
        packet=self.packet()
        with patch.object(self.b,"execute",return_value=self.result_for(packet,"a")),patch("core.colony_fontes44.safe_call",return_value=OUTPUT):self.d.run(packet,"a",NAME,ARGS,expected_actor="general")
        with sqlite3.connect(self.db) as db:db.execute("UPDATE fontes44_autonomy_result_v1 SET envelope=?",(b"altered",))
        with self.assertRaisesRegex(AutonomyRefused,"journal_integrity"):self.j.recover_for_host("a")
    def test_mutated_assignment_metadata_refused(self):
        packet=self.packet()
        with patch.object(self.b,"execute",return_value=self.result_for(packet,"a")),patch("core.colony_fontes44.safe_call",return_value=OUTPUT):self.d.run(packet,"a",NAME,ARGS,expected_actor="general")
        with sqlite3.connect(self.db) as db:db.execute("UPDATE fontes44_autonomy_result_v1 SET input_sha=?",("0"*64,))
        with self.assertRaisesRegex(AutonomyRefused,"integrity"):self.j.recover_for_host("a")
    def test_wrong_scope_or_policy_does_not_claim(self):
        with self.assertRaises(AutonomyRefused):self.d.run(self.packet(),"b",NAME,ARGS,expected_actor="general")
        denied=DurablePublicTools(ColonyTools(self.b,allowed=frozenset([NAME])),self.j)
        with self.assertRaisesRegex(AutonomyRefused,"live_disabled"):denied.run(self.packet(),"a",NAME,ARGS,expected_actor="general")
        with sqlite3.connect(self.db) as db:self.assertEqual(db.execute("SELECT count(*) FROM fontes44_autonomy_result_v1").fetchone(),(0,))

@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"),"requires disposable PostgreSQL binaries")
class RealBrokerJournal(native.PostgreSQLTests):
    def check_channel(self,admin,connect):
        b,keys=fixture.lab(connect)
        with admin.transaction():
            admin.execute("INSERT INTO general_colony35.broker_epoch VALUES (1,%s,%s)",(b.auth.epoch,b.seal))
            admin.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES ('general','postgres-role','general35_general')")
            admin.execute("INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (1,'general','general35_general')")
        sid=uuid4()
        def packet(op,args=None):
            return sign(keys["general"],b.seal,"general",sid,op,args)
        b.execute(packet("open"))
        host=ColonyTools(b,allowed=frozenset([NAME]),approved=frozenset([TOOLS[NAME][0]]))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"private.sqlite"
            d=DurablePublicTools(host,PublicResultJournal(path))
            with patch("core.colony_fontes44.safe_call",return_value=OUTPUT) as tool:
                first=d.run(packet("put_memory",reservation("real",NAME,ARGS)),"real",NAME,ARGS,expected_actor="general")
                b.execute(packet("close"))
                sid=uuid4();b.execute(packet("open"))
                reopened=PublicResultJournal(path)
                self.assertEqual(reopened.recover_for_host("real"),first["receipt"])
                with self.assertRaisesRegex(AutonomyRefused,"no_redispatch"):
                    DurablePublicTools(host,reopened).run(packet("put_memory",reservation("real",NAME,ARGS)),"real",NAME,ARGS,expected_actor="general")
                self.assertEqual(tool.call_count,1)
if __name__=="__main__":unittest.main()
