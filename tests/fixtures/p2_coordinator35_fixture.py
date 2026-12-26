"""P2 coordinator fixture: synthetic keys and journals only, no LAB identities."""
from contextlib import contextmanager
from datetime import datetime,timezone
import copy,json,queue,threading,unittest
from uuid import uuid4
from unittest.mock import patch
from core import p2_delivery35 as p,p2_channel_actor35 as actor
from core.p2_capture35 import capture_once
from core.p2_coordinator35 import _run
from core.ring9_runtime import ROLES,digest,require
from core.colony_postgres_broker import canonical

class FixtureJournal:
    """Volatile deliberately minimal stand-in for separately tested durable journal."""
    def __init__(self,cycle,before):
        self.cycle=cycle;self.before=copy.deepcopy(before);self.ops={};self.attempts={}
        self.issued={};self.origin=0;self.deliveries=[];self.calls=0;self.finished=False
    def assert_cycle(self,cycle,before):
        return cycle==self.cycle and canonical(before)==canonical(self.before) and not self.ops
    def issue(self,role,stage):
        require((role,stage) not in self.issued)
        ch=self.cycle.challenge(role,stage,datetime.now(timezone.utc))
        self.issued[(role,stage)]=ch
        return ch
    def perform(self,broker,request,role,attempt=None):
        # capture_once still authenticates, dispatches and verifies raw result;
        # coordinator controls exact scope; fixture journal is NOT admission proof.
        self.calls+=1
        if attempt is not None:
            ch,raw,src=attempt;require(ch==self.issued[role,ch['stage']])
            self.attempts[(role,ch['stage'])]=attempt
        out=capture_once(broker,request,lambda q: True)
        self.ops.setdefault(role,[]).append((out['parameter'],out['result']))
        return out
    def authorize_origin(self):
        self.origin+=1
        return len(self.ops['micelio'])==1 and self.ops['micelio'][0][0]['action']=='open'
    def authorize_content(self,scope):
        self.deliveries.append(scope)
        return any(scope==p._target_delivery(self.cycle,r,*self.ops[r][-1])
                   for r in p.LEARNERS if r in self.ops and self.ops[r][-1][0]['action']=='read_messages')
    def finish(self,after):
        result=p.verify_delta(self.cycle,self.before,after,self.ops,self.attempts)
        self.finished=True;return result

def channels(cycle,keys,alter=None):
    @contextmanager
    def channel(role,c):
        require(c==cycle)
        incoming,outgoing=queue.Queue(),queue.Queue()
        failure=[]
        cfg={'seal':c.ring.seal,'actors':dict(c.ring.actors),'nonce':c.nonce,'sessions':dict(c.sessions)}
        def run():
            def send(raw):
                value=json.loads(raw)
                if alter is not None:value=alter(role,value)
                incoming.put(canonical(value)+b'\n')
            try:
                actor.serve(cfg,role,c.ring.member(role),c.sessions[role],keys[role],
                            lambda n:outgoing.get(timeout=10),send)
            except BaseException as exc:failure.append(exc)
        t=threading.Thread(target=run,daemon=True);t.start()
        normal=False
        try:
            yield lambda n:incoming.get(timeout=10),outgoing.put
            normal=True
        finally:
            if not normal:outgoing.put(b'')  # synthetic EOF, never a retry
            t.join(3)
            if normal and failure:raise failure[0]
            require(not t.is_alive())
    return channel

def run_fixture(test,broker,ring,keys,readback,lock,*,alter=None,journal_type=FixtureJournal):
    before=readback()
    pin=digest(sorted(before['receipts'],key=lambda r:r['receipt_id']))
    with patch.object(p,'BASE_RECEIPTS',pin),patch.object(actor,'BASE_RECEIPTS',pin),patch.object(p,'OLD_RECEIPT_PIN',before['old_receipt_digest']):
        cycle=p.Cycle(ring,'b'*32,{r:str(uuid4()) for r in ROLES})
        journal=journal_type(cycle,before)
        result=_run(cycle,broker,channels(cycle,keys,alter),journal,readback,lock)
        test.assertEqual({k:result[k] for k in p.DELTA},p.DELTA)
        test.assertEqual(journal.calls,69);test.assertEqual(len(journal.issued),18)
        test.assertEqual(journal.origin,1);test.assertEqual(len(journal.deliveries),16)
        test.assertTrue(journal.finished);test.assertFalse(result['global_homologation'])
        return result


def run_native_fixture(test,broker,ring,keys,readback,lease):
    """Exercise the actual durable journal only in a disposable POSIX directory."""
    from core.p2_journal35 import Journal,inspect,FILENAME
    from pathlib import Path
    from tempfile import TemporaryDirectory
    def lock():require(lease() is True)
    before=readback()
    pin=digest(sorted(before['receipts'],key=lambda r:r['receipt_id']))
    with patch.object(p,'BASE_RECEIPTS',pin),patch.object(actor,'BASE_RECEIPTS',pin),patch.object(p,'OLD_RECEIPT_PIN',before['old_receipt_digest']):
        cycle=p.Cycle(ring,'b'*32,{r:str(uuid4()) for r in ROLES})
        with TemporaryDirectory(prefix='p2-disposable-journal-') as private:
            path=Path(private)/FILENAME
            journal=Journal.create(path,cycle,before,lease)
            result=_run(cycle,broker,channels(cycle,keys),journal,readback,lock)
            test.assertEqual({k:result[k] for k in p.DELTA},p.DELTA)
            status=inspect(path)
            test.assertEqual((status['status'],status['claimed'],status['settled'],status['issued']),('COMPLETE',69,69,18))
    test.assertEqual(len(readback()['receipts']),231)
    print('P2_COORDINATOR_NATIVE_DISPOSABLE_PASS sessions=9 receipts=69 messages=8 acks=8 memories=27 assessments=18')
