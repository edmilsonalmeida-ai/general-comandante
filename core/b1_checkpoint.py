"""Persistent B1 interval ledger; all workers must use the same database."""
import sqlite3

class Checkpoint:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path, timeout=30) as db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts (doc TEXT, receipt TEXT, first INTEGER, last INTEGER, PRIMARY KEY(doc,receipt))")
    def record(self, doc, receipt, first, last):
        if not doc or not receipt or type(first) is not int or type(last) is not int or not 1 <= first <= last:
            raise ValueError("Invalid evidence or interval")
        with sqlite3.connect(self.path, timeout=30) as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT first,last FROM receipts WHERE doc=? AND receipt=?", (doc,receipt)).fetchone()
            if old is not None and old != (first,last):
                raise ValueError("Conflicting receipt")
            db.execute("INSERT OR IGNORE INTO receipts VALUES (?,?,?,?)", (doc,receipt,first,last))
    def intervals(self, doc):
        with sqlite3.connect(self.path, timeout=30) as db:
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
