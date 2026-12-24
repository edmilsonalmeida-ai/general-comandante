"""GENERAL #26 synthetic crash cutpoints. No providers, credentials or canonical files."""
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep, time
import unittest
from uuid import uuid4

from general_executor.lab_dispatch_authority import Denied, PAID
from test_lab_dispatch_persistence import (
    FileLabFixture, PREFIX, LEAF, ROOT, OWNER, PAYLOAD, bootstrap, intent,
)

# Fixture-only result; never a genuine provider receipt.
RECEIPT = "fixture-receipt-cutpoint-v1"
ACTUAL = 59

def child(action, path, marker, key):
    authority = FileLabFixture.attach(path, marker)
    if action in ("reserved", "settled"):
        permit = authority.reserve_before_transport_fixture(intent(key), OWNER, PAYLOAD)
        if action == "settled":
            authority.settle_fixture(key, OWNER, permit, ACTUAL, RECEIPT)
        # This ack is strictly evidence of the SQLite commit cutpoint; it is
        # not an acknowledgement delivered to a model-provider client.
        print(json.dumps({"cutpoint": action, "pid": os.getpid()}), flush=True)
        sleep(60)
        raise RuntimeError("expected test-only interruption did not happen")
    if action == "inspect":
        with authority._tx() as db:
            row = db.execute("SELECT reserved,actual,receipt FROM calls WHERE id=?", (key,)).fetchone()
            n = db.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        print(json.dumps({"pid":os.getpid(),"rows":n,"reserved":row[0],"actual":row[1],
                          "receipt_sha256":hashlib.sha256(row[2].encode()).hexdigest() if row[2] else None}),flush=True)
        return
    if action == "retry":
        try: authority.reserve_before_transport_fixture(intent(key),OWNER,PAYLOAD)
        except Denied as exc: print(str(exc),flush=True)
        else: print("unexpected_grant",flush=True)
        return
    if action == "repeated-settle":
        # Trusted fixture-only negative control: obtain the test permit from
        # its own fixture, then prove a second settlement cannot mutate it.
        with authority._tx() as db:
            permit = db.execute("SELECT permit FROM calls WHERE id=?", (key,)).fetchone()[0]
        try: authority.settle_fixture(key,OWNER,permit,ACTUAL,RECEIPT)
        except Denied as exc: print(str(exc),flush=True)
        else: print("unexpected_settlement",flush=True)
        return
    raise ValueError("unknown fixture action")

@unittest.skipUnless(os.name == "posix", "POSIX SIGKILL and selectable pipe required")
class CrashCutpointTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix=PREFIX)
        self.addCleanup(work.cleanup)
        self.path = Path(work.name).resolve()/LEAF
        self.marker = uuid4().hex
        bootstrap(self.path,self.marker)
        admin = FileLabFixture.attach(self.path,self.marker)
        for key in ("target","other"):
            req = intent(key)
            admin.approve_fixture(req,req.digest(),int(time())+120)

    def command(self,action,key="target"):
        return [sys.executable,"-B",str(Path(__file__).resolve()),action,str(self.path),self.marker,key]

    def options(self):
        # Child imports only the checked-out source and fixture helper. No
        # model API environment is forwarded.
        return dict(cwd=ROOT,env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"PYTHONPATH":ROOT,
                    "PYTHONNOUSERSITE":"1"},text=True)

    def run_child(self,action,key="target"):
        p = subprocess.run(self.command(action,key),capture_output=True,timeout=20,
                           check=True,**self.options())
        return p.stdout.strip()

    def interrupt(self,cutpoint):
        with subprocess.Popen(self.command(cutpoint),stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,**self.options()) as p:
            try:
                with selectors.DefaultSelector() as sel:
                    sel.register(p.stdout,selectors.EVENT_READ)
                    self.assertTrue(sel.select(15),"child did not acknowledge test cutpoint")
                    seen=json.loads(p.stdout.readline())
                self.assertEqual(seen,{"cutpoint":cutpoint,"pid":p.pid})
                self.assertIsNone(p.poll())
                p.kill()
                self.assertEqual(p.wait(timeout=5),-signal.SIGKILL)
                return seen["pid"]
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=5)

    def test_crash_after_reservation_holds_unknown_outcome(self):
        pid=self.interrupt("reserved")
        readback=json.loads(self.run_child("inspect"))
        self.assertNotEqual(pid,readback["pid"])
        self.assertEqual({k:readback[k] for k in ("rows","reserved","actual","receipt_sha256")},
                         {"rows":1,"reserved":1100000,"actual":None,"receipt_sha256":None})
        self.assertEqual(self.run_child("retry"),"no redispatch")
        self.assertEqual(self.run_child("retry","other"),"budget unavailable or unresolved paid outcome")
        readback2=json.loads(self.run_child("inspect"))
        self.assertEqual({k:v for k,v in readback.items() if k!="pid"},
                         {k:v for k,v in readback2.items() if k!="pid"})

    def test_crash_after_settlement_before_consumer_ack(self):
        pid=self.interrupt("settled")
        readback=json.loads(self.run_child("inspect"))
        self.assertNotEqual(pid,readback["pid"])
        expected=hashlib.sha256((PAID+":"+RECEIPT).encode()).hexdigest()
        self.assertEqual({k:readback[k] for k in ("rows","reserved","actual","receipt_sha256")},
                         {"rows":1,"reserved":1100000,"actual":ACTUAL,"receipt_sha256":expected})
        self.assertEqual(self.run_child("retry"),"no redispatch")
        self.assertEqual(self.run_child("repeated-settle"),"invalid or repeated settlement; hold retained")
        readback2=json.loads(self.run_child("inspect"))
        self.assertEqual({k:v for k,v in readback.items() if k!="pid"},
                         {k:v for k,v in readback2.items() if k!="pid"})

if __name__ == "__main__":
    child(*sys.argv[1:])

