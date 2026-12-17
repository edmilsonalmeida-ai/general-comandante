"""Persistent B1 interval ledger; all workers must use the same database."""
import sqlite3
from contextlib import closing
from hashlib import sha256
from hmac import compare_digest

class Checkpoint:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS receipts (doc TEXT, receipt TEXT, first INTEGER, last INTEGER, evidence_sha256 TEXT, PRIMARY KEY(doc,receipt))")
            if not any(column[1] == "evidence_sha256" for column in db.execute("PRAGMA table_info(receipts)")):
                db.execute("ALTER TABLE receipts ADD COLUMN evidence_sha256 TEXT")
    def record(self, doc, receipt, first, last):
        """Keep legacy callers compatible without claiming hash verification."""
        self._record(doc, receipt, first, last, None)

    @staticmethod
    def _digest(evidence):
        if not isinstance(evidence, bytes) or not evidence:
            raise ValueError("Evidence must be nonempty bytes")
        return sha256(evidence).hexdigest()

    def record_verified(self, doc, receipt, first, last, evidence):
        """Bind exact evidence bytes to a receipt; does not establish authorship."""
        digest = self._digest(evidence)
        self._record(doc, receipt, first, last, digest)
        return digest

    def _record(self, doc, receipt, first, last, digest):
        if not isinstance(doc, str) or not doc.strip() or not isinstance(receipt, str) or not receipt.strip() or type(first) is not int or type(last) is not int or not 1 <= first <= last:
            raise ValueError("Invalid evidence or interval")
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT first,last,evidence_sha256 FROM receipts WHERE doc=? AND receipt=?", (doc,receipt)).fetchone()
            if old is not None:
                if old[:2] != (first, last) or (digest is not None and old[2] != digest):
                    raise ValueError("Conflicting receipt")
                return
            db.execute("INSERT INTO receipts (doc,receipt,first,last,evidence_sha256) VALUES (?,?,?,?,?)",
                       (doc,receipt,first,last,digest))

    def verify_receipt(self, doc, receipt, first, last, evidence):
        """Check stored interval and byte integrity; legacy and unknown rows fail."""
        digest = self._digest(evidence)
        with closing(sqlite3.connect(self.path, timeout=30)) as db:
            row = db.execute("SELECT first,last,evidence_sha256 FROM receipts WHERE doc=? AND receipt=?",
                             (doc,receipt)).fetchone()
        return bool(type(first) is int and type(last) is int and row and
                    row[:2] == (first,last) and isinstance(row[2], str) and
                    compare_digest(row[2], digest))
    def intervals(self, doc):
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            rows = db.execute("SELECT first,last FROM receipts WHERE doc=? ORDER BY first,last",(doc,)).fetchall()
        merged=[]
        for a,b in rows:
            if merged and a <= merged[-1][1]+1:
                merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else:
                merged.append((a,b))
        return merged
    def pending(self, doc, total):
        if type(total) is not int or total < 1:
            raise ValueError("Invalid total")
        result=[]; cursor=1
        for a,b in self.intervals(doc):
            if b > total:
                raise ValueError("Coverage exceeds document")
            if a > cursor:
                result.append((cursor,a-1))
            cursor=b+1
        if cursor <= total:
            result.append((cursor,total))
        return result
    def covered(self, doc):
        return sum(b-a+1 for a,b in self.intervals(doc))
