"""Independent read-only diagnosis; never an authorization to create a file.

Keep default-DACL refusal for implicit creation and old filesystem preflight.
An unsafe default does not prove the ACL on existing ancestors is unsafe.
A later *separately authorized* empty fixture needs a protected explicit DACL,
atomic CREATE_NEW/CreateDirectoryW, verified actual owner/DACL, native file IDs,
rename fencing, and checked mandatory integrity. Stock SQLite VFS sidecars
remain unproven. No CREATE_NEW or directory/database mutation here.
"""
import hashlib
import json
import os
import re
import sqlite3
import sys

from core import p2_windows_acl35 as acl
from core import p2_windows_filesystem35 as fs

VERSION=re.compile(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}",re.ASCII)
SOURCE_PREFIX=r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} "
SOURCE=re.compile(SOURCE_PREFIX+r"(?:[a-f0-9]{40}|[a-f0-9]{64})",re.ASCII)
# SQLite documents the final-four replacement for modified amalgamations.
# https://sqlite.org/releaselog/3_21_0.html
SOURCE_PATCHED=re.compile(SOURCE_PREFIX+r"(?:[a-f0-9]{36}|[a-f0-9]{60})alt[12]",re.ASCII)

def source_id_evidence(value):
    """Allowlist printable forms; unknown bounded strings are digest-only."""
    encoded=None
    if type(value) is str and 0<len(value)<=256:
        try:encoded=value.encode("utf-8")
        except UnicodeError:pass
    if encoded is None or not 0<len(encoded)<=1024:
        return {"sqlite_source_id":None,"sqlite_source_id_sha256":None,
                "sqlite_source_id_format":"REJECTED"}
    digest=hashlib.sha256(encoded).hexdigest()
    if SOURCE.fullmatch(value):kind="CANONICAL_SHAPE"
    elif SOURCE_PATCHED.fullmatch(value):kind="PATCHED_ALT4_SHAPE"
    else:kind="NONCANONICAL_HASH_ONLY"
    return {"sqlite_source_id":None if kind=="NONCANONICAL_HASH_ONLY" else value,
            "sqlite_source_id_sha256":digest,"sqlite_source_id_format":kind}

def sqlite_metadata():
    """Memory-only linked SQLite evidence, not proof of DLL/VFS origin."""
    conn=sqlite3.connect(":memory:")
    try:
        version,source=conn.execute("SELECT sqlite_version(), sqlite_source_id()").fetchone()
        fs.require(type(version) is str and VERSION.fullmatch(version)
                   and version==sqlite3.sqlite_version)
        opts=[x[0] for x in conn.execute("PRAGMA compile_options")]
        fs.require(len(opts)<=512 and all(type(x) is str and 0<len(x)<=256 for x in opts))
        databases=list(conn.execute("PRAGMA database_list"))
        fs.require(databases and all(type(x) is tuple and len(x)==3 and x[2]=="" for x in databases))
        digest=hashlib.sha256(json.dumps(sorted(opts),ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()
        return {"sqlite_version":version,**source_id_evidence(source),
                "sqlite_compile_options_sha256":digest,"sqlite_database_paths_empty":True,
                "sqlite_vfs":"UNVERIFIED_DEFAULT","vfs_measurement_proven":False,
                "sqlite_disk_opened":False}
    finally:
        conn.close()

def token_identity(token):
    fs.require(type(token) is dict and token.keys()=={"sid","thread_impersonating","dacl_present","aces"},"FS_TOKEN_QUERY")
    sid=acl._sid(token["sid"])
    fs.require(sid.startswith("S-1-5-21-"),"FS_TOKEN_USER")
    fs.require(token["thread_impersonating"] is False,"FS_THREAD_TOKEN")
    fs.require(token["dacl_present"] is True,"FS_TOKEN_DEFAULT_DACL")
    # Independently verify all ACE schemas even after first unsafe ALLOW.
    aces=token["aces"]
    fs.require(type(aces) is list and 0<len(aces)<=256,"FS_TOKEN_ACE_SCHEMA")
    for a in aces:
        fs.require(type(a) is dict and a.keys()=={"kind","sid","mask","flags"},"FS_TOKEN_ACE_SCHEMA")
        acl._sid(a["sid"])
        fs.require(a["kind"] in ("allow","deny") and fs.uint(a["mask"],32)
                   and type(a["flags"]) is int and a["flags"]==0,"FS_TOKEN_ACE_SCHEMA")
    return sid

def classify_default(token):
    """Only ordinary known default-DACL policy failures admit separate read-only inspection."""
    sid=token_identity(token)
    try:fs.verify_default_dacl(token)
    except fs.FsStop as exc:
        if exc.reason not in ("FS_TOKEN_UNTRUSTED_ALLOW","FS_TOKEN_DENY","FS_TOKEN_CURRENT_RIGHTS"):raise
        return sid,exc.reason,False
    return sid,"NONE",True

def result_base():
    return {"status":"P2_WINDOWS_EXPLICIT_PATH_DIAGNOSTIC_ONLY",
            "default_dacl_matches_policy":False,"default_dacl_reason":"FS_UNKNOWN",
            "path_observation_matches_policy":False,"path_reason":"NOT_OBSERVED",
            "directory_count":0,"targets_absent":False,
            "identity_observed":False,"diagnostic_native_completed":False,
            "old_preflight_pass":False,"native_execution_proven":False,
            "create_new_proven":False,"protected_new_folder_proven":False,
            "directory_creation_rights_proven":False,
            "sidecar_acl_proven":False,"journal_write_authorized":False,"writes":0}

def native_diagnostic():
    """No creation; preserves strict ancestor, volume, leaf and target gates."""
    fs.require(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode,"FS_PLATFORM")
    # Metadata is independent of the default-DACL and path gates.
    result={**result_base(),**sqlite_metadata()}
    stage="FS_TOKEN_QUERY"
    try:
        native=fs.Win32()
        first_token=native.token()
        current,reason,eligible=classify_default(first_token)
        result.update(identity_observed=True,default_dacl_reason=reason,
                      default_dacl_matches_policy=eligible)
    except Exception as exc:
        result["default_dacl_reason"]=fs.diagnostic_reason(exc,stage)
        result["diagnostic_native_completed"]=True
        return result
    try:
        stage="FS_PATH"
        local=acl.strict_path(os.environ.get("LOCALAPPDATA"));leaf=local/"GENERAL"
        stage="ACL_EFFECTIVE_ACCESS"
        checked=acl.native_preflight()
        fs.require(checked["effective_directory_access_verified"] is True
                   and checked["creation_proven"] is False,stage)
        wanted=list(reversed(leaf.parents))+[leaf]
        stage="FS_HANDLE_OPEN"
        dirs=[native.directory(p) for p in wanted]
        stage="FS_TARGET_ABSENCE_UNVERIFIED"
        targets={}
        for name in fs.TARGETS:
            with native.handle(leaf/name,absent_ok=True) as h:
                fs.require(h is None,"FS_TARGET_EXISTS")
                targets[name]="ABSENT_FILE_NOT_FOUND"
        stage="FS_HANDLE_RECHECK"
        again=[native.directory(p) for p in wanted]
        stage="FS_TOKEN_RECHECK"
        fs.require(first_token==native.token()
                and str(local).casefold()==str(acl.strict_path(os.environ.get("LOCALAPPDATA"))).casefold(),stage)
        stage="FS_READBACK_POLICY"
        count=fs.verify_path_observation(current,{"directories":dirs,"rechecked_directories":again,"targets":targets})
        result.update(path_observation_matches_policy=True,path_reason="NONE",
                      directory_count=count,targets_absent=True)
    except Exception as exc:
        code=fs.diagnostic_reason(exc,stage)
        result["path_reason"]=stage if code in ("FS_GENERIC","ACL_GENERIC") else code
    result["diagnostic_native_completed"]=True
    return result
