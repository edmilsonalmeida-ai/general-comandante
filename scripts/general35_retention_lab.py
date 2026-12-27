"""One D2 memory-backed retention cycle in protected GENERAL LAB.
No provider, grants, D1 rerun or global claim. No restore/retry after uncertainty.
"""
from datetime import datetime,timezone
import json,os,re,sys
from core import p2_retention35 as r,p2_retention_journal35 as d,p2_journal35 as j
from core import p2_windows_store35 as nt,p2_retention_storage35 as storage
from core.p2_retention_coordinator35 import coordinate
from core.p2_coordinator35 import stable_snapshot
from core.ring9_host_readback import HostReadback,LOCK_QUERY
from core.ring9_runtime import require
from scripts.general35_retention_windows import WindowsD2Ring
from scripts.general35_ring9_windows import binding,APP
from scripts.general35_session_lab import connect_host,exclusive

B_ANCHOR=storage.B_ANCHOR
C_ADMISSION=storage.C_ADMISSION
EXPECTED={"RUNNER_NAME":"GENERAL-LAB-WINDOWS","GITHUB_ACTOR":"edmilsonalmeida-ai",
          "GITHUB_ACTOR_ID":"334182461","GITHUB_REF":"refs/heads/main",
          "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
          "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_RUN_ATTEMPT":"1"}
SESSION_IDENTITY="""SELECT pg_backend_pid(),session_user='general35_host'
 AND current_user=session_user AND current_database()='general_lab'"""
STAGE='ENVIRONMENT'
def now():return datetime.now(timezone.utc)
def lease_callback(connection,pid):
    def lease():
        try:return (connection.autocommit is True and connection.execute(SESSION_IDENTITY).fetchone()==(pid,True)
                    and connection.execute(LOCK_QUERY).fetchone()==(True,))
        except Exception:return False
    return lease
def validate_summary(value):
    fixed={'status':'P2_D2_TECHNICAL_RETENTION_READBACK_MATCH','generation':2,**r.D2_DELTA,
           'retention_assessments':9,'memory_backed_retention_proven':True,
           'unaided_recall_proven':False,'semantic_learning_proven':False,
           'plugins_proven':False,'global_homologation':False}
    require(type(value) is dict and value.keys()==set(fixed)|{'receipt_set_digest'}
            and all(type(value[k]) is type(v) and value[k]==v for k,v in fixed.items())
            and type(value['receipt_set_digest']) is str and re.fullmatch('[a-f0-9]{64}',value['receipt_set_digest']))
    return dict(value)
def run_cycle(conn,channels,pins):
    global STAGE
    STAGE='TIME_GATE';require(now()>=r.NOT_BEFORE)
    STAGE='LEASE';exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,lambda:conn);channels.ring=ring
    STAGE='BASELINE';snapshot=HostReadback(conn,broker,ring);before=stable_snapshot(snapshot())
    require({k:len(before[k]) for k in ('sessions','receipts','messages','acks','memories')}==
            {'sessions':36,'receipts':231,'messages':26,'acks':26,'memories':36}
            and before['old_receipt_count']==77 and lease() is True)
    STAGE='D1_BOUND'
    with j.windows_area(anchor=B_ANCHOR,admission=C_ADMISSION) as d1_path:
        require(d1_path.name==j.FILENAME)
        base=nt.bound_store(d1_path)
        require(base.retained is not None and base.retained[1:]==(B_ANCHOR,C_ADMISSION)
                and base.retained_names()=={nt.ADMISSION})
        # Storage context is inert until Ledger.create internally verifies D1.
        with storage.retention_storage(base,lease) as store:
            STAGE='ADMISSION'
            ledger=d.Ledger.create(store,d1_path,before,lease)
            require(ledger.cycle.ring.seal==ring.seal and ledger.cycle.ring.actors==ring.actors and lease() is True)
            STAGE='COORDINATE'
            result=validate_summary(coordinate(conn,broker,channels.d2_channel,ledger))
            require(lease() is True)
            STAGE='READBACK'
            with store.connection(ledger.ident,readonly=True) as db:
                db.execute('BEGIN');data=d.audit(db)
                m,_,state,chain,issues,rows,pending,summary=data
                require(state=='COMPLETE' and len(issues)==9 and len(rows)==36 and pending is False
                        and j.pack(result)==summary and j.pack(m['identity'])==j.pack(ledger.ident)
                        and m['plan']==d.plan(ledger.cycle) and re.fullmatch('[a-f0-9]{64}',chain))
                store.verify(ledger.ident);require(lease() is True)
            # Re-audit exact original D1 receipt/chain against immutable pre-D2
            # snapshot. D2 independent after-readback is checked by coordinator.
            STAGE='D1_RECHECK'
            prior=r.read_d1(d1_path,before,lease=lease,observed_at=now())
            require(prior.chain==r.D1_CHAIN and prior.receipt_set==r.D1_RECEIPTS)
            STAGE='ACTOR_RECHECK';require(channels.d2_inventory()==pins and lease() is True)
            store.verify(ledger.ident)
            return {**result,'journal_chain_sha256':chain,'signer_process_channels_verified':9,
                    'd2_pre_post_inventory_verified':9,'baseline_gen2_receipts':231,
                    'historical_gen1_receipts':77,'anchor_b':B_ANCHOR,'admission_c':C_ADMISSION,
                    'd1_chain':r.D1_CHAIN,'d1_receipt_set':r.D1_RECEIPTS,
                    'provider_calls':0,'paid_usd':0,'operational_go':False}
def launch():
    global STAGE
    STAGE='ENVIRONMENT'
    try:
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and all(os.environ.get(k)==v for k,v in EXPECTED.items()) and os.environ.get('RUNNER_DEBUG')!='1')
        require(re.fullmatch('[a-f0-9]{40}',os.environ.get('GITHUB_SHA',''))
                and re.fullmatch('[1-9][0-9]{0,19}',os.environ.get('GITHUB_RUN_ID','')))
        STAGE='TIME_GATE';require(now()>=r.NOT_BEFORE)
        host=os.environ.pop('PGHOST');password=os.environ.pop('PGPASSWORD');require(host and password)
        STAGE='ACTOR_INVENTORY';channels=WindowsD2Ring(APP);pins=channels.inventory()
        require(channels.d2_inventory()==pins)
        STAGE='TLS'
        with connect_host(host,password) as conn:
            del host,password
            result=run_cycle(conn,channels,pins)
        print(json.dumps(result,sort_keys=True,separators=(',',':')),flush=True);return 0
    except BaseException:
        print('P2_D2_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
if __name__=='__main__':sys.exit(launch())
