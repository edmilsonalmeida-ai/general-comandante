"""Non-dispatching GENERAL #26 LAB prototype; never opens a live ledger."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from time import time
from uuid import uuid4

from general_executor.finance_reconcile import CAP, identifier

QUOTA = "codex_chat_login"
PAID = "deepseek_api"


class Denied(ValueError):
    pass


@dataclass(frozen=True)
class Intent:
    request_id: str
    owner: str
    mode: str
    payload_sha256: str
    max_micro_usd: int
    tariff_revision: str

    def digest(self):
        if self.mode not in {QUOTA, PAID}:
            raise Denied("transport not authorized")
        for label in (self.request_id, self.owner, self.tariff_revision):
            identifier(label)
        if (not isinstance(self.payload_sha256, str)
                or len(self.payload_sha256) != 64
                or any(c not in "0123456789abcdef" for c in self.payload_sha256)):
            raise Denied("invalid payload digest")
        n = self.max_micro_usd
        if (type(n) is not int or not 0 <= n <= CAP
                or (self.mode == QUOTA) != (n == 0)
                or (self.mode == QUOTA) != (self.tariff_revision == "quota-only")):
            raise Denied("transport accounting mismatch")
        terms = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(terms.encode()).hexdigest()


class LabAuthority:
    """Trusted fixture administration only; no DB filename or live execution API."""

    def __init__(self, *, settled_micro_usd, legacy_held_micro_usd, quota_turns,
                 fixture_tariff):
        for n, limit in ((settled_micro_usd, CAP), (legacy_held_micro_usd, CAP),
                         (quota_turns, CAP)):
            if type(n) is not int or not 0 <= n <= limit:
                raise Denied("invalid fixture inventory")
        if settled_micro_usd + legacy_held_micro_usd > CAP:
            raise Denied("invalid fixture balance")
        if identifier(fixture_tariff) == "quota-only":
            raise Denied("invalid fixture tariff")
        self._tariff = fixture_tariff
        self._uri = "file:general-lab-" + uuid4().hex + "?mode=memory&cache=shared"
        self._keeper = sqlite3.connect(self._uri, uri=True)
        with self._keeper:
            self._keeper.executescript("""
                CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1),
                  cap INTEGER NOT NULL, historical INTEGER NOT NULL,
                  legacy_held INTEGER NOT NULL, quota_turns INTEGER NOT NULL);
                CREATE TABLE approval (id TEXT PRIMARY KEY, digest TEXT NOT NULL,
                  expires INTEGER NOT NULL);
                CREATE TABLE calls (id TEXT PRIMARY KEY, owner TEXT NOT NULL,
                  mode TEXT NOT NULL, reserved INTEGER NOT NULL,
                  permit TEXT NOT NULL UNIQUE, actual INTEGER, receipt TEXT UNIQUE);
            """)
            self._keeper.execute("INSERT INTO config VALUES (1,?,?,?,?)",
                                 (CAP, settled_micro_usd, legacy_held_micro_usd, quota_turns))

    def close(self):
        self._keeper.close()

    @contextmanager
    def _tx(self):
        db = sqlite3.connect(self._uri, uri=True)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except sqlite3.OperationalError as exc:
            db.rollback()
            raise Denied("ledger unavailable; no grant") from exc
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def approve_fixture(self, intent, approved_digest, expires):
        if (intent.digest() != approved_digest or type(expires) is not int
                or not int(time()) < expires <= int(time()) + 3600):
            raise Denied("approval does not bind valid terms")
        with self._tx() as db:
            if not db.execute("INSERT OR IGNORE INTO approval VALUES (?,?,?)",
                              (intent.request_id, approved_digest, expires)).rowcount:
                raise Denied("approval replay")

    def reserve_before_transport_fixture(self, intent, principal, payload):
        digest = intent.digest()
        if (principal != intent.owner or not isinstance(payload, bytes)
                or hashlib.sha256(payload).hexdigest() != intent.payload_sha256):
            raise Denied("ownership or payload mismatch")
        if intent.mode == PAID and intent.tariff_revision != self._tariff:
            raise Denied("tariff mismatch")
        with self._tx() as db:
            approval = db.execute("SELECT digest,expires FROM approval WHERE id=?",
                                  (intent.request_id,)).fetchone()
            if not approval or approval[0] != digest or approval[1] <= time():
                raise Denied("approval invalid or expired")
            if db.execute("SELECT 1 FROM calls WHERE id=?", (intent.request_id,)).fetchone():
                raise Denied("no redispatch")
            cap, historical, legacy_held, quota = db.execute("SELECT cap,historical,"
                "legacy_held,quota_turns FROM config WHERE id=1").fetchone()
            if intent.mode == QUOTA:
                if db.execute("SELECT COUNT(*) FROM calls WHERE mode=?", (QUOTA,)).fetchone()[0] >= quota:
                    raise Denied("local quota allowance exhausted")
            else:
                # Unknown POST outcome keeps the reservation and freezes further paid grants.
                settled, pending = db.execute("SELECT COALESCE(SUM(actual),0),"
                    "COUNT(*)-COUNT(actual) FROM calls WHERE mode=?", (PAID,)).fetchone()
                if legacy_held or pending or historical + settled + intent.max_micro_usd > cap:
                    raise Denied("budget unavailable or unresolved paid outcome")
            permit = uuid4().hex
            db.execute("INSERT INTO calls VALUES (?,?,?,?,?,NULL,NULL)",
                       (intent.request_id, principal, intent.mode, intent.max_micro_usd, permit))
        # An opaque fixture proof, never accepted by a provider.
        return permit

    def settle_fixture(self, request_id, principal, permit, actual_micro_usd, provider_receipt):
        if type(actual_micro_usd) is not int or not 0 <= actual_micro_usd <= CAP:
            raise Denied("invalid amount")
        identifier(provider_receipt)
        with self._tx() as db:
            row = db.execute("SELECT mode,reserved,actual FROM calls WHERE id=? AND owner=?"
                             " AND permit=?", (request_id, principal, permit)).fetchone()
            if not row or row[2] is not None or actual_micro_usd > row[1]:
                raise Denied("invalid or repeated settlement; hold retained")
            # Namespaces differ: Codex session IDs are not API debits.
            if not db.execute("UPDATE OR IGNORE calls SET actual=?,receipt=? WHERE id=?",
                              (actual_micro_usd, row[0] + ":" + provider_receipt,
                               request_id)).rowcount:
                raise Denied("receipt replay; hold retained")
