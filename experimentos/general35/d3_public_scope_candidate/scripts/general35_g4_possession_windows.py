"""Inactive Windows→WSL possession channel; no DB writes, plugin or dispatch.
Use only in a separately reviewed protected own-run/lease read-only preflight.
"""
import hashlib,subprocess,threading,time
from secrets import token_hex
from core import d3_possession_review35 as p,d3_public_scope35 as scope
from core.ring9_runtime import require,send_frame,recv_frame
from scripts.general35_ring9_windows import WindowsRing,ACCOUNTS,BOOT,actor_home,policy_inventory,linux_path

ACTOR_PIN='929a44379d7f91e84b731d519433b08f4b61391888cd718dc8f2f29a5cabd18a'
POSSESSION_PIN='479b5024633566a130528d61829bede1a1654c47232ba0a97b90247ae9663b75'
def expected_scope(plan,role,run_id):
    require(type(plan) is scope.Plan and role in scope.ASSIGNMENTS)
    t=plan.task(role)
    result={'domain':p.DOMAIN,'role':role,'actor':t.actor,'public':t.actor_public,
            'session':t.session,'nonce':t.nonce,'operation':t.operation,'municipality':t.municipality,
            'run_id':run_id,'attempt':1,'code_sha256':plan.code_pin,'plan_id':plan.id,
            'seal':plan.seal,'manifest_sha256':plan.manifest}
    p.check_scope(result,role);return result

def challenge(expected,ready,plan,now,nonce):
    require(type(plan) is scope.Plan and type(now) is int and plan.issued<=now<plan.expires)
    require(type(ready) is dict and set(ready)=={'role','actor','public','uid','gid','pid'})
    require(all(type(ready[k]) is type(expected[k]) and ready[k]==expected[k] for k in ('role','actor','public')))
    frame={**expected,'uid':ready['uid'],'gid':ready['gid'],'pid':ready['pid'],
           'issued':now,'expires':min(now+60,plan.expires),'challenge_nonce':nonce}
    digest=p.sha(frame);p.check(frame,expected['role'],digest,now,expected)
    return frame,digest

def prove_batch(app,channels,broker,ring,plan,run_id,*,lease,expected_plan_id):
    # Broker merely validates existing GEN2 registry; no effect connection needed.
    require(type(channels) is WindowsRing and channels.app==linux_path(str(app)) and channels.ready is not None and callable(lease)
            and lease() is True and type(plan) is scope.Plan and plan.id==expected_plan_id)
    scope.binding(broker,ring)
    wanted=scope.build_plan(broker,ring,{t.role:t.session for t in plan.tasks},
         {t.role:t.nonce for t in plan.tasks},issued=plan.issued,expires=plan.expires,code_pin=plan.code_pin)
    require(p.pack(plan.body)==p.pack(wanted.body))
    for name,pin in (('scripts/general35_g4_possession_actor_cli.py',ACTOR_PIN),('core/d3_possession_review35.py',POSSESSION_PIN)):
        require(hashlib.sha256((app/name).read_bytes()).hexdigest()==pin)
    items=[];observed=[]
    for role in scope.ASSIGNMENTS:
        require(lease() is True and int(time.time())<plan.expires)
        expected=expected_scope(plan,role,run_id);registered=channels.ready[role]
        require(registered['actor']==expected['actor'] and registered['public']==expected['public']
                and broker.auth.public[expected['actor']]==expected['public'])
        # No shell, no WSL root, no arbitrary command string; pinned one-shot script.
        cmd=[channels.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],
             '--cd',actor_home(role),'--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin',
             '/usr/bin/python3','-I','-B','-c',BOOT,channels.app+'/scripts/general35_g4_possession_actor_cli.py',
             ACTOR_PIN,channels.app,role,p.sha(expected)]
        with subprocess.Popen(cmd,env=channels.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            timer=threading.Timer(90,proc.kill)
            def send(raw):proc.stdin.write(raw);proc.stdin.flush()
            try:
                timer.start();send_frame(send,expected)
                ready=policy_inventory(proc.stdout.readline(1025),role)
                require(ready['pid'] not in channels.pids and {k:v for k,v in ready.items() if k!='pid'}==registered and lease() is True)
                channels.pids.add(ready['pid'])
                frame,pin=challenge(expected,ready,plan,int(time.time()),token_hex(16))
                send_frame(send,{'frame':frame,'frame_sha256':pin})
                proof=recv_frame(proc.stdout.readline);proc.stdin.close()
                require(proc.wait(12)==0 and not proc.stdout.read(1) and lease() is True)
                item={'frame':frame,'proof':proof,'role':role,'pin':pin,'public':bytes.fromhex(expected['public']),
                      'expected_scope':expected,'ready':ready}
                stamp=int(time.time());p.verify(**item,now=stamp);items.append(item);observed.append(stamp)
            finally:
                timer.cancel()
                if proc.poll() is None:proc.kill();proc.wait(6)
    require(lease() is True)
    now=int(time.time());require(now<plan.expires)
    receipt=p.verify_batch(tuple(items),now=now,observed=tuple(observed))
    require(lease() is True)
    return receipt
