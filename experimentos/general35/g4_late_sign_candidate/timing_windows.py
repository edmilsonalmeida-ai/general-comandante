"""Inactive protected one-role entrypoint; no workflow installed by this file."""
from contextlib import contextmanager
import hashlib,json,os,re,socket,subprocess,sys,threading,time
from secrets import token_hex
from uuid import uuid4
from core import d3_pilot_approval35 as a,d3_pilot_https35 as https
from core import d3_public_scope35 as scope,d3_pilot_file_anchor35 as files
from core import d3_pilot_timing_journal35 as journal,d3_pilot_timing35 as effect,p2_d3_carry_anchor35 as anchor
from core.ring9_runtime import require,send_frame,digest
from core.ring9_host_readback import LOCK_QUERY,HostReadback
from core.p2_coordinator35 import stable_snapshot
from scripts.general35_retention_lab import SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import APP,WindowsRing,ACCOUNTS,actor_home,BOOT,policy_inventory,binding
from scripts.general35_session_lab import exclusive
from scripts.general35_g4_signed_connect import connect_host
ACTOR_PIN='c8d920c78e40aa6668e14ed2e5fdbc26fd516a144fd16d5a2952d663b4a87bb2'
POSSESSION='403301fceb8d3aceb1a42c46cfca1e2c0744cc4b400f8bc6f487abfce11342e4'
ROLE='forrageiras';STAGE='ENVIRONMENT'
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
@contextmanager
def channel(channels,plan,lease):
    require(channels.ready is not None and lease() is True)
    path=APP/'scripts/general35_g4_pilot_actor_cli.py'
    require(hashlib.sha256(path.read_bytes()).hexdigest()==ACTOR_PIN)
    pkt={'plan':plan.body,'plan_id':plan.id,'code_pin':plan.code_pin}
    cmd=[channels.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[ROLE],'--cd',actor_home(ROLE),
        '--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',
        BOOT,channels.app+'/scripts/general35_g4_pilot_actor_cli.py',ACTOR_PIN,channels.app,digest(pkt)]
    with subprocess.Popen(cmd,env=channels.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        timer=threading.Timer(360,proc.kill)
        def send(line):proc.stdin.write(line);proc.stdin.flush()
        try:
            timer.start();send_frame(send,pkt)
            raw=proc.stdout.readline(1025);require(0<len(raw)<=1024)
            ident=policy_inventory(raw,ROLE);require(ident['pid'] not in channels.pids and {k:v for k,v in ident.items() if k!='pid'}==channels.ready[ROLE])
            channels.pids.add(ident['pid']);require(lease() is True)
            yield proc.stdout.readline,send
            proc.stdin.close();require(proc.wait(12)==1 and not proc.stdout.read(1) and lease() is True)
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill();proc.wait(6)

def run(conn,channels,pins,job,code_pin):
    global STAGE
    STAGE='LEASE';exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone();require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,lambda:conn);channels.ring=ring
    STAGE='CARRY'
    with files.pilot_file_scope(conn,broker,lease=lease) as (verify_files,origin):
        require(lease() is True and verify_files() is True)
        STAGE='APPROVAL';start=int(time.time());context(job)
        package,transport=https._collect_package(job,expected_job_sha256=job.id)
        finish=int(time.time());require(0<=finish-start<=28 and all(start<=x['observed']<=finish for x in package.values()))
        require(lease() is True and verify_files() is True and int(time.time())-finish<=30)
        plan=scope.build_plan(broker,ring,{role:str(uuid4()) for role in scope.ASSIGNMENTS},
                {role:token_hex(16) for role in scope.ASSIGNMENTS},issued=finish,expires=finish+480,code_pin=code_pin)
        review=scope.hash_obj(['G4-FORRAGEIRAS-TIMING-NO-EFFECT-OWN-RUN',job.id,transport,plan.id,ROLE,5104203,anchor.CURRENT_PIN,POSSESSION])
        meta={'job':job.id,'plan':plan.id,'review':review,'approval_transport':transport,'before':anchor.CURRENT_PIN,'code':code_pin,'possession':POSSESSION}
        del package
        require(context(job)==meta['job'] and lease() is True and verify_files() is True)
        STAGE='ADMISSION'
        with journal.new_pilot(origin,verify_files,lease,meta) as j:
            require(j.seq==0 and int(time.time())+300<plan.expires)
            STAGE='ACTOR'
            with channel(channels,plan,lease) as (receive,send):
                STAGE='TIMING_OPEN'
                result=effect.measure_open(conn,broker,ring,plan,j,expected_plan_id=plan.id,expected_before=anchor.CURRENT_PIN,
                      expected_meta=meta,lease=lease,verify_files=verify_files,receive=receive,send=send)
                # No broker receipt sent; channel closes stdin, requires actor STOP/EOF, then verifies lease.
            STAGE='FINAL_READBACK';require(j.seq==1 and lease() is True and verify_files() is True)
            j.verify(False);identity=journal.digest(j.ident);chain=j.summary()
        channels.validate_after();require(lease() is True and verify_files() is True
            and scope.hash_obj(stable_snapshot(HostReadback(conn,broker,ring)()))==result["source_snapshot_sha256"])
    STAGE='LEASE_RELEASE'
    require(lease() is True and conn.execute('SELECT pg_advisory_unlock(350026,350035)').fetchone()==(True,))
    require(conn.execute(LOCK_QUERY).fetchone()==(False,))
    return {**result,'status':'G4_OPEN_TIMING_NO_EFFECT_NATIVE','journal_identity_sha256':identity,'journal_chain_sha256':chain,'review_sha256':review,
            'approval_transport_sha256':transport,'lease_released':True,'prior_historical_preserved':77,'prior_gen2_preserved':267,
            'actual_actor_channel_verified':True,'native_timing_journal_verified':True}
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
        print('G4_TIMING_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
