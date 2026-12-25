"""LAB-only transaction fixture extending checkpoint 002. No external effects.
Synthetic grant fields are not authenticated. Never use this as a live authority.
"""
import sqlite3
from contextlib import contextmanager
from factory_cycle_fixture import build, verify, digest, canon
from genese_gate_fixture import Decision, classify


@contextmanager
def locked(db):
    if db.in_transaction:
        raise ValueError('caller transaction forbidden')
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(db):
    with locked(db):
        db.execute('CREATE TABLE IF NOT EXISTS candidates (id TEXT PRIMARY KEY, body TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)))')
        db.execute('CREATE TABLE IF NOT EXISTS runs (task TEXT PRIMARY KEY, candidate TEXT NOT NULL, input_digest TEXT NOT NULL, result INTEGER NOT NULL)')


def create(db, request):
    body = build(request)
    key = digest(body)
    with locked(db):
        verify(body, key)
        db.execute('INSERT OR IGNORE INTO candidates(id,body) VALUES (?,?)', (key, body))
        row = db.execute('SELECT body,revoked FROM candidates WHERE id=?', (key,)).fetchone()
        if row != (body, 0):
            raise PermissionError('candidate unavailable')
    return key


def revoke_fixture(db, key):
    # Trusted test harness only, not exposed as an agent tool.
    with locked(db):
        if db.execute('UPDATE candidates SET revoked=1 WHERE id=?', (key,)).rowcount != 1:
            raise PermissionError('unknown candidate')


def invoke(db, key, request, task, values):
    if classify(request) is not Decision.REUSE_PROPOSAL:
        raise PermissionError('reuse denied')
    if type(task) is not str or not task.isascii() or not 1 <= len(task) <= 80 or not task.isalnum():
        raise ValueError('task contract')
    if type(values) is not list or len(values) > 10 or any(type(v) is not int or abs(v)>1000 for v in values):
        raise ValueError('input contract')
    snapshot = tuple(values)
    fingerprint = digest(canon(snapshot))
    with locked(db):
        row = db.execute('SELECT body,revoked FROM candidates WHERE id=?', (key,)).fetchone()
        if row is None or row[1] != 0:
            raise PermissionError('candidate unavailable')
        verify(row[0], key)
        previous = db.execute('SELECT candidate,input_digest,result FROM runs WHERE task=?', (task,)).fetchone()
        if previous is not None:
            if previous != (key, fingerprint, sum(snapshot)):
                raise PermissionError('task conflict')
            result = previous[2]
        else:
            result = sum(snapshot)
            db.execute('INSERT INTO runs VALUES (?,?,?,?)', (task, key, fingerprint, result))
    return result
