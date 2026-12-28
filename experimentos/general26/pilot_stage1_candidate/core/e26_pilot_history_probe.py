"""Inactive E26 read-only HISTORY_CONFIG diagnosis. No key or provider."""
from contextlib import ExitStack
from pathlib import Path,PureWindowsPath
import ntpath,os,sys
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs
from pilot8_windows_store import parent_scope,AREA
from pilot8_authority import strict_json

FIELDS=("config_json","config_object","system_general","ledger_path_string",
        "ledger_absolute","ledger_parent","ledger_filename","ledger_within_profile",
        "ledger_safe_lexical","ledger_matches_runner_cache","ledger_metadata_verified","ledger_resolve_match",
        "config_stable","pilot_absent","pilot_present_needs_reconcile")
def report():
    return dict.fromkeys(FIELDS,False)
def require(x):
    if not x:raise PermissionError("READ_ONLY_UNVERIFIED")
def lexical(raw,profile,flags,runner_cache=None):
    try:
        cfg=strict_json(raw.decode("utf-8-sig"));flags["config_json"]=True
    except Exception:return None
    flags["config_object"]=type(cfg) is dict
    if not flags["config_object"]:return None
    flags["system_general"]=cfg.get("system")=="GENERAL"
    value=cfg.get("ledger_path");flags["ledger_path_string"]=type(value) is str
    if not flags["ledger_path_string"]:return None
    if not 0<len(value)<=1024:return None
    try:
        p=PureWindowsPath(value);profile=PureWindowsPath(profile)
        flags["ledger_absolute"]=p.is_absolute()
        flags["ledger_parent"]=p.parent.name.lower()=="general-completion-research"
        flags["ledger_filename"]=p.name.lower()=="ledger.jsonl"
        flags["ledger_within_profile"]=p.is_relative_to(profile)
        flags["ledger_safe_lexical"]=bool(p.drive.lower()==profile.drive.lower() and
            p.is_absolute() and not value.startswith("\\\\") and "/" not in value and
            ntpath.normpath(value)==value and
            all(v not in (".","..") and not v.endswith(("."," ")) and ":" not in v
                for v in p.parts[1:]))
        if type(runner_cache) is str and 0<len(runner_cache)<=1024:
            base=PureWindowsPath(runner_cache)
            if (base.is_absolute() and base.drive.lower()==profile.drive.lower()
                and not runner_cache.startswith("\\\\") and ntpath.normpath(runner_cache)==runner_cache):
                expected=base/"general-completion-research"/"ledger.jsonl"
                flags["ledger_matches_runner_cache"]=ntpath.normcase(ntpath.normpath(value))==ntpath.normcase(str(expected))
        if flags['system_general'] and all(flags[k] for k in FIELDS[4:9]):return p
    except Exception:return None
    return None
def diagnose(scope):
    flags=report();api=scope.api;local=scope.local;scope_failed=False
    def check_scope():
        nonlocal scope_failed
        require(not scope_failed)
        try:scope.check()
        except Exception:
            scope_failed=True
            raise
    try:
        check_scope()
        # Presence-only; do not inspect or open SQLite or list pilot contents.
        with api.handle(local/AREA,absent_ok=True) as h:
            flags["pilot_absent"]=h is None
            flags["pilot_present_needs_reconcile"]=h is not None
        with ExitStack() as stack:
            pins=[]
            def hold(path,directory):
                h=stack.enter_context(api.hold(path,"PATH"))
                ident=fs.metadata(api.metadata(h),directory=directory,volume=scope.volume)
                old.ancestor(api.read_acl(h),scope.sid,local=True)
                pins.append((path,directory,h,ident));return h,ident
            def recheck():
                nonlocal scope_failed
                try:
                    check_scope()
                    for p,d,h,ident in pins:
                        require(fs.metadata(api.metadata(h),directory=d,volume=scope.volume)==ident)
                        with api.hold(p,"PATH") as fresh:
                            require(fs.metadata(api.metadata(fresh),directory=d,volume=scope.volume)==ident)
                            old.ancestor(api.read_acl(fresh),scope.sid,local=True)
                except Exception:
                    scope_failed=True
                    raise
            root=local/"GENERAL";hold(root,True)
            cfg=root/"resources.json";h,ident=hold(cfg,False)
            def read():
                require(0<api.metadata(h)["size"]<=65536)
                before=os.lstat(cfg)
                with cfg.open("rb") as f:
                    opened=os.fstat(f.fileno())
                    require((before.st_dev,before.st_ino)==(opened.st_dev,opened.st_ino))
                    data=f.read(65537)
                require(0<len(data)<=65536)
                return data
            raw=read();profile=local.parent.parent
            candidate=lexical(raw,profile,flags,os.environ.get('RUNNER_TOOL_CACHE'))
            if candidate is not None:
                # Metadata only, never follow a reparse point or open ledger data.
                try:
                    target=Path(candidate)
                    for parent in reversed(target.parents):
                        if parent==profile or parent.is_relative_to(profile):hold(parent,True)
                    hold(target,False);recheck()
                    flags["ledger_metadata_verified"]=True
                    flags["ledger_resolve_match"]=target.resolve(strict=True)==target
                except Exception:pass
            recheck()
            flags["config_stable"]=raw==read();recheck()
    except Exception:
        # Never print path, exception, content, raw JSON or hashes.
        flags["config_stable"]=False
        flags["ledger_metadata_verified"]=False
        flags["ledger_resolve_match"]=False
    # Presence recheck is independent of config parsing/reading failure.
    try:
        check_scope()
        with api.handle(local/AREA,absent_ok=True) as h:
            flags["pilot_absent"]=flags["pilot_absent"] and h is None
            flags["pilot_present_needs_reconcile"]=flags["pilot_present_needs_reconcile"] or h is not None
        check_scope()
    except Exception:
        flags["pilot_absent"]=False
        flags["config_stable"]=False
        flags["ledger_metadata_verified"]=False
        flags["ledger_resolve_match"]=False
    if not flags["config_stable"]:
        flags["ledger_metadata_verified"]=False
        flags["ledger_resolve_match"]=False
    return flags

def run():
    flags=report()
    try:
        require(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
        with parent_scope() as scope:flags=diagnose(scope)
    except Exception:
        present=flags["pilot_present_needs_reconcile"]
        flags=report();flags["pilot_present_needs_reconcile"]=present
    return {"status":"PRESENT_NEEDS_RECONCILE" if flags["pilot_present_needs_reconcile"] else
            "READ_ONLY_PREDICATES" if flags["pilot_absent"] else "PRESENCE_UNVERIFIED",**flags,"writes":0,"provider_calls":0,
            "credential_accessed":False,"dispatch_authorized":False}
