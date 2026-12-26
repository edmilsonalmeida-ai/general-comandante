"""Single protected D1 LAB technical learning cycle, no retention or plugin GO."""
import json
import os
import re
import sys
from secrets import token_hex
from uuid import uuid4
from core import p2_delivery35 as delivery
from core import p2_journal35 as journal
from core import p2_windows_store35 as store
from core.p2_coordinator35 import coordinate, stable_snapshot
from core.ring9_host_readback import HostReadback, LOCK_QUERY
from core.ring9_runtime import ROLES, require
from scripts.general35_p2_windows import WindowsP2Ring
from scripts.general35_ring9_windows import binding, APP
from scripts.general35_session_lab import connect_host, exclusive

B_ANCHOR="54dc9b81417f7cca65d590f061b3a89878075bd3d8acc956f8d5b6cc231ace4a"
C_ADMISSION="d1758d57f3d681e4ea53064ad35b1945a66c90e25056803dbf4d83614b426e2e"
EXPECTED={"RUNNER_NAME":"GENERAL-LAB-WINDOWS","GITHUB_ACTOR":"edmilsonalmeida-ai",
          "GITHUB_ACTOR_ID":"334182461","GITHUB_REF":"refs/heads/main",
          "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
          "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_RUN_ATTEMPT":"1"}
SESSION_IDENTITY="""SELECT pg_backend_pid(),session_user='general35_host'
 AND current_user=session_user AND current_database()='general_lab'"""
STAGE="ENVIRONMENT"

def lease_callback(conn,pid):
    def lease():
        try:
            return (conn.autocommit is True and
                    conn.execute(SESSION_IDENTITY).fetchone()==(pid,True) and
                    conn.execute(LOCK_QUERY).fetchone()==(True,))
        except Exception:return False
    return lease

def verified_summary(s):
    fixed={"status":"P2_TECHNICAL_CYCLE1_READBACK_MATCH","generation":2,
           **delivery.DELTA,"assessments":18,"retention_proven":False,
           "semantic_learning_proven":False,"plugins_proven":False,"global_homologation":False}
    require(type(s) is dict and s.keys()==set(fixed)|{"receipt_set_digest"})
    require(all(type(s[k]) is type(v) and s[k]==v for k,v in fixed.items()))
    require(type(s["receipt_set_digest"]) is str and re.fullmatch("[a-f0-9]{64}",s["receipt_set_digest"]))
    return dict(s)

def run_cycle(conn,channels,pins):
    """Only called by protected operator; no alternate C pin or journal path."""
    global STAGE
    STAGE="LEASE"
    exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE="BINDING"
    broker,ring=binding(pins,lambda:conn);channels.ring=ring
    cycle=delivery.Cycle(ring,token_hex(16),{role:str(uuid4()) for role in ROLES})
    STAGE="BASELINE"
    snapshot=HostReadback(conn,broker,ring)
    before=stable_snapshot(snapshot());delivery.validate_start(cycle,before)
    require(lease() is True)
    STAGE="ADMISSION"
    # Both B and C anchors are literal, independently verified receipts.
    # Existing journal/sidecar is a retained uncertainty, never resumed here.
    with journal.windows_area(anchor=B_ANCHOR,admission=C_ADMISSION) as path:
        require(path==path.parent/store.JOURNAL and path.name==journal.FILENAME)
        active=store.bound_store(path)
        require(active.retained is not None and active.retained[1:]==(B_ANCHOR,C_ADMISSION)
                and active.retained_names()=={store.ADMISSION})
        for ending in ("","-journal","-wal","-shm"):
            active.api.absent(path.with_name(path.name+ending),"TARGET_PRESENT")
        require(lease() is True)
        # Re-read immutable private baseline under the same exclusive lease.
        fresh=stable_snapshot(snapshot());delivery.validate_start(cycle,fresh)
        require(journal.pack(fresh)==journal.pack(before) and lease() is True)
        log=journal.Journal.create(path,cycle,before,lease)
        STAGE="COORDINATE"
        result=verified_summary(coordinate(conn,broker,cycle,channels.p2_channel,log))
        require(lease() is True)
        STAGE="READBACK"
        # Closed, exact native journal readback. No raw records or paths emitted.
        status=journal.inspect(path)
        require(status["status"]=="COMPLETE" and status["claimed"]==69 and status["settled"]==69
                and status["issued"]==18 and status["pending"] is False
                and type(status["chain"]) is str and re.fullmatch("[a-f0-9]{64}",status["chain"]))
        active.retained_names();require(lease() is True)
        STAGE="ACTOR_RECHECK"
        require(channels.p2_inventory()==pins and lease() is True)
        return {**result,"journal_chain_sha256":status["chain"],
                "signer_process_channels_verified":9,"p2_pre_post_inventory_verified":9,
                "baseline_gen2_receipts":162,"historical_gen1_receipts":77,
                "anchor_b":B_ANCHOR,"admission_c":C_ADMISSION,"provider_calls":0,
                "paid_usd":0,"operational_go":False}

def launch():
    global STAGE
    STAGE="ENVIRONMENT"
    try:
        require(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
                and all(os.environ.get(k)==v for k,v in EXPECTED.items())
                and os.environ.get("RUNNER_DEBUG")!="1")
        require(re.fullmatch("[a-f0-9]{40}",os.environ.get("GITHUB_SHA",""))
                and re.fullmatch("[1-9][0-9]{0,19}",os.environ.get("GITHUB_RUN_ID","")))
        host=os.environ.pop("PGHOST");password=os.environ.pop("PGPASSWORD")
        require(host and password)
        STAGE="ACTOR_INVENTORY"
        channels=WindowsP2Ring(APP)
        pins=channels.inventory();require(channels.p2_inventory()==pins)
        STAGE="TLS"
        with connect_host(host,password) as conn:
            del host,password
            result=run_cycle(conn,channels,pins)
        print(json.dumps(result,sort_keys=True,separators=(",",":")),flush=True)
        return 0
    except BaseException:
        print("P2_D1_STOP "+STAGE+" RECONCILE_READ_ONLY",flush=True)
        return 1

if __name__=="__main__":sys.exit(launch())
