"""GENERAL GEN2 LAB: direct channels to existing unprivileged WSL accounts.

No WSL root launch, new user, filesystem writes to actors, key export, privilege
change, or model/provider call. Protected manual workflow and preflight required.
"""
import hashlib, importlib.util, json, os, re, subprocess, sys, threading
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from core.colony_postgres_broker import Authenticator, Binding, Broker, canonical
from core.colony_registry import ColonyRegistry
from core.ring9_runtime import Ring, ROLES, digest, require, recv_frame, send_frame
from core.ring9_host_session import coordinate
from core.ring9_host_readback import HostReadback
from scripts import general35_pair_review as rev
from scripts.general35_session_lab import connect_host, exclusive

ACCOUNTS=dict(zip(ROLES,('general35g','general35m','general35f','general35e','general35c','general35o','general35v','general35n','general35k'),strict=True))
APP=Path(__file__).resolve().parents[1]
ACTOR_PIN='b3ec6c29f2f48ff58a024ebb9e3dda84afd489c0d97ef7ebbc381f22e88767c8'
RUNTIME_PIN='76f13c90fb45bb450ed0aa48365d8506024c867dfd74ca18a618297d88867c35'
ENDPOINT_PIN='fa9d0ea5ec3ac9c3ee8aaaf23e4448960edaeecc47174fca818dded43d225a6d'
PLAN_PIN='709d99c79ededf0092a4cc2318073b10cc7bd7a8ef9730501eeae1c0eb6749d6'
OLD_PIN='9217a641b47da18843a0aad72e3cfcdee944baf8af32a757c56c9bcc65dea5a6'
NEW_BUNDLE='fdf1a5c53c59e1d430bb14f9fbf24f9390708e3f6d85697e167f173de3f85c53'
EPOCH='eaf0c4fdc4d661c91f75aac9b708c8318b93cae23772f395297d2c9fe293a7f9'
PROPOSAL_PIN='2e71756f7018ff53b42fba9f796738fba9e2721ef06fd047fa8fcb7b406816d2'
BOOT="""import hashlib,pathlib,sys
p=pathlib.Path(sys.argv[1]);raw=p.read_bytes()
if hashlib.sha256(raw).hexdigest()!=sys.argv[2]:raise SystemExit('GEN2_ACTOR_PIN')
sys.argv=[str(p),*sys.argv[3:]]
exec(compile(raw,str(p),'exec'),{'__name__':'__main__','__file__':str(p)})
"""
SAFE_ENV={'SYSTEMROOT','SYSTEMDRIVE','WINDIR','USERPROFILE','LOCALAPPDATA','TEMP','TMP','USERNAME','COMPUTERNAME'}

def linux_path(value):
    """No shell/wslpath quoting; accept only absolute local Windows drive paths."""
    p=PureWindowsPath(value)
    require(p.is_absolute() and re.fullmatch('[A-Za-z]:',p.drive) and all(s not in ('.','..') and all(ord(c)>=32 and ord(c)<127 for c in s) for s in p.parts[1:]))
    return '/mnt/'+p.drive[0].lower()+'/'+'/'.join(p.parts[1:])

def actor_home(role):
    require(role in ACCOUNTS)
    return ('/var/lib/general35-pair/' if role in ('general','micelio') else '/var/lib/general35-expansion/')+role

def policy_inventory(raw, role):
    def unique(pairs):
        result=dict(pairs);require(len(result)==len(pairs));return result
    value=json.loads(raw,object_pairs_hook=unique)
    require(type(value) is dict and value.keys()=={'role','actor','public','uid','gid','pid'} and value['role']==role and
            type(value['actor']) is str and re.fullmatch('new35-[0-9a-f]{32}',value['actor']) and
            type(value['public']) is str and re.fullmatch('[0-9a-f]{64}',value['public']) and
            all(type(value[k]) is int and value[k]>0 for k in ('uid','gid','pid')) and canonical(value)+b'\n'==raw)
    return value

class WindowsRing:
    def __init__(self,app=APP):
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
        self.env={k:v for k,v in os.environ.items() if k.upper() in SAFE_ENV}
        system=Path(os.environ['SystemRoot'])/'System32';self.env['PATH']=str(system);self.exe=str(system/'wsl.exe')
        self.app=linux_path(str(app)); self.actor=self.app+'/scripts/general35_ring9_actor_cli.py'
        # Only direct WSL execution as each previously provisioned user. No root or shell.
        self.pids=set(); self.ready=None
        for path,pin in ((app/'scripts/general35_ring9_actor_cli.py',ACTOR_PIN),(app/'core/ring9_runtime.py',RUNTIME_PIN),(app/'core/ring9_actor_session.py',ENDPOINT_PIN)):
            require(hashlib.sha256(path.read_bytes()).hexdigest()==pin)
    def command(self,role,mode,*rest):
        require(role in ACCOUNTS and mode in ('inventory','session'))
        return [self.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],'--cd',actor_home(role),
                '--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOT,self.actor,ACTOR_PIN,mode,role,*rest]
    def inventory(self):
        result={}
        for role in ROLES:
            p=subprocess.run(self.command(role,'inventory'),env=self.env,input=b'',capture_output=True,timeout=25,check=True)
            require(not p.stderr and 0<len(p.stdout)<1024)
            result[role]=policy_inventory(p.stdout,role)
        require(all(len({r[k] for r in result.values()})==9 for k in ('actor','public','uid','gid','pid')))
        self.ready={r:{k:v for k,v in result[r].items() if k!='pid'} for r in ROLES}
        self.pids={r['pid'] for r in result.values()}
        return self.ready
    @contextmanager
    def channel(self,role,phase,session):
        require(self.ready is not None and role in ROLES and type(phase) is int and phase in (1,2,3))
        config={'seal':self.ring.seal,'actors':dict(self.ring.actors)}
        cmd=self.command(role,'session',self.app,RUNTIME_PIN,ENDPOINT_PIN,str(phase),session,digest(config))
        with subprocess.Popen(cmd,env=self.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            timer=threading.Timer(120,proc.kill)
            def send(line):proc.stdin.write(line);proc.stdin.flush()
            try:
                timer.start();send_frame(send,config)
                response=proc.stdout.readline(1025);require(len(response)<=1024)
                ident=policy_inventory(response,role)
                require(ident['pid'] not in self.pids and {k:v for k,v in ident.items() if k!='pid'}==self.ready[role]);self.pids.add(ident['pid'])
                yield proc.stdout.readline,send
                proc.stdin.close();require(proc.wait(12)==0 and not proc.stdout.read(1))
            finally:
                timer.cancel()
                if proc.poll() is None:proc.kill();proc.wait(6)
    def validate_after(self):
        previous=self.ready;require(self.inventory()==previous)

def load_plan():
    path=APP/'experimentos/general35/gen2_candidate/scripts/general35_expand_plan.py';raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==PLAN_PIN)
    spec=importlib.util.spec_from_file_location('ring9_plan',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def binding(pins,connect):
    plan=load_plan();old={r:{k:pins[r][k] for k in ('actor','public')} for r in rev.ACCOUNTS}
    old_users={r:(pins[r]['uid'],pins[r]['gid']) for r in rev.ACCOUNTS}
    new={r:{k:pins[r][k] for k in ('actor','public')} for r in plan.ROLES}
    new_users={r:(pins[r]['uid'],pins[r]['gid']) for r in plan.ROLES}
    inventory=APP/'docs/missoes/role_inventory35.json'
    proposed=plan.next_plan(old,old_users,new,new_users,old_pin=OLD_PIN,new_bundle=NEW_BUNDLE,epoch=EPOCH,prior_epochs=frozenset({rev.EPOCH}),inventory=inventory)
    require(rev.digest([plan.DOMAIN,proposed])==PROPOSAL_PIN)
    reg=ColonyRegistry(proposed['manifest'],inventory_path=inventory)
    auth=Authenticator({a:bytes.fromhex(v[1]) for a,v in proposed['principals'].items()},audience=rev.AUDIENCE,epoch=EPOCH,generation=2,manifest_digest=reg.digest)
    broker=Broker(connect,auth,reg,{a.agent_id:Binding(a.agent_id,'general35_'+a.role,a.runtime_binding) for a in reg.list_agents()})
    require(broker.seal==proposed['seal'])
    return broker,Ring(broker.seal,{r:pins[r]['actor'] for r in ROLES})

def launch():
    stage='bootstrap'
    try:
        mode=os.environ.pop('RING35_MODE'); host=os.environ.pop('PGHOST'); password=os.environ.pop('PGPASSWORD')
        require(mode in ('PREFLIGHT_ONLY','RUN_GEN2_RING9_ONCE'))
        expected={'RUNNER_NAME':'GENERAL-LAB-WINDOWS','GITHUB_ACTOR':'edmilsonalmeida-ai','GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REPOSITORY':'edmilsonalmeida-ai/general-comandante','GITHUB_REPOSITORY_ID':'1389293938','GITHUB_ACTOR_ID':'334182461','GITHUB_RUN_ATTEMPT':'1'}
        require(all(os.environ.get(k)==v for k,v in expected.items()))
        stage='actor_inventory'; channels=WindowsRing(); pins=channels.inventory()
        stage='tls';
        with connect_host(host,password) as conn:
            del password
            exclusive(conn)
            stage='binding'; broker,ring=binding(pins,lambda:conn);channels.ring=ring
            stage='readback'; snapshot=HostReadback(conn,broker,ring)()
            require(all(snapshot[k]==[] for k in ('sessions','receipts','messages','acks','memories')))
            if mode=='PREFLIGHT_ONLY':
                channels.validate_after();print('GEN2_RING9_PREFLIGHT_OK actors=9 receipts_gen2=0 provider_calls=0',flush=True);return 0
            stage='signed_sessions';summary=coordinate(conn,broker,ring,channels.channel)
            stage='binding_readback';channels.validate_after()
            print(json.dumps({**summary,'signer_process_channels_verified':27},sort_keys=True),flush=True)
        return 0
    except Exception:
        # Never print private inventory, requests, credentials, tracebacks or raw DB rows.
        print('GEN2_RING9_STOP',stage,'RECONCILE_READ_ONLY',flush=True);return 1

if __name__=='__main__':sys.exit(launch())
