"""Reproducible protocol test on native persistent PostgreSQL (separate backends)."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

root=Path(__file__).resolve().parents[1]
def execute(args, **kw):
    bins=Path(os.environ["PG_BINDIR"])
    return subprocess.run([str(bins/args[0]),*args[1:]],check=True,capture_output=True,text=True,timeout=10,**kw)

def verify():
    with tempfile.TemporaryDirectory(prefix="g26-phase2-") as w:
        data=str(Path(w)/"pgdata")
        execute(["initdb","-D",data,"-U","postgres","--no-locale","--auth=trust"])
        def sql(q,db="general_lab",error=None):
            p=execute(["postgres","--single","-D",data,db],input=q+"\n")
            errs=re.findall(r"ERROR:\s+([^\n]+)",p.stdout+p.stderr)
            if error:
                assert errs and error in errs[0],errs
            else:
                assert not errs,errs
            return [json.loads(x) for x in re.findall(r'g26 = "(\{.*?\})"',p.stdout)]
        sql("CREATE DATABASE general_lab;", "postgres")
        for path in ("general_lab_queue.sql","general_lab_queue_drill.sql"):
            sql(" ".join(x for x in (root/"sql"/path).read_text().splitlines() if not x.lstrip().startswith("--")))
        job="g26-drill-12345-1"
        def step(action):
            return sql(f"SELECT general_queue_drill.step('{job}','{action}') AS g26;")[0]
        assert step("claim_b")=={"outcome":"waiting"}
        a=step("claim_a");assert (a["outcome"],a["fence"],a["effects"])==("claimed_a",1,0)
        assert step("claim_a")["outcome"]=="already_claimed"
        assert step("claim_b")["outcome"]=="waiting"
        sql("UPDATE general_queue_drill.job SET lease_until=clock_timestamp()-interval '1 second' WHERE id='g26-drill-12345-1';")
        b=step("claim_b");assert (b["outcome"],b["fence"],b["effects"])==("reclaimed_b",2,0)
        finished=step("complete_b");assert finished["state"]=="complete" and finished["effects"]==1
        for action,outcome in (("complete_b","replayed"),("claim_b","replayed"),("inspect","inspected")):
            check=step(action)
            assert check["outcome"]==outcome and check["receipt"]==finished["receipt"] and check["effects"]==1
        assert step("complete_b")["receipt_matches_effect"] is True
        assert sql("SELECT json_build_object('jobs',count(*)) AS g26 FROM general_lab_queue.job;")==[{"jobs":0}]
        sql("SELECT general_queue_drill.step('g26-other','claim_a');",error="GENERAL_DRILL_INVALID_INPUT")
        sql("CREATE ROLE g26_unpriv; SET ROLE g26_unpriv; SELECT general_queue_drill.step('g26-drill-12345-1','inspect');",
            error="permission denied for schema")
        print("PASS native PostgreSQL: expiry fixture, separately reopened clients, fencing, 1 effect, stable receipt, replay, isolated queue, privilege denial")

if __name__=="__main__": verify()
