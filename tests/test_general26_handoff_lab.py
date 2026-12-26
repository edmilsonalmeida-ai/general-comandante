import contextlib,io,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import general26_handoff_lab as h

ENV={"GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante","GITHUB_REF":"refs/heads/main",
     "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_ACTOR":"edmilsonalmeida-ai",
     "GITHUB_RUN_ID":"12345","GITHUB_SHA":"a"*40,"RUNNER_ENVIRONMENT":"github-hosted"}
class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.source=self.root/"checkpoint"; self.source.mkdir()
        self.out=self.root/"ack"
        self.ctx=h.context(ENV); self.boot=h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
        h.emit(self.source,"checkpoint",h.checkpoint(self.ctx,self.boot))
        self.obj,self.stamp=h.verify(self.source,"checkpoint")
    def run_entry(self,op,*args,env=ENV):
        return subprocess.run([sys.executable,"-I","-B",str(Path(h.__file__).resolve()),op,*map(str,args)],
                              env=dict(env),capture_output=True,timeout=5)
    def test_actual_entry_and_replay(self):
        result=self.run_entry("recover",self.source,self.out,self.stamp)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["effects"],1)
        self.assertEqual(self.run_entry("verify",self.source,self.out,self.stamp).returncode,0)
        self.assertNotEqual(self.run_entry("recover",self.source,self.out,self.stamp).returncode,0)
    def test_tamper(self):
        (self.source/"checkpoint.json").write_bytes((self.source/"checkpoint.json").read_bytes()+b" ")
        self.assertNotEqual(self.run_entry("recover",self.source,self.out,self.stamp).returncode,0)
    def test_missing_and_excess(self):
        (self.source/"checkpoint.sig").unlink()
        self.assertNotEqual(self.run_entry("recover",self.source,self.out,self.stamp).returncode,0)
        (self.source/"extra").write_text("extra")
        self.assertNotEqual(self.run_entry("recover",self.source,self.out,self.stamp).returncode,0)
    def test_wrong_stamp_run_or_host(self):
        for env,digest in [(ENV,"0"*64),(dict(ENV,GITHUB_RUN_ID="12346"),self.stamp),
                           (dict(ENV,GITHUB_RUN_ATTEMPT="2"),self.stamp),
                           (dict(ENV,RUNNER_ENVIRONMENT="self-hosted"),self.stamp)]:
            self.assertNotEqual(self.run_entry("recover",self.source,self.out,digest,env=env).returncode,0)
        self.assertFalse(self.out.exists())
    def test_ack_tamper(self):
        self.assertEqual(self.run_entry("recover",self.source,self.out,self.stamp).returncode,0)
        (self.out/"ack.sig").write_bytes(b"0"*64)
        self.assertNotEqual(self.run_entry("verify",self.source,self.out,self.stamp).returncode,0)
    def test_not_windows(self):
        self.assertNotEqual(self.run_entry("produce",self.root/"denied").returncode,0)
        self.assertFalse((self.root/"denied").exists())

if __name__=="__main__": unittest.main()
