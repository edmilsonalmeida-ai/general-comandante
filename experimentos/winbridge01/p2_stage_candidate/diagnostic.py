"""Inactive fixed-stage producer evidence; no effect or authorization."""
from enum import Enum
import threading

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

def classify(raw):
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
