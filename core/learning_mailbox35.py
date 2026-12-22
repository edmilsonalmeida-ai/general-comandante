"""GENERAL #35 local LAB mailbox. Only trusted host code may open its database.

The injected authorizer MUST verify canonical identities and the active session
for each action. This module neither accepts credentials nor authenticates
network callers; do not expose it directly as an API or executor.
"""
import sqlite3
from contextlib import closing
from secrets import token_hex
from typing import NamedTuple

from core.learning_journal35 import token


class Delivery(NamedTuple):
    message: str
    plugin: str
    payload_ref: str
    challenge: str
    sender: str
    in_reply_to: str | None


class LearningMailbox:
    def __init__(self, path, authorize, *, registry=None, manifest_pin=None,
                 rotate_from=None, adopt_unsealed=False, legacy_fixture=False):
        if not callable(authorize):
            raise TypeError("Trusted host authorization adapter required")
        self.path = path
        self.authorize = authorize
        self.registry = registry
        self._pin = manifest_pin
        if registry is None:
            if manifest_pin is not None or rotate_from is not None or adopt_unsealed:
                raise PermissionError("Pinned LAB requires its approved manifest")
        else:
            if (type(manifest_pin) is not tuple or len(manifest_pin) != 4
                    or manifest_pin[:2] != (registry.version, registry.digest)
                    or type(manifest_pin[2]) is not int or not 1 <= manifest_pin[2] <= 2**63-1
                    or token(manifest_pin[3]) != getattr(authorize, "epoch", manifest_pin[3])):
                raise PermissionError("Manifest does not match active host policy")
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            unsealed = db.execute("""SELECT 1 FROM sqlite_master WHERE type='table' AND
                       name IN ('learning35_identities','learning35_grants','learning35_mail')""").fetchone()
            db.execute("""CREATE TABLE IF NOT EXISTS learning35_mailbox_policy (
                    slot INTEGER PRIMARY KEY CHECK(slot=1), mode TEXT NOT NULL,
                    version TEXT, digest TEXT, generation INTEGER, epoch TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS learning35_policy_epochs (
                    epoch TEXT PRIMARY KEY, generation INTEGER NOT NULL UNIQUE)""")
            current = self._policy(db)
            if current is not None and current[0] == "p0":
                db.execute("INSERT OR IGNORE INTO learning35_policy_epochs VALUES (?,?)",
                           (current[4], current[3]))
            requested = self._expected()
            clear = False
            if current is None:
                if rotate_from is not None:
                    raise PermissionError("Cannot rotate without an existing LAB seal")
                if unsealed and not (adopt_unsealed or legacy_fixture and registry is None):
                    raise PermissionError("Unsealed mailbox requires explicit offline adoption")
                clear = bool(unsealed and adopt_unsealed)
                if registry is not None:
                    self._reserve_epoch(db, manifest_pin)
                db.execute("INSERT INTO learning35_mailbox_policy VALUES (1,?,?,?,?,?)", requested)
            elif current != requested:
                if (registry is None or current[0] != "p0" or rotate_from != current[1:]
                        or manifest_pin[2] <= current[3] or manifest_pin[3] == current[4]):
                    raise PermissionError("Stale or missing manifest; explicit host rotation required")
                self._reserve_epoch(db, manifest_pin)
                db.execute("UPDATE learning35_mailbox_policy SET mode=?,version=?,digest=?,generation=?,epoch=? WHERE slot=1",
                           requested)
                clear = True
            if clear and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning35_grants'").fetchone():
                db.execute("DELETE FROM learning35_grants")
            for sql in """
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
                CREATE TABLE IF NOT EXISTS learning35_replies (
                    request TEXT PRIMARY KEY REFERENCES learning35_mail(message),
                    response TEXT NOT NULL UNIQUE REFERENCES learning35_mail(message),
                    CHECK(request <> response));
            """.split(";"):
                if sql.strip():
                    db.execute(sql)

    @staticmethod
    def _reserve_epoch(db, pin):
        try:
            db.execute("INSERT INTO learning35_policy_epochs VALUES (?,?)", (pin[3], pin[2]))
        except sqlite3.IntegrityError as exc:
            raise PermissionError("Manifest epoch or generation was already used") from exc

    def _expected(self):
        return ("fixture", None, None, None, None) if self._pin is None else ("p0", *self._pin)

    @staticmethod
    def _policy(db):
        return db.execute("SELECT mode,version,digest,generation,epoch FROM learning35_mailbox_policy WHERE slot=1").fetchone()

    def _check_seal(self, db):
        if self._policy(db) != self._expected():
            raise PermissionError("Mailbox policy changed; stale instance denied")
        if self.registry is not None and (
            (self.registry.version, self.registry.digest) != self._pin[:2]
            or getattr(self.authorize, "epoch", self._pin[3]) != self._pin[3]
        ):
            raise PermissionError("Host authority or manifest no longer matches the seal")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA foreign_keys=ON")
        return closing(db)

    def _allow(self, session, *, action, subject, authority, principal, **scope):
        if self.registry is not None:
            scope.update(self.registry.context(action, subject, plugin=scope.get("plugin"),
                                               recipient=scope.get("recipient")))
            scope["manifest_generation"] = self._pin[2]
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
            self._check_seal(db)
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
            self._check_seal(db)
            self._check(db, session, subject, "grant" if enabled else "revoke", plugin=plugin)
            if enabled:
                db.execute("INSERT OR IGNORE INTO learning35_grants VALUES (?,?)", (subject, plugin))
            else:
                db.execute("DELETE FROM learning35_grants WHERE subject=? AND plugin=?", (subject, plugin))

    def enqueue(self, session, message, sender, recipient, plugin, payload_ref):
        for value in (message, sender, recipient, plugin, payload_ref):
            token(value)
        if sender == recipient:
            raise ValueError("Sender and recipient must differ")
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_seal(db)
            self._check(db, session, sender, "enqueue", recipient=recipient, plugin=plugin,
                        message=message, payload_ref=payload_ref)
            self._binding(db, recipient)
            self._grant(db, recipient, plugin)
            return self._store(db, message, sender, recipient, plugin, payload_ref)

    @staticmethod
    def _store(db, message, sender, recipient, plugin, payload_ref, request=None):
        previous = db.execute("""SELECT m.sender, m.recipient, m.plugin, m.payload_ref, r.request
            FROM learning35_mail m LEFT JOIN learning35_replies r ON r.response=m.message
            WHERE m.message=?""", (message,)).fetchone()
        fields = sender, recipient, plugin, payload_ref
        if previous is not None:
            if previous != (*fields, request):
                raise ValueError("Conflicting message ID")
            return False
        db.execute("INSERT INTO learning35_mail VALUES (?,?,?,?,?,?,NULL)",
                   (message, *fields, token_hex(24)))
        if request is not None:
            try:
                db.execute("INSERT INTO learning35_replies VALUES (?,?)", (request, message))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Request already has a response") from exc
        return True

    def reply(self, session, subject, request, challenge, message, payload_ref):
        """Store a single correlated reply. No implicit ACK or plugin dispatch."""
        for value in (subject, request, challenge, message, payload_ref):
            token(value)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_seal(db)
            row = db.execute("""SELECT sender, plugin FROM learning35_mail
                WHERE message=? AND recipient=? AND challenge=? AND sender<>recipient""",
                             (request, subject, challenge)).fetchone()
            if row is None:
                raise PermissionError("Unknown or invalid challenge")
            recipient, plugin = row
            self._check(db, session, subject, "reply", recipient=recipient, plugin=plugin,
                        request=request, message=message, payload_ref=payload_ref, challenge=challenge)
            self._binding(db, recipient)
            self._grant(db, subject, plugin)
            self._grant(db, recipient, plugin)
            return self._store(db, message, subject, recipient, plugin, payload_ref, request)

    def _grant(self, db, recipient, plugin):
        if db.execute("SELECT 1 FROM learning35_grants WHERE subject=? AND plugin=?",
                      (recipient, plugin)).fetchone() is None:
            raise PermissionError("Plugin not authorized for recipient")

    def pending(self, session, subject, plugin):
        """Keep the original four-column API."""
        return [row[:4] for row in self.deliveries(session, subject, plugin)]

    def deliveries(self, session, subject, plugin):
        """Scoped inbox, including the sender and the original message ID for a reply."""
        token(subject)
        token(plugin)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_seal(db)
            self._check(db, session, subject, "read", plugin=plugin)
            rows = db.execute("""SELECT m.message, m.plugin, m.payload_ref, m.challenge, m.sender, r.request
                FROM learning35_mail m JOIN learning35_grants g
                ON g.subject=m.recipient AND g.plugin=m.plugin
                LEFT JOIN learning35_replies r ON r.response=m.message
                WHERE m.recipient=? AND m.plugin=? AND m.receipt IS NULL ORDER BY m.message""", (subject, plugin)).fetchall()
            visible = []
            for row in rows:
                if self.registry is not None:
                    try:
                        self.registry.context("enqueue", row[4], plugin=plugin, recipient=subject)
                    except PermissionError:
                        continue  # Removed senders do not revive when receivers regain access.
                visible.append(Delivery(*row))
            return visible

    def acknowledge(self, session, subject, message, challenge, receipt):
        for value in (subject, message, challenge, receipt):
            token(value)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_seal(db)
            row = db.execute("""SELECT plugin, payload_ref, challenge, receipt, sender
                FROM learning35_mail WHERE recipient=? AND message=?""", (subject, message)).fetchone()
            if row is None or row[2] != challenge:
                raise PermissionError("Unknown or invalid challenge")
            plugin, payload_ref, _, previous, sender = row
            if self.registry is not None:
                self.registry.context("enqueue", sender, plugin=plugin, recipient=subject)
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
