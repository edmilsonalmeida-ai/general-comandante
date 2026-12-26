"""Private Windows storage for GENERAL LAB P2.

Only new objects. No change to a token, existing DACL, account or installation.
Use a protected inheritable directory DACL and an explicit protected file
DACL. The only SQLite sidecar accepted is an inherited DELETE-mode journal.
Deployment tests contain synthetic data only. No local IDs in public output.
Trusted boundary excludes a hostile owner, Windows administrators and SYSTEM.
"""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from pathlib import Path
import os
import re
import sqlite3
import sys

from core import p2_windows_acl35 as acl
from core import p2_windows_filesystem35 as fs

AREA = "GENERAL-P2-35"
PROBE = "storage-proof-v1.sqlite"
JOURNAL = acl.JOURNAL
ADMISSION = "p2-admission-c1.sqlite"
MODIFY = 0x1301BF
INHERIT = 0x03
INHERITED = 0x10
PROTECTED = 0x1000
# TrustedInstaller is an OS owner, never a grantee on the new objects.
OS_OWNER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
STOPS = frozenset("""
PROOF_BINDING PLATFORM TOKEN INTEGRITY PROFILE NTFS PATH ANCESTOR_ROOT ANCESTOR_PARENT ANCESTOR_LOCAL
LEGACY_COLLISION EXISTING_DIRECTORY CREATE_DIRECTORY SECURITY_DESCRIPTOR
DIRECTORY_ACL DIRECTORY_CHANGE DIRECTORY_CONTENTS TARGET_PRESENT CREATE_FILE
FILE_ACL FILE_CHANGE SIDECAR_ACL
SQLITE_SETTINGS SQLITE_TRANSACTION SQLITE_REOPEN TOKEN_CHANGED NATIVE_ERROR
""".split())


class StoreStop(PermissionError):
    def __init__(self, code):
        self.code = code if type(code) is str and code in STOPS else "NATIVE_ERROR"
        super().__init__("P2_STORAGE_STOP " + self.code)


def need(value, code):
    if not value:
        raise StoreStop(code)


def reason(exc):
    if type(exc) is StoreStop and exc.code in STOPS:
        return exc.code
    return "NATIVE_ERROR"


@contextmanager
def stage(code):
    try:
        yield
    except StoreStop:
        raise
    except Exception:
        raise StoreStop(code) from None


def owner(token):
    # The source token is observed, never edited. It is not a descriptor for
    # this store. Neither primary object is created with default security.
    need(type(token) is dict and token.get("thread_impersonating") is False
         and token.get("dacl_present") is True and type(token.get("sid")) is str
         and re.fullmatch(r"S-1-5-21-(?:[0-9]{1,10}-){3}[0-9]{1,10}", token["sid"]),
         "TOKEN")
    return token["sid"]


def descriptor(sid, directory):
    need(type(sid) is str and re.fullmatch(r"S-1-5-21-(?:[0-9]{1,10}-){3}[0-9]{1,10}", sid),
         "TOKEN")
    flags = "OICI" if directory else ""
    return (f"O:{sid}D:PAI(A;{flags};0x{MODIFY:x};;;{sid})"
            f"(A;{flags};FA;;;SY)")


def verify_acl(row, sid, kind):
    """Exact canonical access sets. No inherited grants on explicit objects."""
    code = {"directory": "DIRECTORY_ACL", "database": "FILE_ACL",
            "rollback": "SIDECAR_ACL"}[kind]
    child = kind == "rollback"
    need(type(row) is dict and row.keys() == {"owner", "dacl_present", "protected", "aces"}
         and row["dacl_present"] is True and row["protected"] is (not child)
         and (row["owner"] == sid or (child and row["owner"] == acl.ADMIN))
         and type(row["aces"]) is list and len(row["aces"]) == 2, code)
    grants = {sid: MODIFY, acl.SYSTEM: acl.FILE_ALL_ACCESS}
    for entry in row["aces"]:
        need(type(entry) is dict and entry.keys() == {"kind", "sid", "mask", "flags"}
             and entry["kind"] == "allow" and type(entry["sid"]) is str
             and entry["sid"] in grants and type(entry["mask"]) is int
             and entry["mask"] == grants.pop(entry["sid"])
             and type(entry["flags"]) is int, code)
        # NTFS can propagate a non-auto-inherited DACL without setting ID.
        flags = (0, INHERITED) if child else ((INHERIT,) if kind == "directory" else (0,))
        need(entry["flags"] in flags, code)
    need(not grants, code)


def ancestor(row, sid, *, root=False, local=False):
    """Reject write/rename/control of any component. At system ancestors,
    create-only permission for unrelated subdirectories cannot replace the
    existing chain. The immediate parent must also prohibit such creation.
    """
    code = "ANCESTOR_LOCAL" if local else "ANCESTOR_ROOT" if root else "ANCESTOR_PARENT"
    trusted = {sid, acl.SYSTEM, acl.ADMIN}
    if not local:
        trusted.add(OS_OWNER)
    need(row["owner"] in trusted and row["dacl_present"] is True and row["aces"], code)
    permitted = acl.ANCESTOR_READ | (0 if local else 0x04)
    for a in row["aces"]:
        need(a["kind"] in ("allow", "deny") and fs.uint(a["flags"], 8)
             and not a["flags"] & ~acl.ACE_FLAGS and fs.uint(a["mask"], 32), code)
        if a["kind"] == "allow" and a["sid"] not in trusted and not a["flags"] & acl.INHERIT_ONLY:
            need(not a["mask"] & ~permitted, code)


def check_label(sid, mask):
    # Unlabeled objects have medium integrity. Explicit labels must enforce
    # NO_WRITE_UP and be at least medium. Never install or modify a label.
    need(type(sid) is str and re.fullmatch(r"S-1-16-[0-9]{4,5}", sid)
         and 8192 <= int(sid.split("-")[-1]) <= 16384
         and type(mask) is int and mask in (1, 3, 5, 7), "INTEGRITY")


class Native(fs.Win32):
    def __init__(self):
        super().__init__()
        c, w = self.c, self.w
        p = c.c_void_p
        kernel = c.WinDLL("kernel32", use_last_error=True)
        adv = c.WinDLL("advapi32", use_last_error=True)
        shell = c.WinDLL("shell32", use_last_error=True)

        class SecurityAttributes(c.Structure):
            _fields_ = [("length", w.DWORD), ("sd", p), ("inherit", w.BOOL)]

        self.sa = SecurityAttributes

        def bind(lib, name, args, result=w.BOOL):
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, result
            return fn

        self.convert = bind(adv, "ConvertStringSecurityDescriptorToSecurityDescriptorW",
                            (w.LPCWSTR, w.DWORD, c.POINTER(p), p))
        self.control = bind(adv, "GetSecurityDescriptorControl",
                            (p, c.POINTER(w.WORD), c.POINTER(w.DWORD)))
        self.mkdir = bind(kernel, "CreateDirectoryW", (w.LPCWSTR, c.POINTER(SecurityAttributes)))
        self.drive = bind(kernel, "GetDriveTypeW", (w.LPCWSTR,), w.UINT)
        self.volume = bind(kernel, "GetVolumeInformationW",
                           (w.LPCWSTR, w.LPWSTR, w.DWORD, p, p, p, w.LPWSTR, w.DWORD))
        self.known = bind(shell, "SHGetFolderPathW",
                          (w.HWND, c.c_int, w.HANDLE, w.DWORD, w.LPWSTR), c.c_long)

    def local(self):
        with stage("PROFILE"):
            name = self.c.create_unicode_buffer(260)
            need(self.known(None, 0x1c, None, 0, name) == 0, "PROFILE")
            path = acl.strict_path(name.value)
            need(acl._samepath(os.environ.get("LOCALAPPDATA"), path)
                 and acl._samepath(str(acl.strict_path(os.environ.get("USERPROFILE")) / "AppData" / "Local"), path)
                 and len(str(path / AREA / (JOURNAL + "-journal"))) < 248, "PROFILE")
        with stage("NTFS"):
            fmt = self.c.create_unicode_buffer(80)
            need(self.drive(path.anchor) == 3
                 and self.volume(path.anchor, None, 0, None, None, None, fmt, len(fmt))
                 and fmt.value == "NTFS"
                 and re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", acl._native_device(path.drive)),
                 "NTFS")
        return Path(path)

    @contextmanager
    def attributes(self, sid, directory):
        c = self.c
        sd = c.c_void_p()
        try:
            need(self.convert(descriptor(sid, directory), 1, c.byref(sd), None)
                 and sd, "SECURITY_DESCRIPTOR")
            value = self.sa(c.sizeof(self.sa), sd, False)
            yield c.byref(value)
        finally:
            if sd:
                self.free(sd)

    def process_integrity(self):
        c, w = self.c, self.w
        token = w.HANDLE()
        with stage("INTEGRITY"):
            self.no_impersonation()
            need(self.process_token(self.process(), 8, c.byref(token)), "INTEGRITY")
            try:
                # TokenIntegrityLevel=25, TokenMandatoryPolicy=27
                raw = c.create_string_buffer(4096)
                size, policy = w.DWORD(), w.DWORD()
                need(self.info(token, 25, raw, len(raw), c.byref(size))
                     and c.sizeof(c.c_void_p) < size.value <= len(raw), "INTEGRITY")
                ptr = c.cast(raw, c.POINTER(c.c_void_p)).contents.value
                need(ptr and c.addressof(raw) <= ptr <= c.addressof(raw) + size.value - 12
                     and c.c_ubyte.from_address(ptr + 1).value == 1, "INTEGRITY")
                name = self.sid(ptr)
                need(self.info(token, 27, c.byref(policy), c.sizeof(policy), c.byref(size))
                     and size.value == 4 and policy.value in (1, 3), "INTEGRITY")
                check_label(name, policy.value)
                return name, policy.value
            finally:
                self.close(token)

    def object_integrity(self, h):
        c = self.c
        sacl, sd = c.c_void_p(), c.c_void_p()
        # LABEL_SECURITY_INFORMATION only. No audit entries or privileges.
        with stage("INTEGRITY"):
            try:
                need(self.sec(h, 1, 0x10, None, None, None, c.byref(sacl),
                              c.byref(sd)) == 0 and sd, "INTEGRITY")
                if not sacl:
                    return
                info = self.AclSize()
                need(self.acl_info(sacl, c.byref(info), c.sizeof(info), 2)
                     and info.count in (0, 1) and 8 <= info.used <= 65535, "INTEGRITY")
                if not info.count:
                    return
                ptr = c.c_void_p()
                need(self.ace(sacl, 0, c.byref(ptr)) and ptr
                     and sacl.value + 8 <= ptr.value <= sacl.value + info.used - 20, "INTEGRITY")
                head = self.Header.from_address(ptr.value)
                need(head.kind == 0x11 and head.size == 20 and not head.flags & acl.INHERIT_ONLY
                     and c.c_ubyte.from_address(ptr.value + 9).value == 1, "INTEGRITY")
                check_label(self.sid(ptr.value + 8), c.c_uint32.from_address(ptr.value + 4).value)
            finally:
                if sd:
                    self.free(sd)

    def read_acl(self, h):
        c, w = self.c, self.w
        owner_ptr, group, dacl, sd = (c.c_void_p() for _ in range(4))
        control, rev = w.WORD(), w.DWORD()
        try:
            need(self.sec(h, 1, 7, c.byref(owner_ptr), c.byref(group), c.byref(dacl),
                          None, c.byref(sd)) == 0 and sd and owner_ptr and dacl
                 and self.control(sd, c.byref(control), c.byref(rev))
                 and control.value & 4, "SECURITY_DESCRIPTOR")
            return {"owner": self.sid(owner_ptr), "dacl_present": True,
                    "protected": bool(control.value & PROTECTED), "aces": self.parse_aces(dacl)}
        finally:
            if sd:
                self.free(sd)

    @contextmanager
    def hold(self, path, code):
        # Metadata only. Omit FILE_SHARE_DELETE, open the reparse point itself.
        h = self.open(str(path), 0x20080, 3, None, 3, 0x02200000, None)
        need(h not in (None, self.invalid), code)
        try:
            yield h
        finally:
            need(self.close(h), code)

    def absent(self, path, code):
        with stage(code), self.handle(path, absent_ok=True) as h:
            need(h is None, code)

    def create_directory(self, path, sid):
        self.absent(path, "EXISTING_DIRECTORY")
        with self.attributes(sid, True) as sa:
            need(self.mkdir(str(path), sa), "CREATE_DIRECTORY")

    def create_database(self, path, sid, volume):
        with self.attributes(sid, False) as sa:
            # GENERIC_READ | GENERIC_WRITE, no sharing, CREATE_NEW, no reparse.
            h = self.open(str(path), 0xc0000000, 0, sa, 1, 0x00200080, None)
            need(h not in (None, self.invalid), "CREATE_FILE")
            try:
                meta = self.metadata(h)
                ident = fs.metadata(meta, directory=False, volume=volume)
                need(meta["size"] == 0, "CREATE_FILE")
                self.object_integrity(h)
                verify_acl(self.read_acl(h), sid, "database")
                return ident
            finally:
                need(self.close(h), "CREATE_FILE")


def _directory(api, h, sid, volume, *, root=False, local=False, private=False):
    code = "DIRECTORY_ACL" if private else "ANCESTOR_LOCAL" if local else "ANCESTOR_ROOT" if root else "ANCESTOR_PARENT"
    with stage(code):
        ident = fs.metadata(api.metadata(h), directory=True, volume=volume)
        row = api.read_acl(h)
        if private:
            api.object_integrity(h)
            verify_acl(row, sid, "directory")
        else:
            ancestor(row, sid, root=root, local=local)
        return ident, row


class Store:
    """Valid only while its ancestor handles and the directory lock are held."""
    def __init__(self, api, sid, directory, refs, token, integrity):
        self.api, self.sid, self.directory = api, sid, directory
        self.refs, self.token = refs, token
        self.volume = refs[-1][1][0][0]
        self.integrity = integrity
        self.retained = None
        self.active = True

    def check(self):
        need(self.active and self.api.token() == self.token, "TOKEN_CHANGED")
        need(self.api.process_integrity() == self.integrity, "INTEGRITY")
        need(self.api.local() == self.directory.parent, "PROFILE")
        for path, expected, options in self.refs:
            with self.api.hold(path, "DIRECTORY_CHANGE") as h:
                current = _directory(self.api, h, self.sid, self.volume, **options)
            need(current == expected, "DIRECTORY_CHANGE")

    def file(self, path, kind):
        code = "SIDECAR_ACL" if kind == "rollback" else "FILE_ACL"
        with stage(code), self.api.handle(path) as h:
            ident = fs.metadata(self.api.metadata(h), directory=False, volume=self.volume)
            self.api.object_integrity(h)
            verify_acl(self.api.read_acl(h), self.sid, kind)
            return ident

    def retained_names(self):
        if getattr(self, "retained", None) is None:
            return set()
        # A retained C receipt is never trusted by filename alone.
        expected_id, anchor, pin = self.retained
        need(self.file(self.directory / ADMISSION, "database") == expected_id
             and admission_pin(self, anchor, expected_id) == pin, "PROOF_BINDING")
        return {ADMISSION}

    def inventory(self, name, rollback):
        need(name in (JOURNAL, PROBE), "PATH")
        expected = {name} | Store.retained_names(self)
        if name == JOURNAL:
            expected.add(PROBE)
        if rollback:
            expected.add(name + "-journal")
        with stage("DIRECTORY_CONTENTS"):
            need(set(os.listdir(self.directory)) == expected, "DIRECTORY_CONTENTS")

    def allocate(self, name):
        need(name in (JOURNAL, PROBE), "PATH")
        self.check()
        with stage("DIRECTORY_CONTENTS"):
            need(set(os.listdir(self.directory)) == (({PROBE} | self.retained_names()) if name == JOURNAL else set()),
                 "DIRECTORY_CONTENTS")
        for suffix in ("", "-journal", "-wal", "-shm"):
            self.api.absent(self.directory / (name + suffix), "TARGET_PRESENT")
        path = self.directory / name
        ident = self.api.create_database(path, self.sid, self.volume)
        need(self.file(path, "database") == ident, "FILE_CHANGE")
        self.check()
        return ident

    def verify(self, name, expected=None, *, rollback=False):
        self.check()
        self.inventory(name, rollback)
        path = self.directory / name
        db = self.file(path, "database")
        identity = (db, tuple(ref[1][0] for ref in self.refs))
        need(expected is None or identity == expected, "FILE_CHANGE")
        if rollback:
            other = self.file(self.directory / (name + "-journal"), "rollback")
            need(db != other, "SIDECAR_ACL")
        return identity


@contextmanager
def storage(*, initialize=False):
    need(sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
         and type(initialize) is bool, "PLATFORM")
    with stage("TOKEN"):
        api = Native()
        token = api.token()
        sid = owner(token)
        integrity = api.process_integrity()
    local = api.local()
    leaf = local / AREA
    refs, volume = [], None
    with ExitStack() as stack:
        for path in list(reversed(local.parents)) + [local]:
            options = {"root": path == Path(local.anchor), "local": path == local}
            handle = stack.enter_context(api.hold(path, "PATH"))
            entry = _directory(api, handle, sid, volume, **options)
            volume = entry[0][0]
            refs.append((path, entry, options))
        # Refuse parallel legacy admission. Never inspect any journal contents.
        legacy = local / "GENERAL"
        with stage("LEGACY_COLLISION"), api.handle(legacy, absent_ok=True) as h:
            if h is not None:
                fs.metadata(api.metadata(h), directory=True, volume=volume)
                for name in acl.TARGETS:
                    api.absent(legacy / name, "LEGACY_COLLISION")
        if initialize:
            api.create_directory(leaf, sid)
        handle = stack.enter_context(api.hold(leaf, "DIRECTORY_ACL"))
        entry = _directory(api, handle, sid, volume, private=True)
        refs.append((leaf, entry, {"private": True}))
        need(len(set(r[1][0] for r in refs)) == len(refs), "DIRECTORY_CHANGE")
        with stage("DIRECTORY_ACL"):
            need(acl._effective_directory_access(leaf, sid) is True, "DIRECTORY_ACL")
        store = Store(api, sid, leaf, refs, token, integrity)
        try:
            store.check()
            yield store
            store.check()
        finally:
            store.active = False


def settings(conn, *, readonly):
    with stage("SQLITE_SETTINGS"):
        active = _BOUND.get()
        if active is not None:
            need(active.active and _runtime(conn) == active.runtime, "PROOF_BINDING")
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA temp_store=MEMORY")
        if not readonly:
            conn.execute("PRAGMA synchronous=FULL")
        need(conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
             and conn.execute("PRAGMA trusted_schema").fetchone() == (0,)
             and conn.execute("PRAGMA temp_store").fetchone() == (2,)
             and (readonly or conn.execute("PRAGMA synchronous").fetchone() == (2,)),
             "SQLITE_SETTINGS")


@contextmanager
def probe_connection(store, readonly):
    # Never create or recover by path. CREATE_NEW already succeeded by handle.
    uri = (store.directory / PROBE).as_uri() + ("?mode=ro" if readonly else "?mode=rw")
    db = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=2)
    try:
        settings(db, readonly=readonly)
        yield db
    finally:
        db.close()


def _runtime(conn):
    from hashlib import sha256
    import json
    version, source = conn.execute("SELECT sqlite_version(),sqlite_source_id()").fetchone()
    opts = sorted(x[0] for x in conn.execute("PRAGMA compile_options"))
    need(version == sqlite3.sqlite_version and 0 < len(opts) <= 512, "SQLITE_SETTINGS")
    return (version, sha256(source.encode("utf-8")).hexdigest(),
            sha256(json.dumps(opts, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest(),
            sys.version, sys.executable)


def _principal(run, commit):
    need(type(run) is str and re.fullmatch("[1-9][0-9]{0,19}", run)
         and type(commit) is str and re.fullmatch("[a-f0-9]{40}", commit), "PROOF_BINDING")


def _anchor(store, fid, runtime, run, commit, salt):
    """Only this digest is public. The random salt and native rows stay local."""
    from hashlib import sha256
    import json
    _principal(run, commit)
    need(type(salt) is bytes and len(salt) == 32, "PROOF_BINDING")
    obj = ["storage-proof-v1", run, commit, salt.hex(), runtime,
           store.sid, store.integrity, store.token, [ref[1] for ref in store.refs], fid]
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_marker(store, expected=None, *, anchor):
    with stage("SQLITE_REOPEN"):
        need(type(anchor) is str and re.fullmatch("[a-f0-9]{64}", anchor), "PROOF_BINDING")
        start = store.file(store.directory / PROBE, "database")
        need(expected is None or start == expected, "FILE_CHANGE")
        with probe_connection(store, True) as db:
            need(db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
                 and db.execute("SELECT type,name FROM sqlite_schema").fetchall() == [("table", "proof")],
                 "SQLITE_REOPEN")
            rows = db.execute("SELECT value,run,revision,salt FROM proof LIMIT 2").fetchall()
            need(len(rows) == 1 and rows[0][0] == 35, "SQLITE_REOPEN")
            runtime = _runtime(db)
            need(_anchor(store, start, runtime, *rows[0][1:]) == anchor, "PROOF_BINDING")
            store.runtime = runtime
        need(store.file(store.directory / PROBE, "database") == start, "FILE_CHANGE")


def initialize_probe(run, commit):
    """Single admission. Keep only a synthetic proof, never cycle data."""
    _principal(run, commit)
    salt = os.urandom(32)
    with storage(initialize=True) as store:
        db_id = store.allocate(PROBE)
        identity = store.verify(PROBE)
        need(identity[0] == db_id, "FILE_CHANGE")
        with stage("SQLITE_TRANSACTION"), probe_connection(store, False) as db:
            for sql, args in (("CREATE TABLE proof(value INTEGER, run TEXT, revision TEXT, salt BLOB)", ()),
                              ("INSERT INTO proof VALUES(35,?,?,?)", (run, commit, salt))):
                db.execute("BEGIN IMMEDIATE")
                db.execute(sql, args)
                store.verify(PROBE, identity, rollback=True)
                db.commit()
                store.verify(PROBE, identity)
            anchor = _anchor(store, db_id, _runtime(db), run, commit, salt)
        check_marker(store, db_id, anchor=anchor)
        store.verify(PROBE, identity)
    with storage() as reopened:
        reopened.verify(PROBE, identity)
        check_marker(reopened, db_id, anchor=anchor)
        reopened.verify(PROBE, identity)
    return anchor


def prepare_write(store, db, ident):
    """Acquire and verify this transaction's rollback file before admitting
    the private payload. A fixed header update starts SQLite journaling.
    """
    need(db.in_transaction and _runtime(db) == store.runtime, "PROOF_BINDING")
    db.execute("PRAGMA user_version=35")
    store.verify(JOURNAL, ident, rollback=True)


def admission_pin(store, anchor, fid):
    """Digest of the retained, ACL-verified host claim; never a grant."""
    import hashlib
    import json
    path = store.directory / ADMISSION
    with store.api.hold(path, "FILE_CHANGE") as h:
        meta = store.api.metadata(h)
        need(fs.metadata(meta, directory=False, volume=store.volume) == fid
             and 0 < meta["size"] <= 1048576, "FILE_CHANGE")
        with path.open("rb") as file:
            raw = file.read(1048577)
        need(len(raw) == meta["size"] and store.file(path, "database") == fid, "FILE_CHANGE")
    key = ["p2-c1", anchor, fid, hashlib.sha256(raw).hexdigest()]
    return hashlib.sha256(json.dumps(key, separators=(",", ":")).encode("ascii")).hexdigest()


# No ambient activation. Each caller must hold the protected scope on its own
# thread and must separately authenticate and hold the GEN2 exclusive lease.
_BOUND = ContextVar("p2_windows_private_store", default=None)


@contextmanager
def bound_area(anchor, *, admission=None):
    need(_BOUND.get() is None, "PATH")
    with storage() as store:
        if admission is not None:
            need(type(admission) is str and re.fullmatch("[a-f0-9]{64}", admission), "PROOF_BINDING")
            fid = store.file(store.directory / ADMISSION, "database")
            store.retained = (fid, anchor, admission)
        retained = store.retained_names()
        with stage("DIRECTORY_CONTENTS"):
            files = set(os.listdir(store.directory))
            need(files in ({PROBE} | retained, {PROBE, JOURNAL} | retained), "DIRECTORY_CONTENTS")
        check_marker(store, anchor=anchor)
        if JOURNAL in files:
            store.verify(JOURNAL)
        handle = _BOUND.set(store)
        try:
            yield store.directory / JOURNAL
        finally:
            _BOUND.reset(handle)


def bound_store(path):
    store = _BOUND.get()
    need(type(store) is Store and store.active
         and str(path) == str(store.directory / JOURNAL), "PATH")
    return store
