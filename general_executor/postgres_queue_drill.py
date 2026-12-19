"""Manual two-runner drill, only fixed synthetic jobs; never calls model providers."""
import argparse
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time

HOST = re.compile(r"ep-[a-z0-9-]+\.[a-z0-9.-]+\.(?:neon\.tech|neon\.build)\Z")
JOB = re.compile(r"g26-drill-[0-9]{1,20}-[0-9]{1,8}\Z")
STEPS = frozenset(("claim_a", "claim_b", "complete_b", "inspect"))

def make_env(source):
    host, password = source.get("GENERAL_PGHOST", ""), source.get("GENERAL_DRILL_PGPASSWORD", "")
    if source.get("GENERAL_NEON_DRILL_ALLOWED") != "yes":
        raise ValueError("GENERAL_DRILL_APPROVAL_MISSING")
    if not HOST.fullmatch(host) or not password or len(password)>1024 or any(c in password for c in "\x00\r\n"):
        raise ValueError("GENERAL_DRILL_CONFIG_INVALID")
    return {"PATH":"/usr/bin:/bin","LC_ALL":"C","PGHOST":host,"PGPORT":"5432",
            "PGUSER":"general_ci_drill","PGDATABASE":"general_lab","PGPASSWORD":password,
            "PGCONNECT_TIMEOUT":"5","PGSSLMODE":"verify-full",
            "PGSSLROOTCERT":"/etc/ssl/certs/ca-certificates.crt",
            "PGOPTIONS":"-c statement_timeout=5000 -c lock_timeout=4000"}

def perform(job, step, env, run=subprocess.run):
    if not JOB.fullmatch(job) or step not in STEPS:
        raise ValueError("GENERAL_DRILL_INPUT_INVALID")
    sql = f"SELECT general_queue_drill.step('{job}','{step}')"
    try:
        proc = run(["/usr/bin/psql","-XwAtq","-v","ON_ERROR_STOP=1","-c",sql],
                   env=env,capture_output=True,text=True,timeout=12)
        if proc.returncode: raise ValueError("GENERAL_DRILL_TRANSPORT_FAILED")
        obj = json.loads(proc.stdout)
    except (OSError,subprocess.TimeoutExpired,UnicodeError,json.JSONDecodeError):
        raise ValueError("GENERAL_DRILL_TRANSPORT_FAILED") from None
    if not isinstance(obj,dict) or not isinstance(obj.get("outcome"),str):
        raise ValueError("GENERAL_DRILL_CONTRACT_INVALID")
    if obj != {"outcome":"waiting"} and (obj.get("job") != job
            or any(type(obj.get(key)) is not int or obj[key] != 0 for key in ("provider_calls","cost_microusd"))):
        raise ValueError("GENERAL_DRILL_CONTRACT_INVALID")
    return obj

def evidence(kind, record, **extra):
    print(json.dumps({"event":kind,"executor_fingerprint":hashlib.sha256(socket.gethostname().encode()).hexdigest()[:16],
                      "sslmode":"verify-full", **record,**extra},sort_keys=True),flush=True)

def leased_child(job, pg):
    rec=perform(job,"claim_a",pg)
    if (rec.get("outcome"),rec.get("state"),rec.get("fence"),rec.get("effects")) != ("claimed_a","leased",1,0):
        raise ValueError("GENERAL_DRILL_FIRST_LEASE_NOT_NEW")
    evidence("GENERAL_DRILL_CLAIM_A",rec)
    time.sleep(60)
    raise ValueError("GENERAL_DRILL_EXPECTED_INTERRUPT_MISSING")

def check_complete(job, record, outcomes):
    receipt=hashlib.sha256((job+":synthetic-effect:v1").encode()).hexdigest()
    if (record.get("outcome") not in outcomes or record.get("state")!="complete"
        or record.get("worker")!="lab-drill-b" or record.get("fence")!=2
        or record.get("effects")!=1 or record.get("receipt")!=receipt
        or record.get("receipt_matches_effect") is not True):
        raise ValueError("GENERAL_DRILL_EFFECT_INVARIANT")

def follow(job, pg):
    limit=time.monotonic()+190
    while time.monotonic()<limit:
        v=perform(job,"claim_b",pg)
        if v["outcome"] in ("reclaimed_b","claimed_b"):
            rec=perform(job,"complete_b",pg)
            check_complete(job,rec,("completed_b","replayed"))
            repeated=perform(job,"complete_b",pg)
            check_complete(job,repeated,("replayed",))
            checked=perform(job,"inspect",pg)
            check_complete(job,checked,("inspected",))
            evidence("GENERAL_DRILL_RECOVERED",checked, reused_receipt=True)
            return
        if v["outcome"]=="replayed":
            check_complete(job,v,("replayed",))
            evidence("GENERAL_DRILL_REPLAY",v,reused_receipt=True)
            return
        time.sleep(2)
    raise ValueError("GENERAL_DRILL_RECLAIM_TIMEOUT")

def interrupt(job, pg):
    child_env={**pg,"GENERAL_PGHOST":pg["PGHOST"],"GENERAL_DRILL_PGPASSWORD":pg["PGPASSWORD"],
               "GENERAL_NEON_DRILL_ALLOWED":"yes"}
    child_env.pop("PGPASSWORD")
    with subprocess.Popen([sys.executable,"-B","-I",__file__,"worker-child",job],
                          env=child_env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as p:
        import selectors
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout, selectors.EVENT_READ)
                if not sel.select(18): raise ValueError("GENERAL_DRILL_CHILD_TIMEOUT")
                line=p.stdout.readline()
            rec=json.loads(line)
            if rec.get("event")!="GENERAL_DRILL_CLAIM_A" or rec.get("job")!=job or rec.get("fence")!=1:
                raise ValueError("GENERAL_DRILL_CHILD_ACK_INVALID")
            p.kill()
            if p.wait(timeout=5)!=-signal.SIGKILL: raise ValueError("GENERAL_DRILL_INTERRUPT_UNVERIFIED")
            evidence("GENERAL_DRILL_WORKER_KILLED",{k:v for k,v in rec.items() if k!="event"},event_marker="SIGKILL",exit_code=-signal.SIGKILL)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("interrupt","follow","worker-child"))
    p.add_argument("job")
    args=p.parse_args()
    if not JOB.fullmatch(args.job): raise ValueError("GENERAL_DRILL_INPUT_INVALID")
    pg=make_env(os.environ)
    {"interrupt":interrupt,"follow":follow,"worker-child":leased_child}[args.mode](args.job,pg)

if __name__=="__main__":
    try: main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        msg=str(exc)
        raise SystemExit(msg if re.fullmatch(r"GENERAL_DRILL_[A-Z_]+",msg) else "GENERAL_DRILL_ABORTED") from None
