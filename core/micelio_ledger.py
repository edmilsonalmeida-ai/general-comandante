"""Single verified receipt journal for GENERAL #35. No delivery or network I/O."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

STAGES = ("delivery", "comprehension", "practice", "retention", "review")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", re.ASCII)


def token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("Expected a sanitized identifier")
    return value


def _key(recipient, lesson, version):
    if type(version) is not int or not 1 <= version <= 2**31 - 1:
        raise ValueError("Invalid lesson version")
    return token(recipient), token(lesson), version


def _digest(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Non-empty content required")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Receipt:
    runtime: str
    issuer: str
    evidence: str
    event_time: datetime


class MicelioLedger:
    """Only a trusted host can attest to the facts behind an event.

    verify must be pure and repeatable. It must authenticate the participant,
    runtime, issuer, time, source, rubric, result, independence and globally
    namespaced evidence ID, including all supplied details. A return value
    other than True never advances the journal.
    """

    def __init__(self, path, verify, retention_delay=3600):
        if not callable(verify):
            raise TypeError("An authoritative verifier is required")
        if type(retention_delay) is not int or retention_delay < 60:
            raise ValueError("Retention delay must be at least 60 seconds")
        self.retention_delay = timedelta(seconds=retention_delay)
        self.path, self.verify = path, verify
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables.intersection({"learning35_receipts", "learning35_stage_receipts",
                                    "deliveries", "assessments", "practices", "reviews"}):
                raise ValueError("Use a fresh LAB database. Legacy receipts require revalidation")
            db.execute("""CREATE TABLE IF NOT EXISTS learning35_verified_events (
                recipient TEXT NOT NULL, runtime TEXT NOT NULL,
                lesson TEXT NOT NULL, version INTEGER NOT NULL,
                stage TEXT NOT NULL, issuer TEXT NOT NULL,
                evidence TEXT NOT NULL, event_time TEXT NOT NULL, observed TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY(recipient, lesson, version, stage),
                UNIQUE(evidence)
            )""")
            # Preserve verified PR #40 events without inventing missing details.
            columns = {r[1] for r in db.execute("PRAGMA table_info(learning35_verified_events)")}
            if "details" not in columns:
                db.execute("ALTER TABLE learning35_verified_events ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def deliver(self, agent_id, lesson_id, version, payload, *, source_ref, receipt):
        details = {"payload_hash": _digest(payload), "source_ref": token(source_ref)}
        self._submit(agent_id, lesson_id, version, "delivery", receipt, details)
        return details["payload_hash"]

    def assess(self, agent_id, lesson_id, version, assessment_id, score, critical_pass,
               answers, *, receipt, retention=False):
        if type(score) not in (int, float) or not 80 <= score <= 100 or critical_pass is not True:
            raise ValueError("Require a score of 80..100 and all critical items passed")
        if type(retention) is not bool:
            raise ValueError("Invalid retention flag")
        stage = "retention" if retention else "comprehension"
        details = {"assessment_id": token(assessment_id), "score": float(score),
                   "critical_pass": critical_pass, "answers_hash": _digest(answers)}
        self._submit(agent_id, lesson_id, version, stage, receipt, details)
        return details["answers_hash"]

    def practice(self, agent_id, mission_id, tool, result, lesson_id, *, version, receipt):
        details = {"mission_id": token(mission_id), "tool": token(tool), "result_hash": _digest(result)}
        self._submit(agent_id, lesson_id, version, "practice", receipt, details)
        return details["result_hash"]

    def review(self, agent_id, lesson_id, version, verdict, notes, *, receipt):
        if verdict != "PASS":
            raise ValueError("Only an independently approved review advances the journal")
        details = {"verdict": verdict, "review_hash": _digest(notes)}
        self._submit(agent_id, lesson_id, version, "review", receipt, details)
        return details["review_hash"]

    def _submit(self, agent, lesson, version, stage, receipt, details):
        # The cycle-1 catalog spells integral revisions as N.0. Never truncate N.x.
        if isinstance(version, str) and re.fullmatch(r"[1-9][0-9]{0,9}\.0", version):
            version = int(version[:-2])
        if not isinstance(receipt, Receipt):
            raise TypeError("Receipt required")
        self._record(_key(agent, lesson, version), stage, receipt, details)

    def record(self, *, recipient, runtime, lesson, version, stage, issuer, evidence, event_time):
        """Original #40 API for receipts whose full details stay with the host."""
        return self._record(_key(recipient, lesson, version), stage,
                            Receipt(runtime, issuer, evidence, event_time), {})

    @staticmethod
    def _rows(db, key):
        rows = db.execute("""SELECT stage, runtime, issuer, evidence, event_time, observed, details
                             FROM learning35_verified_events
                             WHERE recipient=? AND lesson=? AND version=?""", key)
        by_stage = {r[0]: r[1:] for r in rows}
        return {stage: by_stage[stage] for stage in STAGES if stage in by_stage}

    @staticmethod
    def _duplicate(rows, stage, identity, metadata):
        if stage not in rows:
            return False
        row = rows[stage]
        if row[:4] != identity or row[5] != metadata:
            raise ValueError("Conflicting revision. Initial receipt preserved")
        return True

    def _record(self, key, stage, receipt, details):
        recipient, lesson, version = key
        runtime, issuer, evidence = map(token, (receipt.runtime, receipt.issuer, receipt.evidence))
        if stage not in STAGES:
            raise ValueError("Invalid stage")
        event_time = receipt.event_time
        if not isinstance(event_time, datetime) or event_time.utcoffset() is None:
            raise ValueError("Authoritative event timestamp must be timezone-aware")
        event_time = event_time.astimezone(timezone.utc)
        if event_time > datetime.now(timezone.utc):
            raise ValueError("Future event timestamp")
        stamp = event_time.isoformat()
        identity = runtime, issuer, evidence, stamp
        metadata = json.dumps(details, sort_keys=True, separators=(",", ":"))
        with closing(self.connect()) as db:
            previous = self._rows(db, key)
        if self._duplicate(previous, stage, identity, metadata):
            return False
        if tuple(previous) != STAGES[:STAGES.index(stage)]:
            raise ValueError("Previous verified stage is missing")
        if previous:
            if bool(details) != (previous["delivery"][5] != "{}"):
                raise ValueError("Do not mix detailed and external-only receipts in a sequence")
            if stamp < next(reversed(previous.values()))[3]:
                raise ValueError("Event timestamp precedes prior stage")
        runtimes = {row[0] for row in previous.values()}
        if stage == "retention":
            first = previous["comprehension"]
            if event_time - datetime.fromisoformat(first[3]) < self.retention_delay:
                raise ValueError("Retention event is too early")
            if runtime in runtimes:
                raise ValueError("Retention requires a fresh execution runtime")
            if details and details["assessment_id"] == json.loads(first[5])["assessment_id"]:
                raise ValueError("Retention requires a new assessment")
        if stage == "review":
            if issuer in (recipient, runtime) or runtime == recipient or {issuer, runtime} & runtimes:
                raise ValueError("Review must be independent")
            if details and issuer in {row[1] for row in previous.values()}:
                raise ValueError("A participant issuer cannot review its own evidence")

        # Never hold a SQLite write lock while calling the verifier.
        context = dict(recipient=recipient, runtime=runtime, lesson=lesson, version=version,
                       stage=stage, issuer=issuer, evidence=evidence, event_time=event_time,
                       previous={s: row[:5] for s, row in previous.items()})
        if details:
            context["details"] = details.copy()
        if self.verify(**context) is not True:
            raise ValueError("Evidence not verified by the trusted host")

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            latest = self._rows(db, key)
            if self._duplicate(latest, stage, identity, metadata):
                return False
            if latest != previous:
                raise ValueError("Concurrent evidence differs")
            if stage == "practice" and details:
                used = db.execute("""SELECT details FROM learning35_verified_events
                                     WHERE recipient=? AND stage='practice'""", (recipient,))
                if any(json.loads(r[0]).get("mission_id") == details["mission_id"] for r in used):
                    raise ValueError("Mission already used by participant")
            try:
                db.execute("""INSERT INTO learning35_verified_events
                    (recipient, runtime, lesson, version, stage, issuer, evidence, event_time, observed, details)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (recipient, runtime, lesson, version, stage, issuer, evidence, stamp,
                     datetime.now(timezone.utc).isoformat(), metadata))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Authority receipt already used") from exc
        return True

    def receipts(self, recipient, lesson, version):
        with closing(self.connect()) as db:
            rows = self._rows(db, _key(recipient, lesson, version))
        return {stage: row[:5] for stage, row in rows.items()}

    def details(self, recipient, lesson, version):
        """Detailed fields for a single verified sequence. No raw answers or results."""
        with closing(self.connect()) as db:
            rows = self._rows(db, _key(recipient, lesson, version))
        return {stage: json.loads(row[5]) for stage, row in rows.items()}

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


LearningJournal = MicelioLedger
