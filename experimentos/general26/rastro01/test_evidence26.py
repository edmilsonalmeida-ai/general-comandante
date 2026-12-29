"""Offline accounting projections, synthetic IDs only."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from experimentos.general26.rastro01 import evidence26 as e, rastro01 as r
from experimentos.general26.rastro01.test_rastro01 import plan

legacy = e.legacy


def wire(obj):
    return json.dumps(obj).encode("utf-8")


def fixtures():
    doc = dict(mission=legacy.M,
               request_sha256="a4f5afc257d6b7cebd1207059d6b0b4805300159e4b8f81c1c3df5218854417d",
               provider_id="test-manual", model="deepseek-flash", input_tokens=106,
               output_tokens=22, cost_micro_usd=59, synthetic_reply_verified=True,
               followup_question="Qual foi o total?")
    rows = [(legacy.M,r.estimate(1048576,128),59,json.dumps(doc))]
    stages = []
    for i, name in enumerate(legacy.STAGE_NAMES):
        paid = i in (1,3)
        x,y = r.HISTORY[(i+1)//2] if paid else (51,34)
        answer = dict(etapa=name, referencia_anterior=legacy.STAGE_NAMES[i-1] if i else "inicio",
                      decisao=legacy.STAGE_DECISIONS[i],
                      argumento="Datas sintéticas de cálculo 01/05/2025 e 10/06/2025.",
                      pergunta="Qual é o critério?" if i < 4 else "nenhuma")
        step = dict(id="step-"+str(i), model="deepseek-flash" if paid else "codex_chatgpt_login",
                    answer=answer,input_tokens=x,output_tokens=y,
                    cost_micro_usd=r.estimate(x,y) if paid else 0,etapa=name,
                    transport="deepseek" if paid else "codex",prompt_sha256=str(i)*64)
        raw = json.dumps(step)
        stages.append((legacy.L,i,step["prompt_sha256"],step["transport"],"complete",raw))
        if paid:
            rows.append((legacy.L+":"+str(i),r.estimate(1048576,384),r.estimate(x,y),raw))
    return rows,stages


def balance():
    return dict(is_available=True,balance_infos=[dict(currency="USD",total_balance="0.010000001",
            granted_balance="0.000000001",topped_up_balance="0.01")])


def packet():
    return dict(id="synthetic-4",object="chat.completion",created=1001,
                model="deepseek-flash",choices=[dict(message=dict(content="PRIVATE"))],
                usage=dict(prompt_tokens=10,completion_tokens=1,total_tokens=11,
                           prompt_cache_hit_tokens=4,prompt_cache_miss_tokens=6))


class Projection(unittest.TestCase):
    def test_existing_legacy_validator_and_order(self):
        rows,stages = fixtures()
        a=e.history(rows,stages)
        self.assertEqual(a,e.history(rows[::-1],stages[::-1]))
        self.assertEqual([i["estimate_micro"] for i in a["history"]],[59,373,525])
        self.assertNotIn("test-manual",str(a))
        with self.assertRaises(r.Stop):
            e.history(rows,stages[:4])
        with self.assertRaises(r.Stop):
            e.history(rows,stages[:4]+[stages[1]])

    def test_precise_official_amounts(self):
        self.assertEqual(e.available_usd(wire(balance()))["total_nusd"],10_000_001)
        for value in ("0.0000000001", "0.1e-3", "-0", 0.01, False, " 0.01"):
            with self.assertRaises(r.Stop):
                e.nano(value)
        for key,value in (("is_available",1), ("balance_infos",balance()["balance_infos"]*2)):
            with self.assertRaises(r.Stop):
                e.available_usd(wire({**balance(),key:value}))
        with self.assertRaises(r.Stop):
            e.parse(b'{"is_available":true,"is_available":false}')

    def test_recover_projected_receipt_without_content(self):
        b=dict(plan(),**e.history(*fixtures()))
        b["balance"]=e.available_usd(wire(balance()))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"lab.sqlite"
            with closing(sqlite3.connect(path,isolation_level=None)) as db:
                r.install_empty_lab(db)
                h=r.append(db,seq=1,previous=r.ROOT,record=b)
                item=e.completion(wire(packet()),b,1002)
                self.assertNotIn("PRIVATE",str(item))
                self.assertNotIn("synthetic-4",str(item))
                h2=r.append(db,seq=2,previous=h,record=item)
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
                result=r.recover(db,expected_head=h2)
                self.assertEqual(result["state"],"RECEIPT_ONLY")
                self.assertEqual(result["cache_adjusted_peak_nusd"],3024)
                self.assertFalse(result["billing_reconciled"])

    def test_missing_cache_duplicate_id_and_time(self):
        b=dict(plan(),**e.history(*fixtures()))
        for key,value in (("id","test-manual"), ("created",999), ("error",{}), ("usage",{})):
            with self.assertRaises(r.Stop):
                e.completion(wire({**packet(),key:value}),b,1002)
        p=packet()
        del p["usage"]["prompt_cache_hit_tokens"]
        with self.assertRaises(r.Stop):
            e.completion(wire(p),b,1002)

    def test_l4_agenda_guard(self):
        out=e.prepare_l4()
        self.assertEqual((out["agenda_stages"],out["pilot_cases"]),(5,8))
        self.assertGreater(out["pilot_reserve_each_micro"],out["rastro_cap_micro"])
        self.assertFalse(out["l4_authorized"] or out["operational_go"])
        with patch.object(e,"WIRE_SET","0"*64), self.assertRaises(r.Stop):
            e.prepare_l4()
