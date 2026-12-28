"""Candidate native G4 no-effect preflight. No active workflow installs it.
Requires separately reviewed protected bootstrap pinning all source bytes and
own-run expected workflow ID/source hash. Do not invoke as regular shell script.
"""
import json,os,re,socket,sys,time
from uuid import uuid4
from secrets import token_hex
from core import d3_github_approval_review35 as a,d3_github_https_reader35 as https
from core import d3_native_admission_review35 as admission,d3_public_scope35 as scope
from core import p2_d3_carry_anchor35 as anchor,d3_native_journal35 as journal
from core.ring9_runtime import require
from core.ring9_host_readback import LOCK_QUERY
from scripts.general35_retention_lab import SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import binding,APP,WindowsRing
from scripts.general35_session_lab import exclusive
from scripts.general35_g4_signed_connect import connect_host
from scripts.general35_g4_possession_windows import prove_batch

STAGE='ENVIRONMENT'
def deny_broker_connection():raise PermissionError('G4_NO_BROKER_EFFECT')

def prospective(window,broker,ring,proof,lease):
    global STAGE
    STAGE='APPROVAL'
    require(lease() is True and proof.verify_files() is True)
    pre=proof.receipt();journal.fixed_anchor(pre)
    start=int(time.time())
    admission.context(window,os.environ,socket.gethostname(),sys.platform,start)
    pkg,transport_pin=https._collect_package(window.job,expected_job_sha256=window.job.id)
    finish=int(time.time());require(lease() is True and proof.verify_files() is True)
    plan=scope.build_plan(broker,ring,{role:str(uuid4()) for role in scope.ASSIGNMENTS},
        {role:token_hex(16) for role in scope.ASSIGNMENTS},
        issued=finish,expires=min(finish+120,window.expires),code_pin=window.code_pin)
    result=admission.review_plan(window,plan,broker,ring,os.environ,socket.gethostname(),sys.platform,
                                pkg,start,finish,int(time.time()),pre)
    del pkg
    require(result['dispatch_authorized'] is False and result['writes']==0 and result['provider_calls']==0
            and lease() is True and proof.verify_files() is True)
    return plan,result,transport_pin

def run(conn,channels,pins,window):
    global STAGE
    STAGE='LEASE';exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,deny_broker_connection);channels.ring=ring
    STAGE='CARRY_ANCHOR'
    with anchor.completed_scope(conn,broker,lease=lease) as proof:
        plan,review,transport_pin=prospective(window,broker,ring,proof,lease)
        STAGE='POSSESSION'
        result=prove_batch(APP,channels,broker,ring,plan,str(window.job.run_id),lease=lease,expected_plan_id=plan.id)
        require(result['verified']==7 and result['session_opened'] is False and result['dispatch_authorized'] is False
                and result['writes']==0 and result['provider_calls']==0)
        STAGE='FINAL_READBACK'
        require(lease() is True and proof.verify_files() is True and int(time.time())<window.expires)
    # completed_scope rechecks unchanged 267/77 native snapshot on exit.
    STAGE='LEASE_RELEASE'
    require(lease() is True and conn.execute('SELECT pg_advisory_unlock(350026,350035)').fetchone()==(True,))
    require(conn.execute(LOCK_QUERY).fetchone()==(False,))
    return {'status':'G4_NATIVE_NO_EFFECT_PREFLIGHT_ONLY','prospective_bindings_verified':7,
            'possession_receipt_sha256':result['receipt_sha256'],'review_sha256':review['review_sha256'],
            'approval_transport_sha256':transport_pin,'lease_released':True,'carry_unchanged':True,
            'historical_preserved':77,'gen2_receipts_preserved':267,
            'session_opened':False,'dispatch_authorized':False,'durable_fence_proven':False,
            'actual_get_calls':0,'provider_calls':0,'writes':0,'paid_usd':0,'operational_go':False}

def launch(workflow_id,source_sha,code_pin):
    global STAGE
    STAGE='ENVIRONMENT'
    try:
        require(type(workflow_id) is str and re.fullmatch('[1-9][0-9]{0,19}',workflow_id)
                and type(source_sha) is str and re.fullmatch('[0-9a-f]{64}',source_sha)
                and type(code_pin) is str and re.fullmatch('[0-9a-f]{64}',code_pin)
                and sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
        run_id=os.environ.get('GITHUB_RUN_ID','');require(re.fullmatch('[1-9][0-9]{0,19}',run_id))
        job=a.ExpectedJob(int(run_id),int(workflow_id),os.environ.get('GITHUB_SHA',''),source_sha,a.scope_pin())
        now=int(time.time());window=admission.ReviewWindow(job,code_pin,now,now+900)
        admission.context(window,os.environ,socket.gethostname(),sys.platform,now)
        host=os.environ.pop('PGHOST');pw=os.environ.pop('PGPASSWORD');require(host and pw)
        STAGE='ACTOR_INVENTORY';channels=WindowsRing(APP);pins=channels.inventory()
        STAGE='TLS'
        with connect_host(host,pw) as conn:
            del host,pw
            result=run(conn,channels,pins,window)
        STAGE='OUTPUT';print(json.dumps(result,sort_keys=True,separators=(',',':')),flush=True);return 0
    except BaseException:
        print('G4_NATIVE_PREFLIGHT_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
