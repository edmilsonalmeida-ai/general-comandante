"""GENERAL #35 local host authority; authenticated LAB evidence, not provider signatures."""
import hashlib
import hmac
import json
import re
import sqlite3
import time
from secrets import token_hex

from core.micelio_ledger import token

NONCE = re.compile(r"[0-9a-f]{48}")
MAX_TTL = 120


def _bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def sign_lab(key, *, kid, runtime, audience, epoch, kind, claims, ttl=60, now=None):
    """Issue only inside the trusted LOCAL host or an explicitly enrolled client."""
    if type(key) is not bytes or len(key) != 32:
        raise ValueError("Expected a separate 32-byte secret")
    if type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
        raise ValueError("Invalid envelope lifetime")
    now = int(time.time()) if now is None else now
    if type(now) is not int:
        raise ValueError("Expected epoch seconds")
    payload = dict(domain="general-35-local-v1", kid=token(kid), runtime=token(runtime),
                   audience=token(audience), epoch=token(epoch), kind=kind, claims=claims, nonce=token_hex(24), issued=now, expires=now+ttl)
    raw = _bytes(payload)
    if len(raw) > 4096:
        raise ValueError("Oversize envelope")
    return raw, hmac.digest(key, raw, "sha256")


class LabAuthority:
    """Construct only from private host policy. Only hashes/refs enter SQLite."""
    def __init__(self, keys, scopes, *, audience, epoch, clock=time.time):
        self.audience, self.epoch = token(audience), token(epoch)
        self.keys = dict(keys)
        self.scopes = {kid: frozenset(policy) for kid, policy in scopes.items()}
        if (set(self.keys) != set(self.scopes) or len(set(self.keys.values())) != len(self.keys)
                or any(type(key) is not bytes or len(key) != 32 for key in self.keys.values())):
            raise ValueError("Each configured identity requires its own private 32-byte host key")
        self.clock = clock

    def _verified(self, envelope, kind, claims, policy, runtime=None):
        try:
            raw, tag = envelope
            if type(raw) is not bytes or len(raw) > 4096 or type(tag) is not bytes or len(tag) != 32:
                return None
            frame = json.loads(raw)
            if not isinstance(frame, dict):
                return None
            if set(frame) != {"domain","kid","runtime","kind","claims","nonce","issued","expires","audience","epoch"}:
                return None
            kid = token(frame["kid"])
            key = self.keys.get(kid)
            if key is None or not hmac.compare_digest(tag, hmac.digest(key, raw, "sha256")):
                return None
            node = token(frame["runtime"])
            issued, expires = frame["issued"], frame["expires"]
            if (raw != _bytes(frame) or frame["domain"] != "general-35-local-v1" or frame["kind"] != kind
                    or frame["audience"] != self.audience or frame["epoch"] != self.epoch
                    or _bytes(frame["claims"]) != _bytes(claims) or not NONCE.fullmatch(frame["nonce"])
                    or (runtime is not None and node != runtime) or type(issued) is not int or type(expires) is not int
                    or not 0 < expires-issued <= MAX_TTL or not issued <= int(self.clock()) < expires
                    or (*policy, node) not in self.scopes[kid]):
                return None
            return frame
        except (ValueError, TypeError, KeyError, RecursionError):
            return None

    def __call__(self, session, *, action, subject, authority, principal, **scope):
        claims = dict(action=action, subject=subject, authority=authority, principal=principal, **scope)
        policy = (action, subject, authority, principal, scope.get("plugin"))
        # Operators register and grant on behalf of a subject using their own runtime.
        runtime = None if action in ("register", "grant", "revoke") else scope.get("runtime_binding")
        return self._verified(session, "mailbox", claims, policy, runtime) is not None

    def consume(self, db, session):
        """Called by an authorized mailbox transaction only, after verification."""
        frame = json.loads(session[0])
        db.execute("""CREATE TABLE IF NOT EXISTS learning35_epoch_nonces
                      (audience TEXT, epoch TEXT, kid TEXT, nonce TEXT, expires INTEGER NOT NULL,
                       PRIMARY KEY(audience, epoch, kid, nonce))""")
        # Do not purge here: a clock rollback must not reopen a consumed nonce.
        try:
            db.execute("INSERT INTO learning35_epoch_nonces VALUES (?,?,?,?,?)",
                       (frame["audience"], frame["epoch"], frame["kid"], frame["nonce"], frame["expires"]))
        except sqlite3.IntegrityError as exc:
            raise PermissionError("Authorization envelope was already consumed") from exc

    def receipt_verifier(self, lookup):
        """lookup(evidence) resolves a detached host envelope from a private store."""
        def verify(*, recipient, runtime, lesson, version, stage, issuer, evidence, event_time,
                   previous, details=None):
            claims = dict(recipient=recipient, runtime=runtime, lesson=lesson, version=version,
                          stage=stage, issuer=issuer, evidence=evidence, event_time=event_time.isoformat(),
                          details={} if details is None else details)
            policy = ("receipt", recipient, "local", issuer, stage)
            envelope = lookup(evidence)
            return self._verified(envelope, "receipt", claims, policy, runtime) is not None
        return verify
