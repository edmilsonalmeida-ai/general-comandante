"""GENERAL #44: trusted-host LAB connector, not a public API or enrollment service.

An independent executor needs its own provisioned Firecrawl credential.
ChatGPT plugin sessions are not reusable API credentials. All other connectors
remain disabled until a separately verified host adapter is implemented.
"""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler

from core.colony_registry import ColonyRegistry

CAPABILITY = "research44-firecrawl"
SOURCE = "https://www.ibge.gov.br/cidades-e-estados/mt/primavera-do-leste.html"
ENDPOINT = "https://api.firecrawl.dev/v2/scrape"
MAX_RESPONSE = 2_000_000
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z", re.ASCII)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode("ascii")).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Firecrawl:
    """Fixed public source and API endpoint; no arbitrary URLs or browser access."""
    def __init__(self, env=None):
        env = os.environ if env is None else env
        key = env.get("GENERAL44_FIRECRAWL_API_KEY", "")
        if (env.get("GENERAL44_LIVE_ALLOWED") != "yes" or not key
                or len(key) > 512 or not key.isascii() or any(c.isspace() for c in key)):
            raise PermissionError("Live adapter not configured or approved")
        self._key = key

    def __call__(self, source):
        if source != SOURCE:
            raise PermissionError("Source not approved")
        body = canonical({"url": SOURCE, "formats": ["markdown"], "onlyMainContent": True,
                          "maxAge": 0, "proxy": "basic"}).encode("ascii")
        req = Request(ENDPOINT, data=body, headers={"Authorization": "Bearer " + self._key,
                      "Content-Type": "application/json"}, method="POST")
        with build_opener(NoRedirect()).open(req, timeout=30) as response:
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Oversize provider response")
        return json.loads(raw)


class ResearchJournal:
    """Single trusted host/private SQLite journal; not a distributed ledger.

    authorize is a private host callback that must verify the active session,
    actor, executor, manifest pin, exact request and explicit credit budget.
    It is not supplied by an agent. The journal reserves before calling the
    provider. An ambiguous interrupted/failed call is never retried automatically.
    """
    def __init__(self, path, *, registry, manifest_digest, authorize, adapter, credit_budget):
        if (type(registry) is not ColonyRegistry or registry.digest != manifest_digest
                or not callable(authorize) or not callable(adapter)
                or type(credit_budget) is not int or not 1 <= credit_budget <= 100):
            raise PermissionError("Missing trusted LAB policy")
        self.path, self.registry, self.pin = path, registry, manifest_digest
        self.authorize, self.adapter, self.budget = authorize, adapter, credit_budget
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS research44_policy (
                slot INTEGER PRIMARY KEY CHECK(slot=1), manifest TEXT NOT NULL,
                budget INTEGER NOT NULL)""")
            db.execute("INSERT OR IGNORE INTO research44_policy VALUES (1,?,?)",
                       (self.pin, self.budget))
            self._check_policy(db)
            db.execute("""CREATE TABLE IF NOT EXISTS research44_jobs (
                task TEXT PRIMARY KEY, request_hash TEXT NOT NULL,
                state TEXT NOT NULL, reserved INTEGER NOT NULL,
                receipt TEXT, result TEXT)""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def _check_policy(self, db):
        if (self.registry.digest != self.pin or db.execute(
                "SELECT manifest,budget FROM research44_policy WHERE slot=1").fetchone()
                != (self.pin, self.budget)):
            raise PermissionError("Journal policy changed")

    def execute(self, session, request):
        if (type(request) is not dict or set(request) !=
                {"task", "actor", "executor", "source", "operation", "credit_limit"}):
            raise ValueError("Invalid request")
        for name in ("task", "actor", "executor"):
            if not isinstance(request[name], str) or not IDENT.fullmatch(request[name]):
                raise ValueError("Invalid identifier")
        if (request["source"] != SOURCE or request["operation"] != "public_scrape"
                or type(request["credit_limit"]) is not int or request["credit_limit"] != 1):
            raise PermissionError("Unsupported source, operation or credit limit")
        entry = self.registry.get(request["actor"])
        if (entry.status != "BOUND" or entry.runtime_binding != request["executor"]
                or CAPABILITY not in entry.capabilities):
            raise PermissionError("Executor not bound to capability")
        if self.authorize(session, request=dict(request), manifest_digest=self.pin) is not True:
            raise PermissionError("Session not authorized")
        request_hash = digest(request)
        task = request["task"]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_policy(db)
            previous = db.execute("SELECT request_hash,state,receipt FROM research44_jobs WHERE task=?",
                                  (task,)).fetchone()
            if previous:
                if previous[0] != request_hash:
                    raise ValueError("Conflicting task identifier")
                if previous[1] != "complete":
                    raise RuntimeError("Uncertain prior execution; reconciliation required")
                return json.loads(previous[2])
            used = db.execute("SELECT COALESCE(SUM(reserved),0) FROM research44_jobs").fetchone()[0]
            if used + 1 > self.budget:
                raise PermissionError("LAB credit reservation exhausted")
            db.execute("INSERT INTO research44_jobs VALUES (?,?,?,1,NULL,NULL)",
                       (task, request_hash, "reserved"))

        # Do not hold a DB lock during external network I/O. A crash leaves a
        # durable reservation. Never reissue an uncertain metered operation.
        try:
            response = self.adapter(SOURCE)
            data = response["data"]
            meta = data["metadata"]
            markdown = data["markdown"]
            if (response.get("success") is not True or meta.get("statusCode") != 200
                    or meta.get("sourceURL") != SOURCE or not isinstance(markdown, str)
                    or not markdown.strip() or len(markdown.encode("utf-8")) > MAX_RESPONSE):
                raise ValueError("Unexpected provider result")
            credits = meta.get("creditsUsed")
            if type(credits) is not int or credits != 1:
                raise ValueError("Provider credit use unknown or outside reservation")
            provider_id = meta.get("scrapeId")
            if not isinstance(provider_id, str) or not IDENT.fullmatch(provider_id):
                raise ValueError("Missing provider receipt ID")
            result = {"source": SOURCE, "markdown": markdown}
            receipt = {"task": task, "actor": request["actor"], "executor": request["executor"],
                       "source": SOURCE, "request_sha256": request_hash, "result_sha256": digest(result),
                       "provider_id": provider_id, "credits": credits, "recorded_at": stamp(),
                       "status": "complete"}
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                self._check_policy(db)
                cur = db.execute("""UPDATE research44_jobs SET state='complete',receipt=?,result=?
                                    WHERE task=? AND state='reserved'""",
                                 (canonical(receipt), canonical(result), task))
                if cur.rowcount != 1:
                    raise RuntimeError("Reservation conflict")
            return receipt
        except Exception:
            # Error details may contain credentials or raw data; don't expose them.
            # Leave reservation intact for authorized manual reconciliation.
            raise RuntimeError("Provider outcome uncertain; reconciliation required") from None
