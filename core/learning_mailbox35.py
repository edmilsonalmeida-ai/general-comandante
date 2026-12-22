"""GENERAL #35 local LAB mailbox. Only trusted host code may open its database.

The injected authorizer MUST verify canonical identities and the active session
for each action. This module neither accepts credentials nor authenticates
network callers; do not expose it directly as an API or executor.
"""
import sqlite3
from contextlib import closing
from secrets import token_hex

from core.learning_journal35 import token


class LearningMailbox:
    def __init__(self, path, authorize):
        if not callable(authorize):
            raise TypeError("Trusted host authorization adapter required")
        self.path = path
        self.authorize = authorize
        with self.connect() as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS learning35_identities (
                    subject TEXT PRIMARY KEY, authority TEXT NOT NULL,
                    principal TEXT NOT NULL, UNIQUE(authority, principal));
                CREATE TABLE IF NOT EXISTS learning35_grants (
                    subject TEXT NOT NULL, plugin TEXT NOT NULL,
                    PRIMARY KEY(subject, plugin));
                CREATE TABLE IF NOT EXISTS learning35_mail (
                    message TEXT PRIMARY KEY, sender TEXT NOT NULL,
                    recipient TEXT NOT NULL, plugin TEXT NOT NULL,
                    payload_ref TEXT NOT NULL, challenge TEXT NOT NULL UNIQUE,
                    receipt TEXT UNIQUE);
            """)

    def connect(self):
        return closing(sqlite3.connect(self.path, timeout=15))

    def _allow(self, session, *, action, subject, authority, principal, **scope):
        if self.authorize(session, action=action, subject=subject, authority=authority,
                          principal=principal, **scope) is not True:
            raise PermissionError("Identity, session or scope not authorized")

    def _consume(self, db, session):
        # The concrete LAB authority opts in to a durable replay guard.
        consume = getattr(self.authorize, "consume", None)
        if consume is not None:
            consume(db, session)

    def _binding(self, db, subject):
        r = db.execute("SELECT authority, principal FROM learning35_identities WHERE subject=?",
                       (subject,)).fetchone()
        if r is None:
            raise PermissionError("Subject has no established host binding")
        return r

    def _check(self, db, session, subject, action, **scope):
        authority, principal = self._binding(db, subject)
        self._allow(session, action=action, subject=subject, authority=authority,
                    principal=principal, **scope)
        self._consume(db, session)

    def register(self, session, subject, authority, principal):
        for value in (subject, authority, principal):
            token(value)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._allow(session, action="register", subject=subject, authority=authority,
                        principal=principal)
            self._consume(db, session)
            row = db.execute("SELECT authority, principal FROM learning35_identities WHERE subject=?",
                             (subject,)).fetchone()
            if row == (authority, principal):
                return False
            if row is not None:
                raise PermissionError("Binding conflict; no automatic reassignment")
            try:
                db.execute("INSERT INTO learning35_identities VALUES (?,?,?)",
                           (subject, authority, principal))
            except sqlite3.IntegrityError as exc:
                raise PermissionError("Host principal already bound") from exc
        return True

    def grant(self, session, subject, plugin, enabled):
        token(subject)
        token(plugin)
        if type(enabled) is not bool:
            raise ValueError("Expected explicit grant/revoke decision")
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check(db, session, subject, "grant" if enabled else "revoke", plugin=plugin)
            if enabled:
                db.execute("INSERT OR IGNORE INTO learning35_grants VALUES (?,?)", (subject, plugin))
            else:
                db.execute("DELETE FROM learning35_grants WHERE subject=? AND plugin=?", (subject, plugin))

    def enqueue(self, session, message, sender, recipient, plugin, payload_ref):
        for value in (message, sender, recipient, plugin, payload_ref):
            token(value)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check(db, session, sender, "enqueue", recipient=recipient, plugin=plugin,
                        message=message, payload_ref=payload_ref)
            self._binding(db, recipient)
            self._grant(db, recipient, plugin)
            fields = sender, recipient, plugin, payload_ref
            previous = db.execute("SELECT sender, recipient, plugin, payload_ref FROM learning35_mail WHERE message=?",
                                  (message,)).fetchone()
            if previous is not None:
                if previous != fields:
                    raise ValueError("Conflicting message ID")
                return False
            db.execute("INSERT INTO learning35_mail VALUES (?,?,?,?,?,?,NULL)",
                       (message, *fields, token_hex(24)))
        return True

    def _grant(self, db, recipient, plugin):
        if db.execute("SELECT 1 FROM learning35_grants WHERE subject=? AND plugin=?",
                      (recipient, plugin)).fetchone() is None:
            raise PermissionError("Plugin not authorized for recipient")

    def pending(self, session, subject, plugin):
        token(subject)
        token(plugin)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check(db, session, subject, "read", plugin=plugin)
            return db.execute("""SELECT m.message, m.plugin, m.payload_ref, m.challenge
                FROM learning35_mail m JOIN learning35_grants g
                ON g.subject=m.recipient AND g.plugin=m.plugin
                WHERE m.recipient=? AND m.plugin=? AND m.receipt IS NULL ORDER BY m.message""", (subject, plugin)).fetchall()

    def acknowledge(self, session, subject, message, challenge, receipt):
        for value in (subject, message, challenge, receipt):
            token(value)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT plugin, payload_ref, challenge, receipt
                FROM learning35_mail WHERE recipient=? AND message=?""", (subject, message)).fetchone()
            if row is None or row[2] != challenge:
                raise PermissionError("Unknown or invalid challenge")
            plugin, payload_ref, _, previous = row
            self._grant(db, subject, plugin)
            self._check(db, session, subject, "acknowledge", plugin=plugin,
                        message=message, payload_ref=payload_ref, challenge=challenge, receipt=receipt)
            if previous == receipt:
                return False
            if previous is not None:
                raise ValueError("Challenge already consumed")
            try:
                db.execute("UPDATE learning35_mail SET receipt=? WHERE message=?", (receipt, message))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Receipt already consumed") from exc
        return True
