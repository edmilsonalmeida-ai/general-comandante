"""Deterministic LAB regression and process concurrency tests."""
import multiprocessing as mp
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import factory_cycle_fixture as old
import atomic_cycle_fixture as new
from genese_gate_fixture import Catalog, Grant, Environment, Data, Request


def creation():
    return Request(Catalog.MISSING, Grant.ALLOW, Environment.LAB, Data.SYNTHETIC, Grant.ALLOW, True)


def reuse():
    return Request(Catalog.READY, Grant.ALLOW, Environment.LAB, Data.SYNTHETIC, Grant.DENY, True)


def worker(path, key, barrier, out):
    try:
        with sqlite3.connect(path, timeout=5) as db:
            barrier.wait(5)
            out.put(('ok', new.invoke(db, key, reuse(), 'shared', [3,4])))
    except Exception as exc:
        out.put(('error', type(exc).__name__))


class AtomicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name)/'lab.sqlite')
        self.db = sqlite3.connect(self.path, timeout=2)
        new.initialize(self.db)
        self.key = new.create(self.db, creation())

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_old_revocation_gap_reproduced(self):
        # Old code reads a row, then revocation commits before verify/sum.
        original = old.verify
        def intervene(body, key):
            with sqlite3.connect(self.path) as second:
                second.execute('UPDATE candidates SET revoked=1 WHERE id=?', (key,))
            return original(body,key)
        with patch.object(old,'verify',side_effect=intervene):
            self.assertEqual(old.invoke(self.db,self.key,reuse(),[5]),5)
        self.assertEqual(self.db.execute('SELECT revoked FROM candidates').fetchone()[0],1)

    def test_new_revocation_serialized(self):
        original = new.verify
        def intervene(body,key):
            with sqlite3.connect(self.path,timeout=0) as second:
                with self.assertRaises(sqlite3.OperationalError):
                    new.revoke_fixture(second,key)
            return original(body,key)
        with patch.object(new,'verify',side_effect=intervene):
            self.assertEqual(new.invoke(self.db,self.key,reuse(),'run1',[5]),5)
        new.revoke_fixture(self.db,self.key)
        with self.assertRaises(PermissionError):
            new.invoke(self.db,self.key,reuse(),'run1',[5])
        with self.assertRaises(PermissionError):
            new.create(self.db,creation())

    def test_four_processes_one_record(self):
        ctx = mp.get_context('spawn')
        barrier = ctx.Barrier(4)
        out = ctx.Queue()
        ps = [ctx.Process(target=worker,args=(self.path,self.key,barrier,out)) for _ in range(4)]
        try:
            for p in ps: p.start()
            results = [out.get(timeout=10) for _ in ps]
            for p in ps: p.join(5)
            self.assertEqual(results,[('ok',7)]*4)
            self.assertTrue(all(p.exitcode==0 for p in ps))
            self.assertEqual(self.db.execute('SELECT count(*) FROM runs').fetchone()[0],1)
        finally:
            for p in ps:
                if p.is_alive(): p.terminate()
                p.join(2)
            out.close()

    def test_conflict_rejected_after_restart(self):
        self.assertEqual(new.invoke(self.db,self.key,reuse(),'task1',[1,2]),3)
        self.db.close()
        self.db = sqlite3.connect(self.path)
        self.assertEqual(new.invoke(self.db,self.key,reuse(),'task1',[1,2]),3)
        with self.assertRaises(PermissionError):
            new.invoke(self.db,self.key,reuse(),'task1',[2,1])
        self.assertEqual(self.db.execute('SELECT count(*) FROM runs').fetchone()[0],1)

    def test_rollback_after_injected_error(self):
        with self.assertRaises(RuntimeError):
            with new.locked(self.db):
                self.db.execute('INSERT INTO runs VALUES (?,?,?,?)',('failed',self.key,'invalid',1))
                raise RuntimeError('synthetic failure')
        self.assertEqual(self.db.execute('SELECT count(*) FROM runs').fetchone()[0],0)
        self.assertEqual(new.invoke(self.db,self.key,reuse(),'failed',[2]),2)

    def test_existing_transaction_rejected(self):
        self.db.execute('BEGIN')
        try:
            with self.assertRaises(ValueError):
                new.invoke(self.db,self.key,reuse(),'nested',[2])
            self.assertTrue(self.db.in_transaction)
        finally:
            self.db.rollback()

    def test_corrupt_result_rejected(self):
        new.invoke(self.db,self.key,reuse(),'corrupt',[2])
        with self.db:
            self.db.execute('UPDATE runs SET result=99 WHERE task=?',('corrupt',))
        with self.assertRaises(PermissionError):
            new.invoke(self.db,self.key,reuse(),'corrupt',[2])

    def test_lock_contention_does_not_run(self):
        with new.locked(self.db):
            with sqlite3.connect(self.path,timeout=0) as second:
                with self.assertRaises(sqlite3.OperationalError):
                    new.invoke(second,self.key,reuse(),'blocked',[2])
        self.assertEqual(self.db.execute('SELECT count(*) FROM runs').fetchone()[0],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
