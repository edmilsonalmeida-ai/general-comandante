"""Offline SQLite candidate; trusted host only. No execution or network."""
import sqlite3
import re
from uuid import UUID

class Journal:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, ref TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT)")
    def claim(self, job_id, ref):
        if str(UUID(job_id)) != job_id or not re.fullmatch(r"winbridge-[0-9a-f]{64}", ref):
            raise ValueError("Invalid job")
        with sqlite3.connect(self.path) as db:
            cur = db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, 'claimed', NULL)", (job_id, ref))
            row = db.execute("SELECT ref FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row[0] != ref:
                raise PermissionError("Conflicting job")
            return cur.rowcount == 1
    def finish(self, job_id, ref, receipt):
        if not re.fullmatch(r"[0-9a-f]{64}", receipt):
            raise ValueError("Invalid receipt")
        with sqlite3.connect(self.path) as db:
            cur = db.execute("UPDATE jobs SET state='finished', receipt=? WHERE id=? AND ref=? AND state='claimed'", (receipt, job_id, ref))
            if cur.rowcount != 1:
                raise PermissionError("No matching claim")
    def status(self, job_id):
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT state, receipt FROM jobs WHERE id=?", (job_id,)).fetchone()
