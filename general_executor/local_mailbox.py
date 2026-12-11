"""Persistent LAB mailbox. No network, model calls or arbitrary commands.
Run under a dedicated local OS account; local database ACL is the trust boundary.
Approval is a trusted operator action, not inferred from submitted JSON.
"""
import argparse
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from general_executor.shared_request import validate


class Mailbox:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.parent.is_dir():
            raise ValueError('dedicated private directory must already exist')
        with closing(self.connect()) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS lab_mailbox (id TEXT PRIMARY KEY, digest TEXT NOT NULL, request TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT)')

    def connect(self):
        return sqlite3.connect(self.path, timeout=15, isolation_level='IMMEDIATE')

    def submit(self, request):
        digest = validate(request)
        with closing(self.connect()) as db, db:
            db.execute('INSERT OR IGNORE INTO lab_mailbox VALUES (?,?,?,?,NULL)',
                       (request['id'], digest, json.dumps(request, sort_keys=True), 'PENDING_APPROVAL'))
            row = db.execute('SELECT digest,state FROM lab_mailbox WHERE id=?', (request['id'],)).fetchone()
            if row[0] != digest:
                raise ValueError('conflicting request id')
            return row[1]

    def approve(self, ident, digest):
        with closing(self.connect()) as db, db:
            cur = db.execute("UPDATE lab_mailbox SET state='APPROVED' WHERE id=? AND digest=? AND state='PENDING_APPROVAL'", (ident, digest))
            if cur.rowcount != 1:
                raise ValueError('approval rejected')

    def step(self):
        # This legacy entry point can only run the deterministic diagnostic.
        # Single transaction: concurrent workers cannot double-complete a request.
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = next((row for row in db.execute(
                "SELECT id,digest,request FROM lab_mailbox WHERE state='APPROVED' ORDER BY id"
            ) if json.loads(row[2]).get('operation') == 'synthetic_roundtrip'), None)
            if row is None:
                return None
            ident, digest, raw = row
            request = json.loads(raw)
            if validate(request) != digest or request['id'] != ident:
                raise ValueError('stored request integrity mismatch')
            receipt = {'id': ident, 'request_sha256': digest, 'operation': 'synthetic_roundtrip',
                       'result': 'LOCAL_DIAGNOSTIC_OK', 'provider_calls': 0, 'agent_homologation': False}
            db.execute("UPDATE lab_mailbox SET state='COMPLETED',receipt=? WHERE id=?", (json.dumps(receipt, sort_keys=True), ident))
            return receipt

    def status(self, ident):
        with closing(self.connect()) as db:
            row = db.execute('SELECT state,digest,receipt FROM lab_mailbox WHERE id=?', (ident,)).fetchone()
            if row is None:
                return None
            return {'state': row[0], 'request_sha256': row[1], 'receipt': json.loads(row[2]) if row[2] else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('submit'); p.add_argument('request', type=Path)
    p = sub.add_parser('approve'); p.add_argument('id'); p.add_argument('digest')
    p = sub.add_parser('status'); p.add_argument('id')
    sub.add_parser('once')
    p = sub.add_parser('serve'); p.add_argument('--interval', type=float, default=2)
    args = parser.parse_args()
    box = Mailbox(args.database)
    if args.action == 'submit':
        if args.request.stat().st_size > 4096:
            raise ValueError('request too large')
        result = box.submit(json.loads(args.request.read_text(encoding='utf-8')))
    elif args.action == 'approve':
        box.approve(args.id, args.digest); result = 'APPROVED'
    elif args.action == 'status':
        result = box.status(args.id)
    elif args.action == 'once':
        result = box.step()
    else:
        if not 0.1 <= args.interval <= 60:
            raise ValueError('invalid polling interval')
        while True:
            receipt = box.step()
            if receipt is not None:
                print(json.dumps(receipt), flush=True)
            time.sleep(args.interval)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
