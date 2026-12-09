import json
import sqlite3
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import general_supertest_l4 as m

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:',isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.executescript("CREATE TABLE config (id INTEGER PRIMARY KEY,cap INTEGER); INSERT INTO config VALUES(1,2000000); CREATE TABLE calls (id TEXT PRIMARY KEY,reserved INTEGER,actual INTEGER,receipt TEXT);")
        self.db.execute("INSERT INTO calls VALUES (?,?,?,?)",("GENERAL-ENG-001:manual-deepseek-codex25c1:v1",314727,59,json.dumps({"provider_id":"6a67778e-145c-4d2d-9f70-e89d59c7c658"})))
        m.create_steps(self.db)

    def response(self,i):
        step,mode,verdict,_=m.STAGES[i]
        return {"etapa":step,"referencia_anterior":m.STAGES[i-1][0] if i else "inicio","decisao":verdict,
                "argumento":"O marco de 01/05/2025 e a avaliacao em 10/06/2025 nao demonstram retroativo.",
                "pergunta":"Qual prova permitiria calcular o valor?" if i<4 else "nenhuma"}

    def stage(self,i):
        history=m.prior_steps(self.db)
        prompt=m.payload(i,history)
        dig=m.digest(prompt)
        name,transport,_,_=m.STAGES[i]
        m.reserve_step(self.db,i,dig,transport)
        data={"id":"test-"+str(i),"transport":transport,"etapa":name,"prompt_sha256":dig,
              "input_tokens":100,"output_tokens":30,"cost_micro_usd":m.amount(100,30) if transport=="deepseek" else 0,
              "answer":m.validate(i,self.response(i))}
        m.settle(self.db,i,data)
        return data

    def test_path_and_shared_charges(self):
        for i in range(5):
            self.stage(i)
        h=m.prior_steps(self.db)
        self.assertEqual([x["transport"] for x in h],["codex","deepseek","codex","deepseek","codex"])
        p=m.summary(h,m.verify_ledger(self.db))
        self.assertEqual(p["gasto_l4_micro_usd"],132)
        self.assertEqual(p["gasto_total_general_micro_usd"],191)
        self.assertEqual(p["saldo_do_teto_micro_usd"],1_999_809)
        self.assertTrue(p["contestacao_validada"])

    def test_resume_uses_previous_round(self):
        self.stage(0)
        self.stage(1)
        h=m.prior_steps(self.db)
        self.assertIn(self.response(1)["pergunta"],m.payload(2,h))
        self.assertEqual(len(h),2)

    def test_paid_pending_cannot_retry(self):
        self.stage(0)
        m.reserve_step(self.db,1,m.digest(m.payload(1,m.prior_steps(self.db))),"deepseek")
        with self.assertRaises(m.Stop):
            m.prior_steps(self.db)
        with self.assertRaises(m.Stop):
            m.verify_ledger(self.db)

    def test_corrupted_receipt_fails(self):
        self.stage(0)
        self.stage(1)
        self.db.execute("UPDATE calls SET receipt='{}' WHERE id=?",(m.MISSION+":1",))
        with self.assertRaises(m.Stop):
            m.prior_steps(self.db)

    def test_unknown_contract_does_not_pass(self):
        x=self.response(3)
        x["referencia_anterior"]="outro"
        with self.assertRaises(m.Stop):
            m.validate(3,x)
        x=self.response(3)
        x["pergunta"]="invalida"
        with self.assertRaises(m.Stop):
            m.validate(3,x)

    def test_budget_no_overrun(self):
        self.assertEqual(m.RESERVE,315034)
        self.db.execute("INSERT INTO calls VALUES ('old',1999999,1999999,'{}')")
        with self.assertRaises(m.Stop):
            m.reserve_step(self.db,1,"test","deepseek")
        self.assertFalse(self.db.execute("SELECT 1 FROM l4_steps").fetchall())

class TransportTests(unittest.TestCase):
    def test_codex_structured_receipt_without_tools(self):
        events=[{"type":"thread.started","thread_id":"fixture-codex"},
                {"type":"item.completed","item":{"type":"error","message":"nonfatal"}},
                {"type":"item.completed","item":{"type":"agent_message","text":json.dumps({"question":"fixture"})}},
                {"type":"turn.completed","usage":{"input_tokens":90,"output_tokens":12}}]
        invoke=Mock(return_value=SimpleNamespace(returncode=0,stdout="\n".join(map(json.dumps,events))))
        self.assertEqual(m.run_codex(invoke,"synthetic prompt")["id"],"fixture-codex")
        events.insert(2,{"type":"item.completed","item":{"type":"command_execution"}})
        invoke.return_value.stdout="\n".join(map(json.dumps,events))
        with self.assertRaises(m.Stop):
            m.run_codex(invoke,"synthetic prompt")

    def test_deepseek_price_and_tool_free_envelope(self):
        base=Mock()
        base.request.return_value={"id":"fixture-deepseek","model":"deepseek-flash","usage":{"prompt_tokens":106,"completion_tokens":22},
                                   "choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}
        out=m.run_deepseek(base,"fixture-secret","synthetic prompt")
        self.assertEqual(out["cost_micro_usd"],59)
        a=base.request.call_args.args
        self.assertEqual(a[0],"/chat/completions")
        data=json.loads(a[2])
        self.assertNotIn("tools",data)
        self.assertEqual(data["max_tokens"],384)

if __name__=="__main__":
    unittest.main()
