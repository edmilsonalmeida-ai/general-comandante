"""Isolated GENERAL #35 lab receipt journal; no external dispatch."""
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

STAGES = ("delivery", "comprehension", "retention", "practice", "review")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", re.ASCII)

def token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("Expected a sanitized identifier")
    return value

class LearningJournal:
    def __init__(self, path, verify):
        if not callable(verify):
            raise TypeError("An authoritative verifier is required")
        self.path, self.verify = path, verify
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS learning35_receipts (
                recipient TEXT NOT NULL, runtime TEXT NOT NULL,
                lesson TEXT NOT NULL, version INTEGER NOT NULL,
                stage TEXT NOT NULL, issuer TEXT NOT NULL,
                evidence TEXT NOT NULL, observed TEXT NOT NULL,
                PRIMARY KEY(recipient, runtime, lesson, version, stage),
                UNIQUE(issuer, evidence)
            )""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def record(self, *, recipient, runtime, lesson, version, stage, issuer, evidence):
        for field in (recipient, runtime, lesson, issuer, evidence):
            token(field)
        if type(version) is not int or not 1 <= version <= 2**31-1 or stage not in STAGES:
            raise ValueError("Invalid lesson version or stage")
        if stage == "review" and issuer in (recipient, runtime):
            raise ValueError("Review must be independent")
        key = recipient, runtime, lesson, version
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ordered = self._rows(db, key)
            if stage in ordered:
                if ordered[stage][:2] == (issuer, evidence):
                    return False
                raise ValueError("Conflicting revision; retain initial receipt")
            if tuple(ordered) != STAGES[:STAGES.index(stage)]:
                raise ValueError("Previous verified stage is missing")
        # The host verifies authentic evidence, including outcome, timestamps,
        # critical items and independence. This module does not make network calls.
        if self.verify(recipient=recipient, runtime=runtime, lesson=lesson,
                       version=version, stage=stage, issuer=issuer, evidence=evidence,
                       previous=dict(ordered)) is not True:
            raise ValueError("Evidence not verified by the trusted host")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self._rows(db, key)
            if stage in latest and latest[stage][:2] == (issuer, evidence):
                return False
            if latest != ordered:
                raise ValueError("Concurrent evidence differs")
            try:
                db.execute("INSERT INTO learning35_receipts VALUES (?,?,?,?,?,?,?,?)",
                           (*key, stage, issuer, evidence, datetime.now(timezone.utc).isoformat()))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Authority receipt already used") from exc
        return True

    def _rows(self, db, key):
        rows = db.execute("""SELECT stage, issuer, evidence, observed FROM learning35_receipts
                          WHERE recipient=? AND runtime=? AND lesson=? AND version=?""", key)
        by_stage = {stage: (issuer, evidence, observed) for stage, issuer, evidence, observed in rows}
        return {stage: by_stage[stage] for stage in STAGES if stage in by_stage}

    def receipts(self, recipient, runtime, lesson, version):
        with closing(self.connect()) as db:
            return self._rows(db, (recipient, runtime, lesson, version))
