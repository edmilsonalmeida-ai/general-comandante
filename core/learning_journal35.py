"""Isolated GENERAL #35 lab receipt journal; no external dispatch."""
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta

STAGES = ("delivery", "comprehension", "practice", "retention", "review")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", re.ASCII)

def token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("Expected a sanitized identifier")
    return value

class LearningJournal:
    def __init__(self, path, verify, retention_delay=3600):
        if not callable(verify):
            raise TypeError("An authoritative verifier is required")
        if type(retention_delay) is not int or retention_delay < 60:
            raise ValueError("Retention delay must be at least 60 seconds")
        self.retention_delay = timedelta(seconds=retention_delay)
        self.path, self.verify = path, verify
        with closing(self.connect()) as db, db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name IN ('learning35_receipts','learning35_stage_receipts')").fetchone():
                raise ValueError("Use a fresh LAB database; legacy draft receipts require revalidation")
            db.execute("""CREATE TABLE IF NOT EXISTS learning35_verified_events (
                recipient TEXT NOT NULL, runtime TEXT NOT NULL,
                lesson TEXT NOT NULL, version INTEGER NOT NULL,
                stage TEXT NOT NULL, issuer TEXT NOT NULL,
                evidence TEXT NOT NULL, event_time TEXT NOT NULL, observed TEXT NOT NULL,
                PRIMARY KEY(recipient, lesson, version, stage),
                UNIQUE(evidence)
            )""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def record(self, *, recipient, runtime, lesson, version, stage, issuer, evidence, event_time):
        for field in (recipient, runtime, lesson, issuer, evidence):
            token(field)
        if type(version) is not int or not 1 <= version <= 2**31-1 or stage not in STAGES:
            raise ValueError("Invalid lesson version or stage")
        if stage == "review" and issuer in (recipient, runtime):
            raise ValueError("Review must be independent")
        if not isinstance(event_time, datetime) or event_time.tzinfo is None or event_time.utcoffset() is None:
            raise ValueError("Authoritative event timestamp must be timezone-aware")
        event_time = event_time.astimezone(timezone.utc)
        if event_time > datetime.now(timezone.utc):
            raise ValueError("Future event timestamp")
        stamp = event_time.isoformat()
        key = recipient, lesson, version
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ordered = self._rows(db, key)
            if stage in ordered:
                if ordered[stage][:4] == (runtime, issuer, evidence, stamp):
                    return False
                raise ValueError("Conflicting revision; retain initial receipt")
            if tuple(ordered) != STAGES[:STAGES.index(stage)]:
                raise ValueError("Previous verified stage is missing")
            if ordered and stamp < list(ordered.values())[-1][3]:
                raise ValueError("Event timestamp precedes prior stage")
            if stage == "retention" and event_time - datetime.fromisoformat(ordered["comprehension"][3]) < self.retention_delay:
                raise ValueError("Retention event is too early")
            if stage == "review" and (
                issuer in {row[0] for row in ordered.values()} or
                runtime in {row[0] for row in ordered.values()}
            ):
                raise ValueError("Review cannot use a participant runtime")
            if stage == "retention" and runtime == ordered["comprehension"][0]:
                raise ValueError("Retention requires a distinct execution runtime")
        # The host verifies authentic evidence, including outcome, timestamps,
        # canonical identities, globally namespaced evidence IDs, event times,
        # critical items and independence. This callback must be pure/repeatable;
        # concurrent proposals may verify more than once. No network here.
        if self.verify(recipient=recipient, runtime=runtime, lesson=lesson,
                       version=version, stage=stage, issuer=issuer, evidence=evidence, event_time=event_time,
                       previous=dict(ordered)) is not True:
            raise ValueError("Evidence not verified by the trusted host")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self._rows(db, key)
            if stage in latest and latest[stage][:4] == (runtime, issuer, evidence, stamp):
                return False
            if latest != ordered:
                raise ValueError("Concurrent evidence differs")
            try:
                db.execute("INSERT INTO learning35_verified_events VALUES (?,?,?,?,?,?,?,?,?)",
                           (recipient, runtime, lesson, version, stage, issuer, evidence, stamp, datetime.now(timezone.utc).isoformat()))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Authority receipt already used") from exc
        return True

    def _rows(self, db, key):
        rows = db.execute("""SELECT stage, runtime, issuer, evidence, event_time, observed FROM learning35_verified_events
                          WHERE recipient=? AND lesson=? AND version=?""", key)
        by_stage = {stage: (runtime, issuer, evidence, event_time, observed) for stage, runtime, issuer, evidence, event_time, observed in rows}
        return {stage: by_stage[stage] for stage in STAGES if stage in by_stage}

    def receipts(self, recipient, lesson, version):
        token(recipient)
        token(lesson)
        if type(version) is not int or not 1 <= version <= 2**31-1:
            raise ValueError("Invalid lesson version")
        with closing(self.connect()) as db:
            return self._rows(db, (recipient, lesson, version))

    def coverage(self, recipient):
        """Snapshot of accepted stages by lesson/version, without evidence payloads.

        Missing lessons are not known to this journal. A caller must compare this
        snapshot with the authorized curriculum; it is not a homologation.
        """
        token(recipient)
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT lesson, version, stage FROM learning35_verified_events "
                "WHERE recipient=? ORDER BY lesson, version", (recipient,)
            ).fetchall()
        grouped = {}
        for lesson, version, stage in rows:
            grouped.setdefault((lesson, version), set()).add(stage)
        return {key: tuple(s for s in STAGES if s in present)
                for key, present in grouped.items()}
