"""Inactive P2 private host-channel adapter. No standalone entry point.
Caller MUST hold existing GEN2 exclusive lease, admission journal and host pins.
No dispatch or retry is implemented here.
"""
import hashlib, subprocess, threading
from contextlib import contextmanager
from core.ring9_runtime import digest, require, send_frame
from scripts.general35_ring9_windows import WindowsRing, ACCOUNTS, APP, BOOT, actor_home, policy_inventory

P2_CLI_PIN='f8fa4db20e9d3d22eee9ce0e46acf2e303608cd8576c157b1d22a8a0ef1e89be'

class WindowsP2Ring(WindowsRing):
    def __init__(self,app=APP):
        super().__init__(app)
        require(hashlib.sha256((app/'scripts/general35_p2_actor_cli.py').read_bytes()).hexdigest()==P2_CLI_PIN)
        self.p2_actor=self.app+'/scripts/general35_p2_actor_cli.py'

    def p2_inventory(self):
        """All nine real accounts must load the pinned P2 modules before admission."""
        require(self.ready is not None)
        result={}
        for role in ACCOUNTS:
            cmd=[self.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],
                 '--cd',actor_home(role),'--exec','/usr/bin/env','-i','LANG=C.UTF-8',
                 'PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOT,
                 self.p2_actor,P2_CLI_PIN,'p2-inventory',role,self.app]
            p=subprocess.run(cmd,env=self.env,input=b'',capture_output=True,timeout=25,check=True)
            require(not p.stderr and 0<len(p.stdout)<1024)
            row=policy_inventory(p.stdout,role)
            require(row['pid'] not in self.pids and {k:v for k,v in row.items() if k!='pid'}==self.ready[role])
            self.pids.add(row['pid']);result[role]={k:v for k,v in row.items() if k!='pid'}
        require(result==self.ready)
        return result

    @contextmanager
    def p2_channel(self,role,cycle):
        # Deliberately separate from ring9.channel; preserve historical pins/modes.
        require(self.ready is not None and role in ACCOUNTS and self.ring.seal==cycle.ring.seal
                and self.ring.actors==cycle.ring.actors)
        config={'seal':cycle.ring.seal,'actors':dict(cycle.ring.actors),
                'nonce':cycle.nonce,'sessions':dict(cycle.sessions)}
        cmd=[self.exe,'--distribution','Ubuntu-24.04','--user',ACCOUNTS[role],
             '--cd',actor_home(role),'--exec','/usr/bin/env','-i','LANG=C.UTF-8',
             'PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOT,self.p2_actor,
             P2_CLI_PIN,'p2-cycle1',role,self.app,cycle.sessions[role],digest(config)]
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
