"""Inactive P3 WSL channel; no launch or owner approval authority.
Caller must pin actual actor source and prove same GEN2 inventory and lease.
"""
from contextlib import contextmanager
import hashlib,subprocess,threading
from core import p3_public_review35 as review,p3_review_actor35 as actor
from core.ring9_runtime import require,send_frame,digest
from scripts.general35_ring9_windows import APP,ACCOUNTS,actor_home,BOOT,policy_inventory
ROLES=review.REVIEWERS
ACTOR_PIN='a924bf21333cde804337519bf336fb20da536b2f7464fe9fff967107b7832b44'
@contextmanager
def channel(channels,plan,lease,role,bundle):
    require(role in ROLES)
    require(channels.ready is not None and lease() is True)
    path=APP/'scripts/general35_p3_review_actor_cli.py'
    require(hashlib.sha256(path.read_bytes()).hexdigest()==ACTOR_PIN)
    require(plan['role']==role and channels.ready[role]['actor']==plan['actor'] and channels.ready[role]['public']==plan['public'])
    require(review.digest(bundle)==plan['evidence'])
    pkt={'plan':plan,'bundle':bundle,'plan_id':actor.validate(plan),'code_pin':plan['code']}
    cmd=[channels.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],'--cd',actor_home(role),
        '--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',
        BOOT,channels.app+'/scripts/general35_p3_review_actor_cli.py',ACTOR_PIN,channels.app,digest(pkt),role]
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
