"""Durable autonomous public-GET result journal for trusted GENERAL LAB hosts.

Not a client API or a new grant. The existing signed ColonyTools broker and
registry authorize each invocation. A single host-owned SQLite journal shared
by that host's workers is required; this is not distributed consensus.
Task and expected actor come from an independently trusted host assignment,
never from the signed agent request alone.
Pending entries are never re-dispatched automatically, including a process
dying before publishing its result. A human/host reconciles uncertainty.
"""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import re
from core.colony_fontes44 import ColonyTools, reservation, TASK
from core.colony_postgres_broker import Broker, canonical
from general_executor.tools_registry44 import TOOLS
PUBLIC_GET = frozenset(("ibge_municipality_get","sidra_population_2022_get"))
MAX_RESULT = 1024 * 1024

class AutonomyRefused(RuntimeError):
    pass

def _require(ok, reason):
    if not ok:
        raise AutonomyRefused(reason)

def _digest(value):
    return sha256(canonical(value)).hexdigest()

class PublicResultJournal:
    def __init__(self, path):
        self.path = str(path)
        _require(self.path not in ("",":memory:"),"persistent_private_journal_required")
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS fontes44_autonomy_result_v1(
              task TEXT PRIMARY KEY, actor TEXT NOT NULL, generation INTEGER NOT NULL,
              operation TEXT NOT NULL, request_sha TEXT NOT NULL, input_sha TEXT NOT NULL,
              state TEXT NOT NULL CHECK(state IN ('PENDING','COMPLETE')),
              envelope BLOB, envelope_sha TEXT,
              CHECK((state='PENDING' AND envelope IS NULL AND envelope_sha IS NULL)
                    OR (state='COMPLETE' AND envelope IS NOT NULL AND envelope_sha IS NOT NULL))
            )""")
    def _connect(self):
        db = sqlite3.connect(self.path,timeout=5)
        db.execute("PRAGMA synchronous=FULL")
        return db
    def _claim(self, task, prepared, name, input_sha):
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            existing=db.execute("SELECT state FROM fontes44_autonomy_result_v1 WHERE task=?",(task,)).fetchone()
            _require(existing is None,"task_already_reserved_no_redispatch")
            db.execute("INSERT INTO fontes44_autonomy_result_v1 VALUES (?,?,?,?,?,?,'PENDING',NULL,NULL)",
                       (task,prepared["actor"],prepared["generation"],name,prepared["request_sha256"],input_sha))
    @staticmethod
    def _verify_envelope(task, actor, generation, name, request_sha, envelope):
        _require(type(envelope) is dict and set(envelope)=={"admission","operation","result","output_sha256","scope"},"result_shape")
        _require(envelope["operation"]==name and envelope["scope"]=="LAB_admission_only" and envelope["output_sha256"]==_digest(envelope["result"]),"result_hash_or_scope")
        result=envelope["result"]
        _require(type(result) is dict and type(result.get("ok")) is bool,"tool_result_shape")
        if result["ok"]:
            _require(set(result)=={"ok","result"} and type(result["result"]) is dict,"tool_result_shape")
        else:
            _require(set(result)=={"ok","error"} and type(result["error"]) is str and re.fullmatch(r"[a-z0-9_]{1,100}",result["error"]) is not None,"tool_result_shape")
        receipt=envelope["admission"]
        try:
            Broker._check_receipt(receipt,actor,generation)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            raise AutonomyRefused("admission_shape") from None
        _require(type(receipt) is dict and receipt.get("agent_id")==actor and receipt.get("generation")==generation and receipt.get("subject")=="fontes44."+task and receipt.get("request_sha256")==request_sha and receipt.get("action")=="put_memory" and receipt.get("repeated") is False,"admission_mismatch")
    def _settle(self, task, prepared, name, input_sha, envelope):
        self._verify_envelope(task,prepared["actor"],prepared["generation"],name,prepared["request_sha256"],envelope)
        raw=canonical(envelope)
        _require(type(raw) is bytes and 0<len(raw)<=MAX_RESULT,"result_size")
        digest=_digest([task,prepared['actor'],prepared['generation'],name,prepared['request_sha256'],input_sha,envelope])
        with closing(self._connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            count=db.execute("""UPDATE fontes44_autonomy_result_v1 SET state='COMPLETE',envelope=?,envelope_sha=?
              WHERE task=? AND actor=? AND generation=? AND operation=? AND request_sha=? AND input_sha=? AND state='PENDING'""",
              (raw,digest,task,prepared["actor"],prepared["generation"],name,prepared["request_sha256"],input_sha)).rowcount
            _require(count==1,"settlement_conflict")
        return digest
    def recover_for_host(self, task):
        """Host-only verified receipt metadata. Does not provide content to an agent."""
        _require(type(task) is str and TASK.fullmatch(task),"invalid_task")
        with closing(self._connect()) as db:
            row=db.execute("""SELECT actor,generation,operation,request_sha,input_sha,state,length(envelope),envelope,envelope_sha
              FROM fontes44_autonomy_result_v1 WHERE task=? AND (envelope IS NULL OR length(envelope)<=?)""",(task,MAX_RESULT)).fetchone()
        _require(row is not None,"unknown_or_oversize_task")
        actor,generation,name,request_sha,input_sha,state,length,raw,digest=row
        _require(state=="COMPLETE","pending_no_redispatch")
        _require(type(raw) is bytes and 0<length==len(raw)<=MAX_RESULT,"journal_integrity")
        try:
            envelope=json.loads(raw)
        except (ValueError,UnicodeError,RecursionError):
            raise AutonomyRefused("journal_integrity") from None
        _require(canonical(envelope)==raw and _digest([task,actor,generation,name,request_sha,input_sha,envelope])==digest,"journal_encoding_or_integrity")
        self._verify_envelope(task,actor,generation,name,request_sha,envelope)
        return {"task":task,"actor":actor,"generation":generation,"operation":name,"request_sha256":request_sha,
                "input_sha256":input_sha,"output_sha256":envelope["output_sha256"],"host_record_sha256":digest,
                "state":"COMPLETE","operation_succeeded":envelope["result"]["ok"],"host_recovery_verified":True,"agent_delivery_verified":False,
                "learning_verified":False,"provider_model_calls":0}

class DurablePublicTools:
    def __init__(self, host, journal):
        _require(type(host) is ColonyTools and type(journal) is PublicResultJournal,"trusted_host_required")
        self._host,self._journal=host,journal
    def run(self, signed, task, name, args, *, expected_actor):
        _require(type(name) is str and name in PUBLIC_GET and name in self._host._allowed,"public_get_only")
        _require(type(args) is dict and type(signed) is dict,"invalid_call")
        # Copy once; the existing broker is still the ultimate authority.
        frozen=json.loads(canonical(signed)); operands=json.loads(canonical(args))
        expected=reservation(task,name,operands)
        broker=self._host._broker
        _require(type(broker) is Broker and broker.seal==self._host._seal,"host_generation_changed")
        prepared=broker.prepare(frozen)
        _require(type(expected_actor) is str and prepared['actor']==expected_actor,"task_actor_mismatch")
        _require(prepared["action"]=="put_memory" and canonical(prepared["args"])==canonical(expected),"wrong_signed_scope")
        broker.registry.context("read",prepared["actor"],plugin="fontes44."+name)
        _require(TOOLS[name][0] in self._host._approved,"live_disabled")
        input_sha=_digest([task,name,operands])
        self._journal._claim(task,prepared,name,input_sha)
        # No retry; if anything fails, reservation remains pending.
        envelope=self._host.run(frozen,task,name,operands)
        self._journal._settle(task,prepared,name,input_sha,envelope)
        receipt=self._journal.recover_for_host(task)
        return {"result":envelope["result"],"receipt":receipt}
