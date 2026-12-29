"""Inactive protected P3 reviewer launcher. Never a general plugin grant."""
import json,os,re,socket,sys,time
from secrets import token_hex
from uuid import uuid4
from core import d3_pilot_approval35 as a,d3_pilot_https35 as https,d3_pilot_file_anchor35 as files
from core import p3_review_journal35 as journal,p3_review_runtime35 as runtime,p3_public_review35 as review
from core.p3_review_anchor35 import FINAL,review_bundle
from core.ring9_runtime import require
from core.ring9_host_readback import LOCK_QUERY,HostReadback
from core.p2_coordinator35 import stable_snapshot
from scripts.general35_retention_lab import SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import APP,WindowsRing,binding
from scripts.general35_session_lab import exclusive
from scripts.general35_g4_signed_connect import connect_host
from scripts.general35_p3_review_channel import channel
ROLES=review.REVIEWERS
POSSESSION="403301fceb8d3aceb1a42c46cfca1e2c0744cc4b400f8bc6f487abfce11342e4"
STAGE="ENVIRONMENT"
def context(job):
    require(type(job) is a.ExpectedJob and sys.platform=='win32' and sys.flags.isolated==1
        and sys.flags.dont_write_bytecode==1 and sys.flags.no_site==1 and socket.gethostname()=='DESKTOP-17H2JDJ')
    wanted={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REPOSITORY':a.REPO,
        'GITHUB_REPOSITORY_ID':str(a.REPO_ID),'GITHUB_REPOSITORY_OWNER':a.OWNER,'GITHUB_ACTOR':a.OWNER,
        'GITHUB_ACTOR_ID':str(a.OWNER_ID),'GITHUB_TRIGGERING_ACTOR':a.OWNER,'GITHUB_REF':'refs/heads/main',
        'GITHUB_SHA':job.head_sha,'GITHUB_WORKFLOW_SHA':job.head_sha,'GITHUB_RUN_ID':str(job.run_id),
        'GITHUB_RUN_ATTEMPT':'1','GITHUB_WORKFLOW_REF':a.REPO+'/'+a.PATH+'@refs/heads/main',
        'RUNNER_NAME':'GENERAL-LAB-WINDOWS','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'self-hosted'}
    require(all(os.environ.get(k)==v for k,v in wanted.items()) and os.environ.get('RUNNER_DEBUG')!='1')
    return job.id
def run(conn,channels,pins,job,code_pin):
    global STAGE
    STAGE="LEASE";exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone();require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE="BINDING";broker,ring=binding(pins,lambda:conn);channels.ring=ring
    reader=HostReadback(conn,broker,ring)
    initial=stable_snapshot(reader());bundle=review_bundle(initial,broker,ring);bundle_pin=review.digest(bundle)
    before=review.digest(initial);require(before==FINAL);del initial
    STAGE="CARRY";completed=[]
    with files.pilot_file_scope(conn,broker,lease=lease) as (verify_files,origin):
        require(review.digest(stable_snapshot(reader()))==before and lease() is True and verify_files() is True)
        for role in ROLES:
            require(len(completed)==ROLES.index(role) and review.digest(bundle)==bundle_pin)
            STAGE="APPROVAL";start=int(time.time());context(job)
            package,transport=https._collect_package(job,expected_job_sha256=job.id)
            finish=int(time.time());require(0<=finish-start<=28 and all(start<=x["observed"]<=finish for x in package.values()))
            require(lease() is True and verify_files() is True and int(time.time())-finish<=30)
            plan=runtime.build_plan(broker,ring,role,str(uuid4()),token_hex(32),code_pin,finish,finish+1500,bundle)
            pid=runtime.validate(plan)
            review_pin=review.digest(["P3-REVIEW-OWN-RUN-V2",job.id,transport,pid,role,plan["evidence"],before,POSSESSION])
            meta={"job":job.id,"plan":pid,"review":review_pin,"approval_transport":transport,"before":before,
                  "code":code_pin,"possession":POSSESSION,"role":journal.digest([journal.DOMAIN,role])}
            del package
            require(context(job)==meta["job"] and lease() is True and verify_files() is True)
            STAGE="ADMISSION"
            with journal.new_pilot(origin,verify_files,lease,meta,role) as j:
                require(j.seq==0 and int(time.time())+1320<plan["expires"])
                STAGE="ACTOR"
                with channel(channels,plan,lease,role,bundle) as (receive,send):
                    STAGE="REVIEW_EFFECT"
                    result=runtime.execute_review(conn,broker,ring,plan,j,bundle=bundle,expected_meta=meta,expected_before=before,
                        lease=lease,verify_files=verify_files,receive=receive,send=send)
                STAGE="FINAL_READBACK";require(j.seq==6 and lease() is True and verify_files() is True)
                j.verify(False);identity=journal.digest(j.ident);require(j.summary()==result["journal_chain_sha256"])
            channels.validate_after();after=stable_snapshot(reader())
            require(lease() is True and verify_files() is True and review.digest(after)==result["final_snapshot_sha256"])
            n=len(completed)+1
            require(len(after["receipts"])==295+3*n and len(after["sessions"])==52+n and len(after["memories"])==59+n
                and len(after["messages"])==26 and len(after["acks"])==26 and all(s["closed"] is True for s in after["sessions"])
                and after["old_receipt_count"]==77)
            item={**result,"status":"P3_REVIEW_ROLE_NATIVE_MATCH","ordinal":n,"before_snapshot_sha256":before,
                  "journal_identity_sha256":identity,"review_sha256":review_pin,"approval_transport_sha256":transport,
                  "receipt_bundle_sha256":plan["evidence"],"public_manifest_sha256":review.digest(review.public_manifest()),"actual_actor_channel_verified":True,"native_durable_fence_verified":True,
                  "prior_historical_preserved":77,"prior_gen2_preserved":295+3*(n-1)}
            before=result["final_snapshot_sha256"];completed.append(role);print(json.dumps(item,sort_keys=True,separators=(",",":")),flush=True)
        require(tuple(completed)==ROLES and review.digest(bundle)==bundle_pin and lease() is True and verify_files() is True)
    STAGE="LEASE_RELEASE"
    require(lease() is True and conn.execute("SELECT pg_advisory_unlock(350026,350035)").fetchone()==(True,))
    require(conn.execute(LOCK_QUERY).fetchone()==(False,))
    return {"status":"P3_REVIEW_BATCH_NATIVE_MATCH","completed_roles":completed,"new_receipts":6,"new_sessions":2,"new_memory_refs":2,
        "final_snapshot_sha256":before,"lease_released":True,"prior_historical_preserved":77,"prior_gen2_preserved":295,
        "provider_calls":0,"actual_get_calls":0,"operational_go":False,"semantic_learning_proven":False,
        "receipt_bundle_sha256":bundle_pin,"audited_receipt_count":16,"scope":"sanitized_receipt_metadata_integrity_only","raw_receipt_signatures_independently_checked":False}
def launch(workflow_id,source_sha,code_pin):
    global STAGE
    STAGE='ENVIRONMENT'
    try:
        require(type(workflow_id) is str and re.fullmatch('[1-9][0-9]{0,19}',workflow_id)
                and type(source_sha) is str and re.fullmatch('[0-9a-f]{64}',source_sha)
                and type(code_pin) is str and re.fullmatch('[0-9a-f]{64}',code_pin))
        run_id=os.environ.get('GITHUB_RUN_ID','');require(re.fullmatch('[1-9][0-9]{0,19}',run_id))
        job=a.ExpectedJob(int(run_id),int(workflow_id),os.environ.get('GITHUB_SHA',''),source_sha,a.scope_pin());context(job)
        host=os.environ.pop('PGHOST');pw=os.environ.pop('PGPASSWORD');require(host and pw)
        STAGE='ACTOR_INVENTORY';channels=WindowsRing(APP);pins=channels.inventory()
        STAGE='TLS'
        with connect_host(host,pw) as conn:
            del host,pw;result=run(conn,channels,pins,job,code_pin)
        STAGE='OUTPUT';print(json.dumps(result,sort_keys=True,separators=(',',':')),flush=True);return 0
    except BaseException:
        print('P3_REVIEW_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
