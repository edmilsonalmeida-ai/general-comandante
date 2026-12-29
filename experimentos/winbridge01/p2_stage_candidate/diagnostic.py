"""Inactive fixed-stage producer evidence; no effect or authorization."""
from enum import Enum
import threading
import sys

class Stage(str, Enum):
    BOOT = "BOOT"
    CONTEXT = "CONTEXT"
    KEY_SCOPE = "KEY_SCOPE"
    KEY_READ = "KEY_READ"
    CHECKPOINT = "CHECKPOINT"
    JOB_BIND = "JOB_BIND"
    PROOF = "PROOF"
    DRIVER = "DRIVER"
    TLS_CONNECT = "TLS_CONNECT"
    PERMIT_CALL = "PERMIT_CALL"
    COMMIT_PENDING = "COMMIT_PENDING"
    COMMIT_RETURNED = "COMMIT_RETURNED"
    LOGIN_READBACK = "LOGIN_READBACK"
    READY = "READY"

ORDER = tuple(Stage)
LIMIT = 1024

class StageStop(PermissionError):
    pass

def emit(stage, stream):
    if type(stage) is not Stage:
        raise StageStop("WORKER_STAGE_INVALID")
    stream.write((stage.value + "\n").encode("ascii"))
    stream.flush()

def stage_prefix(raw):
    # Exact prefix only; never return an exception string or arbitrary bytes.
    if type(raw) is not bytes or len(raw) > LIMIT:
        return "WORKER_PIPE_INVALID"
    if not raw:
        return "WORKER_BOOT_UNOBSERVED"
    for n in range(1, len(ORDER) + 1):
        expected = b"".join((s.value + "\n").encode("ascii") for s in ORDER[:n])
        if raw == expected or raw == expected.replace(b"\n", b"\r\n"):
            return "WORKER_" + ORDER[n-1].value
    return "WORKER_PIPE_INVALID"

class PrivatePipe:
    """Read a bounded child-only stdout pipe; no raw data is logged or returned."""
    def __init__(self, stream):
        self.stream = stream
        self.raw = None
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            self.raw = self.stream.read(LIMIT + 1)
        except Exception:
            self.raw = None

    def finish(self, seconds=5):
        self.reader.join(seconds)
        if self.reader.is_alive():
            return "WORKER_PIPE_UNCERTAIN"
        return classify(self.raw)

    def details(self,seconds=5):
        self.reader.join(seconds)
        if self.reader.is_alive():
            return 'WORKER_PIPE_UNCERTAIN','UNKNOWN','UNKNOWN'
        return parse_details(self.raw)

# Only these literal codes can cross the parent process boundary. Arbitrary
# exception text (even uppercase text matching an old regex) is discarded.
EARLY = frozenset(("CANDIDATE_INACTIVE", "PARENT_CONTEXT", "PARENT_POLICY",
                   "PARENT_CLIENT_ROOT", "PARENT_MANIFEST", "PARENT_SIGNATURES",
                   "PARENT_DLL_FENCE", "PARENT_PREFLIGHT"))
RECONCILE = frozenset(("PARENT_WORKER", "PARENT_SPAWN", "PARENT_WAIT",
    "PARENT_READY_CHECK", "PARENT_KILL", "PARENT_READBACK", "PARENT_POST_FENCE",
    "WORKER_PIPE_INVALID", "WORKER_PIPE_UNCERTAIN", "WORKER_BOOT_UNOBSERVED",
    "WORKER_STAGE_INVALID", "WORKER_READY_UNPROVEN")) | frozenset(
    "WORKER_" + stage.value for stage in ORDER)

def safe_stop(exc):
    if type(exc) in (StageStop, PermissionError) and len(exc.args) == 1 \
            and type(exc.args[0]) is str:
        value = exc.args[0]
        if value in EARLY:
            return value
        if value in RECONCILE:
            return value + "_RECONCILE"
    return "UNCLASSIFIED_RECONCILE"

# PostgreSQL SQLSTATE whitelist. Only actual psycopg.Error instances from an
# already-loaded module can give a DB classifier. No import/retry on failure.
SQLSTATES = frozenset(("28P01","08001","08003","08004","08006","08007",
                      "08P01","P0001","42501","57014","55P03","40001",
                      "23505","22023","25006","25001","XX000","UNKNOWN"))
ONCE = frozenset(("ONCE_PERMIT_DENIED","ONCE_PIN_DENIED","ONCE_SCOPE_DENIED","UNKNOWN"))

def database_fields(exc):
    try:
        mod=sys.modules.get("psycopg")
        cls=getattr(mod,"Error",None)
        if not isinstance(cls,type) or not isinstance(exc,cls):
            return "UNKNOWN","UNKNOWN"
        state=exc.sqlstate
        if type(state) is not str or state not in SQLSTATES:
            return "UNKNOWN","UNKNOWN"
        if state!="P0001":
            return state,"UNKNOWN"
        label=exc.diag.message_primary
        return state,label if type(label) is str and label in ONCE else "UNKNOWN"
    except BaseException:
        return "UNKNOWN","UNKNOWN"

def emit_failure(exc,stream):
    state,once=database_fields(exc)
    # Fixed fields only, and no message, detail, hint, path, DSN or exception type.
    stream.write(("DB:"+state+":"+once+"\n").encode("ascii"))
    stream.flush()

def parse_details(raw):
    if type(raw) is not bytes or len(raw)>LIMIT:
        return "WORKER_PIPE_INVALID","UNKNOWN","UNKNOWN"
    if b"DB:" not in raw:
        return stage_prefix(raw),"UNKNOWN","UNKNOWN"
    for state in SQLSTATES:
        for once in ONCE:
            if state!="P0001" and once!="UNKNOWN":
                continue
            marker=("DB:"+state+":"+once+"\n").encode("ascii")
            for suffix in (marker,marker.replace(b"\n",b"\r\n")):
                if raw.endswith(suffix):
                    stage=stage_prefix(raw[:-len(suffix)])
                    if stage in ("WORKER_PIPE_INVALID","WORKER_BOOT_UNOBSERVED","WORKER_READY"):
                        return "WORKER_PIPE_INVALID","UNKNOWN","UNKNOWN"
                    return stage,state,once
    return "WORKER_PIPE_INVALID","UNKNOWN","UNKNOWN"

def classify(raw):
    return parse_details(raw)[0]

def exit_code(value):
    # Windows exit/status/NTSTATUS values outside this bounded signed interval
    # are deliberately not emitted; bools and nonints never accepted.
    return str(value) if type(value) is int and -255<=value<=255 else "UNKNOWN"

EXIT_KINDS = frozenset(("EXITED","KILLED_TIMEOUT","KILLED_AFTER_FAILURE","UNKNOWN"))

class WorkerStop(StageStop):
    def __init__(self,code,exit_value,kind,details):
        super().__init__(code)
        self.exit_value=exit_value
        self.kind=kind
        self.details=details

def safe_report(exc):
    if type(exc) is not WorkerStop:
        return safe_stop(exc)
    code=exc.args[0] if len(exc.args)==1 and type(exc.args[0]) is str else None
    if code not in RECONCILE:
        code="UNCLASSIFIED"
    kind=exc.kind if type(exc.kind) is str and exc.kind in EXIT_KINDS else "UNKNOWN"
    state=once="UNKNOWN"
    detail=exc.details
    if type(detail) is tuple and len(detail)==3 and all(type(x) is str for x in detail):
        stage,s,o=detail
        if (stage in RECONCILE and s in SQLSTATES and o in ONCE
                and (s=="P0001" or o=="UNKNOWN")):
            state,once=s,o
    return (code+"_RECONCILE EXIT="+exit_code(exc.exit_value)+" EXIT_KIND="+kind+
            " SQLSTATE="+state+" ONCE="+once)
