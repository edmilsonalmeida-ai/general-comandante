"""Fixed WSL actor channel, existing distinct identities only."""
import hashlib,subprocess,threading
from contextlib import contextmanager
from core.ring9_runtime import digest,require,send_frame,ROLES
from scripts.general35_retention_windows import WindowsD2Ring
from scripts.general35_ring9_windows import ACCOUNTS,APP,BOOT,actor_home,policy_inventory
CARRY_CLI_PIN='fa288f1be512cf82ce473d5e3c7d75fe05838bdfc6000f2765fa70781437db55'
class WindowsCarryRing(WindowsD2Ring):
    def __init__(self,app=APP):
        super().__init__(app)
        require(hashlib.sha256((app/'scripts/general35_retention_carry_actor_cli.py').read_bytes()).hexdigest()==CARRY_CLI_PIN)
        self.carry_actor=self.app+'/scripts/general35_retention_carry_actor_cli.py'
    def carry_command(self,role,mode,*rest):
        require(role in ACCOUNTS and mode in ('d2-inventory','d2-carry-retention'))
        return [self.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],
                '--cd',actor_home(role),'--exec','/usr/bin/env','-i','LANG=C.UTF-8','PATH=/usr/bin:/bin',
                '/usr/bin/python3','-I','-B','-c',BOOT,self.carry_actor,CARRY_CLI_PIN,mode,role,self.app,*rest]
    def d2_inventory(self):
        require(self.ready is not None)
        result={}
        for role in ROLES:
            proc=subprocess.run(self.carry_command(role,'d2-inventory'),env=self.env,input=b'',
                                capture_output=True,timeout=25,check=True)
            require(not proc.stderr and 0<len(proc.stdout)<1024)
            ident=policy_inventory(proc.stdout,role)
            require(ident['pid'] not in self.pids and {k:v for k,v in ident.items() if k!='pid'}==self.ready[role])
            self.pids.add(ident['pid']);result[role]={k:v for k,v in ident.items() if k!='pid'}
        require(result==self.ready);return result
    @contextmanager
    def carry_channel(self,role,cycle,plan,receipt,opaque):
        require(self.ready is not None and role in ROLES and self.ring.seal==cycle.ring.seal
                and self.ring.actors==cycle.ring.actors and type(opaque) is frozenset)
        retention={'seal':cycle.ring.seal,'actors':dict(cycle.ring.actors),
                   'd1_cycle':cycle.prior.cycle.id,'d1_chain':cycle.prior.chain,
                   'd1_receipts':cycle.prior.receipt_set,'nonce':cycle.nonce,'sessions':dict(cycle.sessions)}
        carry={'plan_sha256':plan}
        if role==ROLES[0]:
            require(type(receipt) is dict and len(opaque)==2)
            carry.update({k:receipt[k] for k in ('request_sha256','result_sha256','receipt_id')})
        else:require(receipt is None)
        config={'retention':retention,'carry':carry,'legacy':sorted(opaque)}
        cmd=self.carry_command(role,'d2-carry-retention',cycle.sessions[role],digest(config))
        with subprocess.Popen(cmd,env=self.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            timer=threading.Timer(180,proc.kill)
            def send(line):proc.stdin.write(line);proc.stdin.flush()
            try:
                timer.start();send_frame(send,config)
                ident=policy_inventory(proc.stdout.readline(1025),role)
                require(ident['pid'] not in self.pids and {k:v for k,v in ident.items() if k!='pid'}==self.ready[role])
                self.pids.add(ident['pid']);yield proc.stdout.readline,send
                proc.stdin.close();require(proc.wait(12)==0 and not proc.stdout.read(1))
            finally:
                timer.cancel()
                if proc.poll() is None:proc.kill();proc.wait(6)
