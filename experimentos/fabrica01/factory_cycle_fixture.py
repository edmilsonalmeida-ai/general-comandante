"""Offline synthetic factory lifecycle; not MCP transport or an authority.
A fixed, declarative template is interpreted locally, never arbitrary code.
SQLite is disposable; receipts are integrity checks, not identity proofs.
"""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from genese_gate_fixture import Catalog, Grant, Environment, Data, Decision, Request, classify


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def build(request):
    if classify(request) is not Decision.CREATE_CANDIDATE_PROPOSAL:
        raise PermissionError('creation denied')
    return canon({'name': 'synthetic_sum', 'version': 1, 'operation': 'sum',
                  'scope': 'lab', 'data': 'synthetic', 'max_items': 10})


def verify(body, expected_digest):
    if type(body) is not str or len(body) > 1024 or digest(body) != expected_digest:
        raise ValueError('integrity')
    expected = {'name': 'synthetic_sum', 'version': 1, 'operation': 'sum',
                'scope': 'lab', 'data': 'synthetic', 'max_items': 10}
    if body != canon(expected):
        raise ValueError('contract')
    return json.loads(body)


def store(db, body):
    key = digest(body)
    verify(body, key)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS candidates (id TEXT PRIMARY KEY, body TEXT, revoked INTEGER NOT NULL DEFAULT 0)')
        db.execute('INSERT OR IGNORE INTO candidates(id, body) VALUES (?, ?)', (key, body))
    return key


def invoke(db, key, request, values):
    if classify(request) is not Decision.REUSE_PROPOSAL:
        raise PermissionError('reuse denied')
    row = db.execute('SELECT body, revoked FROM candidates WHERE id=?', (key,)).fetchone()
    if row is None or row[1] != 0:
        raise PermissionError('not available')
    manifest = verify(row[0], key)
    if type(values) is not list or len(values) > manifest['max_items'] or any(
            type(v) is not int or abs(v) > 1000 for v in values):
        raise ValueError('input contract')
    return sum(values)


class CycleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'lab.sqlite'
        self.db = sqlite3.connect(self.path)
        self.create = Request(Catalog.MISSING, Grant.ALLOW, Environment.LAB, Data.SYNTHETIC, Grant.ALLOW, True)
        self.reuse = Request(Catalog.READY, Grant.ALLOW, Environment.LAB, Data.SYNTHETIC, Grant.DENY, True)
        self.body = build(self.create)
        self.key = store(self.db, self.body)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_cycle_and_restart(self):
        self.assertEqual(invoke(self.db, self.key, self.reuse, [1, 2, 3]), 6)
        self.db.close()
        self.db = sqlite3.connect(self.path)
        self.assertEqual(invoke(self.db, self.key, self.reuse, [-5, 9]), 4)

    def test_idempotent(self):
        self.assertEqual(store(self.db, self.body), self.key)
        self.assertEqual(self.db.execute('SELECT count(*) FROM candidates').fetchone()[0], 1)

    def test_revoked_not_reactivated(self):
        with self.db:
            self.db.execute('UPDATE candidates SET revoked=1 WHERE id=?', (self.key,))
        store(self.db, self.body)
        with self.assertRaises(PermissionError):
            invoke(self.db, self.key, self.reuse, [1])

    def test_tamper(self):
        with self.db:
            self.db.execute('UPDATE candidates SET body=? WHERE id=?', (self.body+' ', self.key))
        with self.assertRaises(ValueError):
            invoke(self.db, self.key, self.reuse, [1])

    def test_rehashed_invalid_contract(self):
        bad = self.body.replace('synthetic_sum', 'other_tool')
        with self.assertRaises(ValueError):
            verify(bad, digest(bad))

    def test_denied_creation_and_reuse(self):
        denied = Request(Catalog.MISSING, Grant.DENY, Environment.LAB, Data.SYNTHETIC, Grant.ALLOW, True)
        with self.assertRaises(PermissionError):
            build(denied)
        with self.assertRaises(PermissionError):
            invoke(self.db, self.key, denied, [1])

    def test_input_bounds(self):
        for invalid in ([True], [1001], [0]*11, '123', [1.0]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invoke(self.db, self.key, self.reuse, invalid)

    def test_unknown_id(self):
        with self.assertRaises(PermissionError):
            invoke(self.db, 'missing', self.reuse, [1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
