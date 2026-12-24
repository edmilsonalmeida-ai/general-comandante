"""Private content adapter for isolated GENERAL LAB hosts.

Host-owned file and parent directory are part of the trust boundary. Never use
a shared public database, untrusted path, or expose these management methods
to agents. Explicit grants are scoped to a single actor/session/generation/read
and subject. This is not a distributed revocation fence or enrollment service.
"""
from contextlib import closing
from hashlib import sha256
import sqlite3

from core.colony_content_resolver35 import (
    ContentScope, MAX_BYTES, MAX_ROWS, MAX_TOTAL_BYTES, REF,
)
from core.micelio_ledger import token


class PrivateContentStore:
    def __init__(self, path):
        self.path = str(path)
        if self.path == ":memory:" or not self.path:
            raise ValueError("Persistent private LAB path required")
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS content35 ("
                       "ref TEXT PRIMARY KEY, value BLOB NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS content35_grant ("
                       "actor TEXT, session TEXT, generation INTEGER, action TEXT, "
                       "subject TEXT, ref TEXT REFERENCES content35(ref), "
                       "PRIMARY KEY(actor,session,generation,action,subject,ref))")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _scope(scope):
        if (type(scope) is not ContentScope or type(scope.generation) is not int
                or not 1 <= scope.generation < 2**63
                or scope.action not in ("read_memory", "read_messages")
                or type(scope.reference) is not str or not REF.fullmatch(scope.reference)):
            raise PermissionError("Content scope denied")
        return (token(scope.actor), token(scope.session), scope.generation,
                scope.action, token(scope.subject), scope.reference)

    def put(self, value):
        if type(value) is not bytes or len(value) > MAX_BYTES:
            raise ValueError("Invalid content size or type")
        ref = "sha256:" + sha256(value).hexdigest()
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO content35 VALUES (?,?)", (ref, value))
        return ref

    def grant(self, scope):
        args = self._scope(scope)
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO content35_grant VALUES (?,?,?,?,?,?)", args)

    def revoke(self, scope):
        args = self._scope(scope)
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM content35_grant WHERE actor=? AND session=? "
                       "AND generation=? AND action=? AND subject=? AND ref=?", args)

    def resolve_batch(self, scopes):
        """One serialized local transaction; fail closed, no partial return."""
        if type(scopes) not in (list, tuple) or len(scopes) > MAX_ROWS:
            raise PermissionError("Content batch denied")
        out, total = [], 0
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for scope in scopes:
                args = self._scope(scope)
                row = db.execute(
                    "SELECT length(c.value) FROM content35 c JOIN content35_grant g "
                    "ON c.ref=g.ref WHERE g.actor=? AND g.session=? AND g.generation=? "
                    "AND g.action=? AND g.subject=? AND g.ref=?", args).fetchone()
                if row is None or not 0 <= row[0] <= MAX_BYTES:
                    raise PermissionError("Content resolution denied")
                total += row[0]
                if total > MAX_TOTAL_BYTES:
                    raise PermissionError("Content batch denied")
                value = db.execute("SELECT value FROM content35 WHERE ref=?",
                                   (scope.reference,)).fetchone()[0]
                if (type(value) is not bytes or len(value) != row[0]
                        or "sha256:" + sha256(value).hexdigest() != scope.reference):
                    raise PermissionError("Content integrity denied")
                out.append(value)
        return tuple(out)
