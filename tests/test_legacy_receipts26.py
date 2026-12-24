import unittest
import json
from general_executor.legacy_receipts26 import classify, audit_snapshot, M, L

D={"mission":M,"request_sha256":"a4f5afc257d6b7cebd1207059d6b0b4805300159e4b8f81c1c3df5218854417d","provider_id":"fixture-manual","model":"deepseek-flash","input_tokens":106,"output_tokens":22,"cost_micro_usd":59,"synthetic_reply_verified":True,"followup_question":"quanto?"}
E={"id":"fixture-l4","model":"deepseek-flash","answer":{"etapa":"questionamento","referencia_anterior":"norma","decisao":"questiona","argumento":"Uma pergunta sobre os efeitos financeiros.","pergunta":"Qual norma se aplica?"},"input_tokens":638,"output_tokens":151,"cost_micro_usd":373,"etapa":"questionamento","transport":"deepseek","prompt_sha256":"b"*64}
def row(d=D,res=(3*1048576+12*128+9)//10,actual=59,local=M):return local,res,actual,json.dumps(d)
def stage(e=E):return L,1,e["prompt_sha256"],"deepseek","complete",json.dumps(e)
R=row(E,(3*1048576+12*384+9)//10,373,L+":1")

class LegacyReceiptTest(unittest.TestCase):
    def test_valid(self):
        assert classify(row())==("deepseek","fixture-manual")
        assert classify(R,stage())==("deepseek","fixture-l4")
    def test_invalid(self):
        bad=[(row({**D,"input_tokens":True}),None),(row({**D,"cost_micro_usd":58}),None),(row({**D,"request_sha256":"x"}),None),(row({**D,"provider_id":"x\n"}),None),(row({**D,"model":"codex"}),None),(row({**D,"followup_question":"sk-secret123?"}),None),(row({**D,"synthetic_reply_verified":False}),None),(row(D,actual=True),None),(row(D,local="unknown"),None),(row(D,res=1234),None),((M,row()[1],59,'{"mission":"x","mission":"y"}'),None),(R,None),(R,stage({**E,"id":"changed"})),(R,(L,1,E["prompt_sha256"],"codex","complete",json.dumps(E))),(R,(L,1,E["prompt_sha256"],"deepseek","pending",json.dumps(E)))]
        for r,s in bad:
            with self.subTest(row=r[0]), self.assertRaises((ValueError,TypeError)):
                classify(r,s)
    def test_snapshot_aggregate(self):
        third={**E,"id":"fixture-third","input_tokens":1046,"output_tokens":176,"cost_micro_usd":525,"etapa":"contestacao","prompt_sha256":"c"*64,"answer":{**E["answer"],"etapa":"contestacao","referencia_anterior":"calculo","decisao":"contesta"}}
        r3=row(third,(3*1048576+12*384+9)//10,525,L+":3")
        s3=(L,3,third["prompt_sha256"],"deepseek","complete",json.dumps(third))
        out=audit_snapshot([row(),R,r3],[stage(),s3])
        self.assertTrue(out["internal_snapshot_consistent"])
        self.assertEqual(out["settled_micro_usd"],957)
        self.assertEqual(out["arithmetic_remaining_micro_usd"],1999043)
        for k in ("live_authorized","provider_billing_reconciled","source_authenticated"):
            self.assertFalse(out[k])
        self.assertEqual(out["provider_calls"],0)
        duplicated={**third,"id":E["id"]}
        dup3=row(duplicated,r3[1],525,L+":3")
        ds3=(*s3[:5],json.dumps(duplicated))
        out=audit_snapshot([row(),R,dup3],[stage(),ds3])
        self.assertEqual(out["duplicate_provider_ids"],1)
        self.assertIsNone(out["arithmetic_remaining_micro_usd"])
        self.assertFalse(out["internal_snapshot_consistent"])
        out=audit_snapshot([row(),R,r3,("uncertain",100,None,None)],[stage(),s3])
        self.assertEqual(out["reserved_micro_usd"],100)
        self.assertFalse(out["live_authorized"])
        self.assertEqual(out["arithmetic_remaining_micro_usd"],1998943)
        for rows,stages in (([row(),R,r3,R],[stage(),s3]),([row(),R,r3],[stage(),s3,s3]),([row(),R],[stage()]),([row(),R,r3,("unknown",20,10,"{}")],[stage(),s3])):
            self.assertFalse(audit_snapshot(rows,stages)["internal_snapshot_consistent"])
