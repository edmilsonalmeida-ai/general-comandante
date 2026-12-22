"""Persistent B1 interval ledger; all workers must use the same database."""
import sqlite3
from contextlib import closing
from hashlib import sha256

class Checkpoint:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS receipts (doc TEXT, receipt TEXT, first INTEGER, last INTEGER, PRIMARY KEY(doc,receipt))")
            db.execute("""CREATE TABLE IF NOT EXISTS b1_receipt_hashes (
                doc TEXT NOT NULL, receipt TEXT NOT NULL, first INTEGER NOT NULL,
                last INTEGER NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(doc,receipt))""")
    @staticmethod
    def _hash(evidence):
        if type(evidence) is not bytes or not evidence:
            raise ValueError("Evidence must be nonempty bytes")
        return sha256(evidence).hexdigest()

    def record_verified(self, doc, receipt, first, last, evidence):
        """Record evidence byte integrity, not authorship or completed reading."""
        digest = self._hash(evidence)
        self._record(doc, receipt, first, last, digest)
        return digest

    def verify_receipt(self, doc, receipt, first, last, evidence):
        """Verify both the extant receipt interval and its immutable bound digest."""
        digest = self._hash(evidence)
        if not self._valid(doc, receipt, first, last):
            return False
        with closing(sqlite3.connect(self.path, timeout=30)) as db:
            row = db.execute("""SELECT r.first,r.last,h.first,h.last,h.digest FROM receipts r
                JOIN b1_receipt_hashes h ON r.doc=h.doc AND r.receipt=h.receipt
                WHERE r.doc=? AND r.receipt=?""", (doc, receipt)).fetchone()
        return row == (first, last, first, last, digest)

    @staticmethod
    def _valid(doc, receipt, first, last):
        return (isinstance(doc, str) and bool(doc.strip())
                and isinstance(receipt, str) and bool(receipt.strip())
                and type(first) is int and type(last) is int and 1 <= first <= last <= 2**63-1)

    def record(self, doc, receipt, first, last):
        self._record(doc, receipt, first, last, None)

    def _record(self, doc, receipt, first, last, digest):
        if not self._valid(doc, receipt, first, last):
            raise ValueError("Invalid evidence or interval")
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT first,last FROM receipts WHERE doc=? AND receipt=?", (doc,receipt)).fetchone()
            bound = db.execute("SELECT first,last,digest FROM b1_receipt_hashes WHERE doc=? AND receipt=?",
                               (doc, receipt)).fetchone()
            if old is not None:
                if old != (first,last) or (digest is not None and bound != (first,last,digest)):
                    raise ValueError("Conflicting receipt")
                return
            if bound is not None:
                raise ValueError("Orphaned digest; reconcile before reusing receipt")
            db.execute("INSERT INTO receipts (doc,receipt,first,last) VALUES (?,?,?,?)", (doc,receipt,first,last))
            if digest is not None:
                db.execute("INSERT INTO b1_receipt_hashes VALUES (?,?,?,?,?)", (doc,receipt,first,last,digest))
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
