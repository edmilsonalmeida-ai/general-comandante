"""Real disposable SQLite/process tests; no GEN2 DB, keys, native ACL or GET."""
import multiprocessing as mp,os,signal,sqlite3,tempfile,time,threading,unittest
from pathlib import Path
from unittest.mock import patch
from core import d3_public_scope35 as s,d3_public_review_journal35 as j
import test_d3_public_scope35 as fixture

def child_claim(path,review,req,proof,send,gate=None,hold=False):
    try:
        if gate is not None and not gate.wait(5):raise RuntimeError
        journal=j.ReviewJournal.create(path,review)
        journal.claim('forrageiras',req,proof)
        if not hold:journal.settle_review('forrageiras')
        send.send('CLAIMED')
        if hold:time.sleep(20)
    except (PermissionError,FileExistsError,OSError):send.send('REFUSED')
    finally:send.close()

class DurableReview(unittest.TestCase):
    def setUp(self):
        self.f=fixture.D3Review();self.f.setUp()
        self.temp=tempfile.TemporaryDirectory(prefix='d3-synthetic-journal-')
        self.path=Path(self.temp.name)/j.FILENAME
    def tearDown(self):
        self.f.tearDown();self.temp.cleanup()
    def claim(self,journal,role):
        req=self.f.request(role);return journal.claim(role,req,self.f.readback(req,role))
    def test_complete_seven_reports_review_only(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        for role in s.ASSIGNMENTS:
            result=self.claim(journal,role)
            self.assertFalse(result['dispatch_authorized'])
            before=j.inspect(self.path)
            self.assertEqual(before['status'],'UNKNOWN_RECONCILE_ONLY')
            self.assertEqual(before['pending'],1)
            self.assertFalse(journal.settle_review(role)['dispatch_authorized'])
        r=j.inspect(self.path)
        self.assertEqual((r['status'],r['claimed'],r['reviewed'],r['pending']),('SYNTHETIC_REVIEW_ONLY',7,7,0))
        self.assertFalse(r['dispatch_authorized']);self.assertFalse(r['native_host_fence_proven'])
        self.assertFalse(hasattr(journal,'dispatch'));self.assertFalse(hasattr(j.ReviewJournal,'open'))
        with self.assertRaises(PermissionError):self.claim(journal,'forrageiras')
    def test_terminal_unknown_and_no_expiry_clearing(self):
        journal=j.ReviewJournal.create(self.path,self.f.review);self.claim(journal,'forrageiras')
        journal.mark_unknown('forrageiras')
        with patch.object(s.time,'time',return_value=self.f.plan.expires+100):
            self.assertEqual(j.inspect(self.path)['unknown'],1)
            with self.assertRaises(PermissionError):self.claim(journal,'engenharia')
            with self.assertRaises(PermissionError):journal.settle_review('forrageiras')
            fresh=s.Review(self.f.broker,self.f.ring,self.f.plan,self.f.anchor,self.f.approval)
            with self.assertRaises((FileExistsError,PermissionError)):j.ReviewJournal.create(self.path,fresh)
    def test_crash_after_committed_claim_fresh_process_no_reopen(self):
        ctx=mp.get_context('fork')
        req=self.f.request();proof=self.f.readback(req)
        recv,send=ctx.Pipe(duplex=False)
        child=ctx.Process(target=child_claim,args=(self.path,self.f.review,req,proof,send,None,True))
        child.start();send.close()
        try:
            self.assertTrue(recv.poll(10));self.assertEqual(recv.recv(),'CLAIMED')
            os.kill(child.pid,signal.SIGKILL);child.join(5)
            self.assertEqual(child.exitcode,-signal.SIGKILL)
        finally:
            recv.close()
            if child.is_alive():child.kill();child.join(5)
        r=j.inspect(self.path)
        self.assertEqual((r['status'],r['claimed'],r['pending']),('UNKNOWN_RECONCILE_ONLY',1,1))
        recv,send=ctx.Pipe(duplex=False)
        new_req=self.f.request();new_proof=self.f.readback(new_req)
        self.assertNotEqual(req['frame']['nonce'],new_req['frame']['nonce'])
        fresh=ctx.Process(target=child_claim,args=(self.path,self.f.review,new_req,new_proof,send))
        fresh.start();send.close()
        try:
            self.assertTrue(recv.poll(10));self.assertEqual(recv.recv(),'REFUSED');fresh.join(5)
            self.assertEqual(fresh.exitcode,0)
        finally:
            recv.close()
            if fresh.is_alive():fresh.kill();fresh.join(5)
        self.assertEqual(j.inspect(self.path),r)
    def test_concurrent_create_single_winner(self):
        ctx=mp.get_context('fork');gate=ctx.Event();req=self.f.request();proof=self.f.readback(req)
        procs=[]
        try:
            for _ in range(2):
                r,w=ctx.Pipe(duplex=False);p=ctx.Process(target=child_claim,args=(self.path,self.f.review,req,proof,w,gate))
                p.start();w.close();procs.append((p,r))
            gate.set();out=[]
            for p,r in procs:
                self.assertTrue(r.poll(10));out.append(r.recv());p.join(5)
                self.assertEqual(p.exitcode,0)
            self.assertCountEqual(out,['CLAIMED','REFUSED'])
        finally:
            for p,r in procs:
                r.close()
                if p.is_alive():p.kill();p.join(5)
        self.assertEqual((j.inspect(self.path)['claimed'],j.inspect(self.path)['reviewed']),(1,1))
    def test_concurrent_same_instance_no_duplicate(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        req=self.f.request();proof=self.f.readback(req);out=[];gate=threading.Barrier(2)
        def run():
            gate.wait()
            try:journal.claim('forrageiras',req,proof);out.append('CLAIMED')
            except PermissionError:out.append('REFUSED')
        threads=[threading.Thread(target=run) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertCountEqual(out,['CLAIMED','REFUSED'])
        self.assertEqual(j.inspect(self.path)['claimed'],1)
    def test_mutated_signed_request_refused_before_claim(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        req=self.f.request();proof=self.f.readback(req);req['signature']='0'*128
        with self.assertRaises(PermissionError):journal.claim('forrageiras',req,proof)
        self.assertEqual(j.inspect(self.path)['claimed'],0)
        with self.assertRaises(PermissionError):self.claim(journal,'engenharia')
    def test_mismatched_session_evidence_refused_before_claim(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        req=self.f.request()
        wrong=self.f.readback(req,alter={'session':self.f.plan.task('engenharia').session})
        with self.assertRaises(PermissionError):journal.claim('forrageiras',req,wrong)
        self.assertEqual(j.inspect(self.path)['claimed'],0)
    def test_storage_tamper_and_tail_removal_detected(self):
        journal=j.ReviewJournal.create(self.path,self.f.review);self.claim(journal,'forrageiras')
        journal.settle_review('forrageiras')
        with sqlite3.connect(self.path) as db:
            orig=db.execute('SELECT task_nonce FROM claims').fetchone()[0]
            db.execute("UPDATE claims SET task_nonce=?",('0'*32,))
        with self.assertRaises(PermissionError):j.inspect(self.path)
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE claims SET task_nonce=?',(orig,))
            db.execute('DELETE FROM claims')
        with self.assertRaises(PermissionError):j.inspect(self.path)
    def test_reconstructed_control_schema_and_extra_slot_refused(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        self.claim(journal,'forrageiras');journal.settle_review('forrageiras')
        with sqlite3.connect(self.path) as db:
            db.execute('ALTER TABLE control RENAME TO old_control')
            db.execute('CREATE TABLE control(slot INTEGER,meta BLOB,meta_hash TEXT,fence_hash TEXT,chain TEXT,claimed INTEGER)')
            db.execute('INSERT INTO control SELECT * FROM old_control')
            db.execute('INSERT INTO control SELECT 2,meta,meta_hash,fence_hash,chain,claimed FROM old_control')
            db.execute('DROP TABLE old_control')
        with self.assertRaises(PermissionError):j.inspect(self.path)
    def test_extra_slot_even_original_schema_refused(self):
        j.ReviewJournal.create(self.path,self.f.review)
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA ignore_check_constraints=ON')
            db.execute('INSERT INTO control SELECT 2,meta,meta_hash,fence_hash,chain,claimed FROM control WHERE slot=1')
        with self.assertRaises(PermissionError):j.inspect(self.path)
    def test_state_set_digest_binds_status_and_settlement(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        self.claim(journal,'forrageiras')
        pending=j.inspect(self.path);journal.settle_review('forrageiras')
        settled=j.inspect(self.path)
        self.assertEqual(pending['chain'],settled['chain'])
        self.assertNotEqual(pending['state_set_digest'],settled['state_set_digest'])
        self.claim(journal,'engenharia');pending=j.inspect(self.path)
        journal.mark_unknown('engenharia');unknown=j.inspect(self.path)
        self.assertEqual(pending['chain'],unknown['chain'])
        self.assertNotEqual(pending['state_set_digest'],unknown['state_set_digest'])
        fixed=('a'*64,'b'*64,'c'*64);claim='d'*64;settle='e'*64
        states=[j.state_digest(*fixed,[[0,claim,state,pin]]) for state,pin in
                [('PENDING',None),('REVIEWED_NO_DISPATCH',settle),('UNKNOWN_RECONCILE_ONLY',settle)]]
        self.assertEqual(len(set(states)),3)
    def test_baseexception_halts_and_rolls_back(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        original=j.audit;calls=0
        def interrupt(db,ident):
            nonlocal calls
            calls+=1
            if calls==2:raise KeyboardInterrupt
            return original(db,ident)
        with patch.object(j,'audit',side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):self.claim(journal,'forrageiras')
        self.assertTrue(journal._halted)
        self.assertEqual(j.inspect(self.path)['claimed'],0)
        with self.assertRaises(PermissionError):self.claim(journal,'engenharia')
    def test_systemexit_in_settlement_halts_preserves_pending(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        self.claim(journal,'forrageiras')
        original=j.audit;calls=0
        def interrupt(db,ident):
            nonlocal calls
            calls+=1
            if calls==2:raise SystemExit(77)
            return original(db,ident)
        with patch.object(j,'audit',side_effect=interrupt):
            with self.assertRaises(SystemExit) as exc:journal.settle_review('forrageiras')
        self.assertEqual(exc.exception.code,77);self.assertTrue(journal._halted)
        self.assertEqual(j.inspect(self.path)['pending'],1)
        with self.assertRaises(PermissionError):journal.settle_review('forrageiras')
    def test_private_file_alias_and_sidecar_refused(self):
        journal=j.ReviewJournal.create(self.path,self.f.review)
        alias=self.path.parent/'alias'
        os.link(self.path,alias)
        try:
            with self.assertRaises(PermissionError):j.inspect(self.path)
        finally:alias.unlink()
        side=self.path.with_name(self.path.name+'-wal')
        side.write_bytes(b'')
        try:
            with self.assertRaises(PermissionError):j.inspect(self.path)
        finally:side.unlink()
    def test_fresh_instance_denied_same_file_even_without_prior_claim(self):
        j.ReviewJournal.create(self.path,self.f.review)
        with self.assertRaises((FileExistsError,PermissionError)):j.ReviewJournal.create(self.path,self.f.review)
        self.assertEqual(j.inspect(self.path)['claimed'],0)
if __name__=='__main__':unittest.main()
