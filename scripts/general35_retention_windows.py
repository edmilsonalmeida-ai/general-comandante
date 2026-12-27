"""D2 host private channels; exact existing unprivileged WSL users.
No standalone dispatch, no installation, no key export, no provider.
"""
import hashlib,subprocess,threading
from contextlib import contextmanager
from core.ring9_runtime import digest,require,send_frame
from scripts.general35_ring9_windows import WindowsRing,ACCOUNTS,APP,BOOT,actor_home,policy_inventory

D2_CLI_PIN='02e52e1105832368b04ae8cef2b3a719079266c1c24dcc18ab54e77e5d78de65'
class WindowsD2Ring(WindowsRing):
    def __init__(self,app=APP):
        super().__init__(app)
        require(hashlib.sha256((app/'scripts/general35_retention_actor_cli.py').read_bytes()).hexdigest()==D2_CLI_PIN)
        self.d2_actor=self.app+'/scripts/general35_retention_actor_cli.py'
    def _command(self,role,mode,*rest):
        require(role in ACCOUNTS and mode in ('d2-inventory','d2-retention'))
        return [self.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],
                '--cd',actor_home(role),'--exec','/usr/bin/env','-i','LANG=C.UTF-8',
                'PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOT,
                self.d2_actor,D2_CLI_PIN,mode,role,self.app,*rest]
    def d2_inventory(self):
        require(self.ready is not None)
        result={}
        for role in ACCOUNTS:
            proc=subprocess.run(self._command(role,'d2-inventory'),env=self.env,input=b'',
                                capture_output=True,timeout=25,check=True)
            require(not proc.stderr and 0<len(proc.stdout)<1024)
            row=policy_inventory(proc.stdout,role)
            require(row['pid'] not in self.pids and {k:v for k,v in row.items() if k!='pid'}==self.ready[role])
            self.pids.add(row['pid']);result[role]={k:v for k,v in row.items() if k!='pid'}
        require(result==self.ready);return result
    @contextmanager
    def d2_channel(self,role,cycle):
        require(self.ready is not None and role in ACCOUNTS and self.ring.seal==cycle.ring.seal
                and self.ring.actors==cycle.ring.actors)
        config={'seal':cycle.ring.seal,'actors':dict(cycle.ring.actors),
                'd1_cycle':cycle.prior.cycle.id,'d1_chain':cycle.prior.chain,
                'd1_receipts':cycle.prior.receipt_set,'nonce':cycle.nonce,
                'sessions':dict(cycle.sessions)}
        cmd=self._command(role,'d2-retention',cycle.sessions[role],digest(config))
        with subprocess.Popen(cmd,env=self.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            timer=threading.Timer(120,proc.kill)
            def send(line):proc.stdin.write(line);proc.stdin.flush()
            try:
                timer.start();send_frame(send,config)
                ident=policy_inventory(proc.stdout.readline(1025),role)
                require(ident['pid'] not in self.pids and {k:v for k,v in ident.items() if k!='pid'}==self.ready[role])
                self.pids.add(ident['pid'])
                yield proc.stdout.readline,send
                proc.stdin.close();require(proc.wait(12)==0 and not proc.stdout.read(1))
            finally:
                timer.cancel()
                if proc.poll() is None:proc.kill();proc.wait(6)
