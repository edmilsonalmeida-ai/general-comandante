"""Synthetic journal contracts. No PostgreSQL or real identities here."""
import copy,multiprocessing as mp,os,sqlite3,tempfile,threading,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from core import p2_delivery35 as p
from core import p2_journal35 as j
from core.ring9_runtime import digest
from test_p2_delivery35 import cycle,baseline_fixture,cycle_fixture,param,observed,DT

def create_worker(path,c,b,event,q):
    event.wait()
    try:
        j.Journal.create(path,c,b,lambda:True);q.put('created')
    except (FileExistsError,PermissionError):q.put('denied')

def crash_worker(path,c,b,settled):
    # Synthetic caller: _claim is normally reached only through authenticated
    # capture_once; here fake prepared result tests filesystem crash boundaries.
    log=j.Journal.create(path,c,b,lambda:True)
    role='micelio';q=param(c,role,'open',{})
    n=log._claim(q,role,None)
    if settled:log._settle(n,{'parameter':q,'result':observed(c,role,q,c.sessions[role])})
    os._exit(0)

def stale_owner(log,c):
    try:log._claim(param(c,'micelio','open',{}),'micelio',None)
    except PermissionError:os._exit(0)
    os._exit(1)

@unittest.skipUnless(os.name=='posix','POSIX private journal only; Windows ACL gate unavailable')
class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/j.FILENAME;self.c=cycle();self.before=baseline_fixture(self.c)
        pin=digest(sorted(self.before['receipts'],key=lambda r:r['receipt_id']))
        self.pin=patch.object(p,'BASE_RECEIPTS',pin);self.pin.start();self.addCleanup(self.pin.stop)
    def create(self,lease=lambda:True):
        return j.Journal.create(self.path,self.c,self.before,lease)
    def test_complete_69_ordered_with_prospectively_issued_challenges(self):
        log=self.create();after,ops,attempts=cycle_fixture(self.c,self.before)
        for role in ('micelio',)+p.LEARNERS:
            steps=p.steps(self.c,role,{s:{} for s in p.STAGES})
            for i,(q,o) in enumerate(ops[role]):
                attempt=None;stage=p.STAGES[i-len(steps)+3] if len(steps)-3<=i<len(steps)-1 else None
                if stage:
                    attempt=attempts[role,stage]
                    stamp=datetime.fromisoformat(attempt[0]['issued_at'])
                    with patch.object(j,'now',lambda:stamp):
                        ch=log.issue(role,stage);self.assertEqual(ch,attempt[0])
                        with self.assertRaises(PermissionError): log.issue(role,stage)
                        wrong=({**ch,'assessment_id':'p2.'+'0'*64},attempt[1],attempt[2])
                        with self.assertRaises(PermissionError):log._claim(q,role,wrong)
                        n=log._claim(q,role,attempt)
                else:n=log._claim(q,role,None)
                log._settle(n,{'parameter':q,'result':o})
        r=log.finish(after);self.assertEqual({k:r[k] for k in p.DELTA},p.DELTA)
        self.assertEqual(j.inspect(self.path)['status'],'COMPLETE')
        self.assertEqual(j.inspect(self.path)['settled'],69)
        self.assertEqual(j.inspect(self.path)['issued'],18)
        with self.assertRaises((FileExistsError,PermissionError)):self.create()
        with self.assertRaises(PermissionError):log._claim(param(self.c,'micelio','open',{}),'micelio',None)
    def test_no_challenge_until_correct_stage_or_unissued_answer(self):
        log=self.create()
        with self.assertRaises(PermissionError):log.issue('general','comprehension')
        with self.assertRaises(PermissionError):log._claim(param(self.c,'general','open',{}),'general',None)
        self.assertEqual(j.inspect(self.path)['claimed'],0)
    def test_concurrent_claim_and_replay_after_settle_denied(self):
        log=self.create();q=param(self.c,'micelio','open',{});result=observed(self.c,'micelio',q,self.c.sessions['micelio'])
        self.assertTrue(log.assert_cycle(self.c,self.before));self.assertFalse(log.authorize_origin())
        gate=threading.Barrier(2);out=[]
        def compete():
            gate.wait()
            try:out.append(log._claim(q,'micelio',None))
            except PermissionError:out.append('denied')
        threads=[threading.Thread(target=compete) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join(8);self.assertFalse(t.is_alive())
        self.assertEqual(set(out),{0,'denied'})
        self.assertEqual(j.inspect(self.path)['claimed'],1)
        log._settle(0,{'parameter':q,'result':result})
        self.assertTrue(log.authorize_origin())
        with self.assertRaises(PermissionError):log._claim(q,'micelio',None)
        with self.assertRaises(PermissionError):log._settle(0,{'parameter':q,'result':result})
        self.assertEqual(j.inspect(self.path)['settled'],1)
    def test_forked_owner_refused_and_exclusive_concurrent_create(self):
        ctx=mp.get_context('fork');gate=ctx.Event();q=ctx.Queue()
        workers=[ctx.Process(target=create_worker,args=(self.path,self.c,self.before,gate,q)) for _ in range(2)]
        for w in workers:w.start()
        gate.set()
        for w in workers:w.join(15);self.assertEqual(w.exitcode,0)
        self.assertEqual(sorted(q.get(timeout=2) for _ in workers),['created','denied'])
        owner_dir=Path(self.tmp.name)/'owner';owner_dir.mkdir(mode=0o700)
        other=owner_dir/j.FILENAME;log=j.Journal.create(other,self.c,self.before,lambda:True)
        proc=ctx.Process(target=stale_owner,args=(log,self.c));proc.start();proc.join(10);self.assertEqual(proc.exitcode,0)
        self.assertEqual(j.inspect(other)['claimed'],0)
        log._claim(param(self.c,'micelio','open',{}),'micelio',None)
        self.assertEqual(j.inspect(other)['claimed'],1)
    def test_restart_after_claim_or_settle_refuses_reexecute(self):
        ctx=mp.get_context('fork')
        for settled in (False,True):
            directory=Path(self.tmp.name)/('settled' if settled else 'pending');directory.mkdir(mode=0o700)
            path=directory/j.FILENAME
            proc=ctx.Process(target=crash_worker,args=(path,self.c,self.before,settled));proc.start();proc.join(15)
            self.assertEqual(proc.exitcode,0)
            out=j.inspect(path);self.assertEqual(out['claimed'],1);self.assertEqual(out['settled'],int(settled))
            self.assertEqual(out['pending'],not settled);self.assertEqual(out['status'],'RECONCILE_READ_ONLY')
            with self.assertRaises((FileExistsError,PermissionError)):
                j.Journal.create(path,self.c,self.before,lambda:True)
    def test_pending_after_capture_uncertainty_and_in_process_retry_refused(self):
        log=self.create();calls=[]
        def uncertain(broker,request,admit):
            calls.append('invoke')
            admit(param(self.c,'micelio','open',{}))
            raise RuntimeError('test post-commit lost acknowledgement')
        with patch.object(j,'capture_once',uncertain):
            for _ in range(2):
                with self.assertRaises(PermissionError):log.perform(None,None,'micelio')
        self.assertEqual(calls,['invoke'])
        state=j.inspect(self.path);self.assertTrue(state['pending']);self.assertEqual(state['settled'],0)
    def test_extra_schema_and_raw_alteration_refused(self):
        log=self.create();q=param(self.c,'micelio','open',{})
        n=log._claim(q,'micelio',None);log._settle(n,{'parameter':q,'result':observed(self.c,'micelio',q,self.c.sessions['micelio'])})
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE operation SET result=? WHERE ordinal=0",(b'{}',))
        with self.assertRaises(PermissionError):j.inspect(self.path)
        extra_dir=Path(self.tmp.name)/'extra';extra_dir.mkdir(mode=0o700)
        path=extra_dir/j.FILENAME;j.Journal.create(path,self.c,self.before,lambda:True)
        with sqlite3.connect(path) as db:db.execute('CREATE TABLE extra(x)')
        with self.assertRaises(PermissionError):j.inspect(path)
    def test_orphan_issue_deletion_or_alteration_refused(self):
        for mutation in ('delete','alter'):
            directory=Path(self.tmp.name)/mutation;directory.mkdir(mode=0o700)
            path=directory/j.FILENAME;log=j.Journal.create(path,self.c,self.before,lambda:True)
            _,ops,attempts=cycle_fixture(self.c,self.before)
            prefix=ops['micelio'][:-3]
            for q,o in prefix:
                n=log._claim(q,'micelio',None);log._settle(n,{'parameter':q,'result':o})
            stamp=datetime.fromisoformat(attempts['micelio','comprehension'][0]['issued_at'])
            with patch.object(j,'now',lambda:stamp):log.issue('micelio','comprehension')
            self.assertEqual(j.inspect(path)['issued'],1)
            with sqlite3.connect(path) as db:
                if mutation=='delete':db.execute('DELETE FROM issue')
                else:db.execute("UPDATE issue SET raw=?",(b'{}',))
            with self.assertRaises(PermissionError):j.inspect(path)
    def test_ancestor_writable_and_parent_inode_swap_refused(self):
        root=Path(self.tmp.name)
        unsafe=root/'unsafe';unsafe.mkdir(mode=0o700);unsafe.chmod(0o777)
        leaf=unsafe/'leaf';leaf.mkdir(mode=0o700)
        with self.assertRaises(PermissionError):
            j.Journal.create(leaf/j.FILENAME,self.c,self.before,lambda:True)
        approved=root/'approved';approved.mkdir(mode=0o700);path=approved/j.FILENAME
        log=j.Journal.create(path,self.c,self.before,lambda:True);inode=path.stat().st_ino
        displaced=root/'displaced';approved.rename(displaced);approved.mkdir(mode=0o700)
        (displaced/j.FILENAME).rename(path)
        self.assertEqual(path.stat().st_ino,inode)  # file pin alone would pass
        with self.assertRaises(PermissionError):j.inspect(path)
        with self.assertRaises(PermissionError):log._claim(param(self.c,'micelio','open',{}),'micelio',None)
    def test_private_permissions_and_symlink_rejected(self):
        log=self.create();mode=self.path.stat().st_mode
        self.assertEqual(mode&0o777,0o600)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):j.inspect(self.path)
        self.path.chmod(0o600)
        alias_dir=Path(self.tmp.name)/'alias';alias_dir.mkdir(mode=0o700)
        alias=alias_dir/j.FILENAME;alias.symlink_to(self.path)
        with self.assertRaises(PermissionError):j.inspect(alias)
