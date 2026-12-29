"""Inactive six-role protected sequence. Never replays Forrageiras."""
from contextlib import contextmanager
import hashlib,json,os,re,socket,subprocess,sys,threading,time
from secrets import token_hex
from uuid import uuid4
from core import d3_pilot_approval35 as a,d3_pilot_https35 as https
from core import d3_public_scope35 as scope,d3_pilot_file_anchor35 as files
from core import d3_pilot_journal35 as journal,d3_pilot_effect35 as effect,p2_d3_carry_anchor35 as anchor
from core.ring9_runtime import require,send_frame,digest
from core.g4_ring6_anchor35 import PILOT2_PIN,project_pilot2
from core.ring9_host_readback import LOCK_QUERY,HostReadback
from core.p2_coordinator35 import stable_snapshot
from scripts.general35_retention_lab import SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import APP,WindowsRing,ACCOUNTS,actor_home,BOOT,policy_inventory,binding
from scripts.general35_session_lab import exclusive
from scripts.general35_g4_signed_connect import connect_host
ACTOR_PIN='1ee285e3e0b4585b17df4475ca42570052ff05d09fabc21cb44a8c7a14114c68'
POSSESSION='403301fceb8d3aceb1a42c46cfca1e2c0744cc4b400f8bc6f487abfce11342e4'
ROLES=('engenharia','ciencias','operacoes','governanca','vigia','conselho');STAGE='ENVIRONMENT'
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
def channel(channels,plan,lease,role):
    require(role in ROLES)
    require(channels.ready is not None and lease() is True)
    path=APP/'scripts/general35_g4_pilot_actor_cli.py'
    require(hashlib.sha256(path.read_bytes()).hexdigest()==ACTOR_PIN)
    pkt={'plan':plan.body,'plan_id':plan.id,'code_pin':plan.code_pin}
    cmd=[channels.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],'--cd',actor_home(role),
        '--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',
        BOOT,channels.app+'/scripts/general35_g4_pilot_actor_cli.py',ACTOR_PIN,channels.app,digest(pkt),role]
    with subprocess.Popen(cmd,env=channels.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        timer=threading.Timer(1310,proc.kill)
        def send(line):proc.stdin.write(line);proc.stdin.flush()
        try:
            timer.start();send_frame(send,pkt)
            raw=proc.stdout.readline(1025);require(0<len(raw)<=1024)
            ident=policy_inventory(raw,role);require(ident['pid'] not in channels.pids and {k:v for k,v in ident.items() if k!='pid'}==channels.ready[role])
            channels.pids.add(ident['pid']);require(lease() is True)
            yield proc.stdout.readline,send
            proc.stdin.close();require(proc.wait(12)==0 and not proc.stdout.read(1) and lease() is True)
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill();proc.wait(6)

def run(conn,channels,pins,job,code_pin):
    global STAGE
    STAGE='LEASE';exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone();require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,lambda:conn);channels.ring=ring
    reader=HostReadback(conn,broker,ring)
    initial=stable_snapshot(reader());project_pilot2(initial)
    before_pin=scope.hash_obj(initial);require(before_pin==PILOT2_PIN);del initial
    STAGE='CARRY'
    completed=[]
    with files.pilot_file_scope(conn,broker,lease=lease) as (verify_files,origin):
        require(scope.hash_obj(stable_snapshot(reader()))==before_pin and lease() is True and verify_files() is True)
        for role in ROLES:
            require(len(completed)==ROLES.index(role))
            STAGE='APPROVAL';start=int(time.time());context(job)
            package,transport=https._collect_package(job,expected_job_sha256=job.id)
            finish=int(time.time());require(0<=finish-start<=28 and all(start<=x['observed']<=finish for x in package.values()))
            require(lease() is True and verify_files() is True and int(time.time())-finish<=30)
            plan=scope.build_plan(broker,ring,{r:str(uuid4()) for r in scope.ASSIGNMENTS},
                    {r:token_hex(16) for r in scope.ASSIGNMENTS},issued=finish,expires=finish+1500,code_pin=code_pin)
            op,code=scope.ASSIGNMENTS[role]
            review=scope.hash_obj(['G4-RING6-OWN-RUN-V1',job.id,transport,plan.id,role,op,code,before_pin,POSSESSION])
            meta={'job':job.id,'plan':plan.id,'review':review,'approval_transport':transport,'before':before_pin,
                  'code':code_pin,'possession':POSSESSION,'role':journal.digest([journal.DOMAIN,role])}
            del package
            require(context(job)==meta['job'] and lease() is True and verify_files() is True)
            STAGE='ADMISSION'
            with journal.new_pilot(origin,verify_files,lease,meta,role) as j:
                require(j.seq==0 and int(time.time())+1320<plan.expires)
                STAGE='ACTOR'
                with channel(channels,plan,lease,role) as (receive,send):
                    STAGE='PILOT_EFFECT'
                    result=effect.execute_pilot(conn,broker,ring,plan,j,role=role,expected_plan_id=plan.id,
                          expected_before=before_pin,expected_meta=meta,lease=lease,verify_files=verify_files,receive=receive,send=send)
                STAGE='FINAL_READBACK';require(j.seq==10 and lease() is True and verify_files() is True)
                j.verify(False);identity=journal.digest(j.ident);chain=j.summary()
            channels.validate_after()
            after=stable_snapshot(reader())
            require(lease() is True and verify_files() is True and scope.hash_obj(after)==result["final_snapshot_sha256"])
            n=len(completed)+1
            require(len(after['receipts'])==271+4*n and len(after['sessions'])==46+n and len(after['memories'])==47+2*n
                    and len(after['messages'])==26 and len(after['acks'])==26 and all(s['closed'] is True for s in after['sessions'])
                    and after['old_receipt_count']==77)
            item={**result,'status':'G4_RING6_ROLE_NATIVE_MATCH','ordinal':n,'operation':op,'municipality':code,
                  'before_snapshot_sha256':before_pin,'journal_identity_sha256':identity,'journal_chain_sha256':chain,
                  'review_sha256':review,'approval_transport_sha256':transport,'actual_actor_channel_verified':True,
                  'native_durable_fence_verified':True,'prior_historical_preserved':77,'prior_gen2_preserved':271+4*(n-1)}
            before_pin=result['final_snapshot_sha256'];completed.append(role)
            print(json.dumps(item,sort_keys=True,separators=(',',':')),flush=True)
        require(tuple(completed)==ROLES and lease() is True and verify_files() is True)
    STAGE='LEASE_RELEASE'
    require(lease() is True and conn.execute('SELECT pg_advisory_unlock(350026,350035)').fetchone()==(True,))
    require(conn.execute(LOCK_QUERY).fetchone()==(False,))
    return {'status':'G4_RING6_BATCH_NATIVE_MATCH','completed_roles':completed,'actual_public_get_calls':6,
        'broker_receipts_new':24,'new_sessions':6,'new_memory_refs':12,'final_snapshot_sha256':before_pin,
        'lease_released':True,'prior_historical_preserved':77,'prior_gen2_preserved':271,
        'provider_calls':0,'paid_usd':0,'operational_go':False,'semantic_learning_proven':False}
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
        print('G4_RING6_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
