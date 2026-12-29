"""One integrated fixture: actual child termination, real disposable PG,
two synthetic keys and V2 durable recovery. NOT Windows/cloud host proof."""
import json
import os
from pathlib import Path
from secrets import token_hex
import selectors
import subprocess
import sys
import tempfile
import time
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import general26_handoff_lab as h
from contract import request
from handoff_binding_v2 import checkpoint_job, verify_ack
from fixture_pins_v2 import fixture_pin
from lease_v2_candidate import LeaseAuthority, verify_proof
from receipt_context_v2 import sign_receipt, verify, digest
import test_broker35_native as native

CTX=dict(run="123",attempt="1",commit="a"*40,task=h.TASK)
WIN=h.sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
BOOT=h.sha(b"distinct-fixture-boot")
CHILD=r"""
import json,sys,time
from pathlib import Path
from scripts import general26_handoff_lab as h
p=Path(sys.argv[1]);ctx=json.loads(sys.argv[2]);h.emit(p,"checkpoint",h.checkpoint(ctx,sys.argv[3]))
obj,stamp=h.verify(p,"checkpoint")
print(json.dumps([stamp,(p/"checkpoint.pub").read_bytes().hex()]),flush=True)
while True:time.sleep(1)
"""
def emit_with_pin(folder,stem,obj,key):
    pub=key.public_key().public_bytes_raw()
    raw=h.canon(dict(obj,key=h.sha(pub)))
    h.put(folder/(stem+".pub"),pub)
    h.put(folder/(stem+".json"),raw)
    h.put(folder/(stem+".sig"),key.sign(raw))

@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"),"disposable PostgreSQL required")
class Integration(native.PostgreSQLTests):
    def check_channel(self,admin,connect):
        import psycopg
        admin.execute((native.ROOT/"sql/general_lab_queue.sql").read_text())
        admin.execute(Path(__file__).with_name("receipt_v2_candidate.sql").read_text())
        with tempfile.TemporaryDirectory(prefix="handoff-v2-fixture-") as tmp:
            folder=Path(tmp)/"checkpoint";folder.mkdir()
            out=Path(tmp)/"ack";out.mkdir()
            with subprocess.Popen([sys.executable,"-B","-c",CHILD,str(folder),json.dumps(CTX),WIN],
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True) as child:
                try:
                    with selectors.DefaultSelector() as sel:
                        sel.register(child.stdout,selectors.EVENT_READ)
                        self.assertTrue(sel.select(10))
                    stamp,producer_hex=json.loads(child.stdout.readline())
                    producer=bytes.fromhex(producer_hex)
                    job=checkpoint_job(folder,CTX,stamp,producer)
                    self.assertEqual(job["id"],"g26-handoff-"+stamp)
                    with self.assertRaises(PermissionError):
                        checkpoint_job(folder,CTX,stamp,bytes([1])*32)
                    with self.assertRaises(PermissionError):
                        checkpoint_job(folder,CTX,"0"*64,producer)
                    self.assertEqual(admin.execute("SELECT general_lab_queue.submit(%s,%s,%s)",
                                     (job["id"],job["request_digest"],job["operation"])).fetchone(),("queued",))
                    claim=admin.execute("SELECT * FROM general_lab_queue.claim('lab-fixture-win',3)").fetchone()
                    self.assertEqual(claim[:4],(job["id"],job["request_digest"],job["operation"],1))
                    self.assertIsNone(admin.execute("SELECT * FROM general_lab_queue.claim('lab-fixture-cloud',60)").fetchone())
                    self.assertEqual(admin.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(),(0,))
                    self.assertIsNone(child.poll())
                    child.kill();self.assertEqual(child.wait(timeout=5),-9)
                finally:
                    if child.poll() is None:
                        child.kill();child.wait(timeout=5)
            # Actual lease expiration, no clock mutation. Existing queue must
            # reject a stale fence before the one synthetic completion.
            deadline=time.monotonic()+10
            while True:
                claim=admin.execute("SELECT * FROM general_lab_queue.claim('lab-fixture-cloud',60)").fetchone()
                if claim:break
                self.assertLess(time.monotonic(),deadline);time.sleep(.1)
            self.assertEqual(claim[:4],(job["id"],job["request_digest"],job["operation"],2))
            self.assertEqual(admin.execute("SELECT general_lab_queue.mark_dispatched(%s,'lab-fixture-win',1)",(job["id"],)).fetchone(),(False,))
            key=Ed25519PrivateKey.generate();pin=key.public_key().public_bytes_raw()
            scope=dict(epoch="fixture-cross",seal=token_hex(32),instance=token_hex(32),generation=1)
            host,worker="fixture-cloud","lab-fixture-cloud"
            auth=LeaseAuthority(**scope,host_pins={(host,worker):pin})
            with self.assertRaisesRegex(PermissionError,"PIN_OR_EPOCH_DENIED"):
                auth.reserve_and_mark(admin,job,host=host,worker=worker,fence=2,prove=key.sign)
            fixture_pin(admin,host,worker,pin,**scope)
            with self.assertRaisesRegex(PermissionError,"PROOF_DENIED"):
                auth.reserve_and_mark(admin,job,host=host,worker=worker,fence=2,prove=Ed25519PrivateKey.generate().sign)
            ctx=auth.reserve_and_mark(admin,job,host=host,worker=worker,fence=2,prove=key.sign)
            # Same public synthetic computation as #98, using the recovery
            # key pinned in the disposable authority instead of self-assertion.
            obj=dict(CTX,role="recovery",boot=BOOT,producer_boot=WIN,checkpoint_sha256=stamp,
                     result_sha256=h.sha(h.canon(h.PAYLOAD)),effects=1,provider_calls=0)
            emit_with_pin(out,"ack",obj,key)
            ack=verify_ack(folder,out,CTX,stamp,producer,pin,job)
            with self.assertRaises(PermissionError):
                verify_ack(folder,out,CTX,stamp,producer,producer,job)
            with self.assertRaises(PermissionError):
                verify_ack(folder,out,CTX,stamp,producer,pin,request("g26-unrelated","independent_canary"))
            env=sign_receipt(key,job,ctx)
            self.assertEqual(auth.complete(admin,job,env),"V2_FIXTURE_COMMITTED")
            with self.assertRaises(PermissionError):auth.complete(admin,job,env)
            self.assertIsNone(admin.execute("SELECT * FROM general_lab_queue.claim('lab-fixture-cloud',60)").fetchone())
            with psycopg.connect(host=admin.info.host,port=admin.info.port,dbname="general_lab",user="postgres",connect_timeout=5) as reader:
                reader.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                row=reader.execute("SELECT state,fence,receipt_digest,lease_until IS NULL FROM general_lab_queue.job WHERE id=%s",(job["id"],)).fetchone()
                self.assertEqual(row,("complete",2,digest(env),True))
                saved=reader.execute("SELECT l.context,l.proof,r.envelope,p.public_key FROM general_lab_queue.lease_v2 l JOIN general_lab_queue.receipt_v2 r ON r.id=l.id AND r.context=l.context JOIN general_lab_queue.executor_pin_v2 p ON p.host=l.context->>'host' AND p.worker=l.context->>'worker' WHERE l.id=%s",(job["id"],)).fetchone()
                self.assertEqual(saved,(ctx,saved[1],env,pin))
                verify_proof(job,ctx,pin,saved[1])
                self.assertEqual(verify(job,ctx,pin,env,dict(id=job["id"],request_digest=job["request_digest"],state="complete",context=ctx,receipt_digest=row[2])),"V2_CONTEXT_SIGNATURE_MATCH_ONLY")
                self.assertEqual(reader.execute("SELECT count(*) FROM general_lab_queue.receipt_v2").fetchone(),(1,))
                self.assertEqual(verify_ack(folder,out,CTX,stamp,producer,pin,job),ack)
            print("CONVERGENCIA_P2_V2_FIXTURE_PASS child_killed=true real_pg=true fence=2 receipts=1 replay_denied=true host_authenticated=false ack_not_db_committed=true provider_calls=0")
