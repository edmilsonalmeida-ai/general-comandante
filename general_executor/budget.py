"""Persistent conservative budget reservations, integer microdollars."""
import sqlite3

class Budget:
    def __init__(self, path, cap=2000000):
        self.db=sqlite3.connect(path, timeout=30, isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)")
        self.db.execute("INSERT OR IGNORE INTO config VALUES (1,?)",(cap,))
        if self.db.execute("SELECT cap FROM config").fetchone()[0]!=cap:
            raise ValueError("cap mismatch")
        self.db.execute("CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, reserved INTEGER NOT NULL, actual INTEGER, receipt TEXT)")
    def reserve(self, ident, maximum):
        if type(maximum) is not int or maximum<=0 or not ident:
            raise ValueError("unknown cost")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            used=self.db.execute("SELECT COALESCE(SUM(COALESCE(actual,reserved)),0) FROM calls").fetchone()[0]
            cap=self.db.execute("SELECT cap FROM config").fetchone()[0]
            if used+maximum>cap:
                raise ValueError("budget exhausted")
            self.db.execute("INSERT INTO calls(id,reserved) VALUES (?,?)",(ident,maximum))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
    def settle(self, ident, actual, receipt):
        if type(actual) is not int or actual<0 or not receipt:
            raise ValueError("invalid receipt")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row=self.db.execute("SELECT reserved,actual FROM calls WHERE id=?",(ident,)).fetchone()
            if not row or row[1] is not None or actual>row[0]:
                raise ValueError("invalid settlement; reservation retained")
            self.db.execute("UPDATE calls SET actual=?,receipt=? WHERE id=?",(actual,receipt,ident))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
