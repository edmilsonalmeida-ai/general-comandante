"""E26 fixed-path metadata-only probe. No protected-file content access."""
import datetime as dt
import json
import ntpath
import os
import re
import stat
import sys

FIRST = dt.datetime(2026, 12, 9, 21, 1, 22, tzinfo=dt.timezone.utc)
BALANCE = dt.datetime(2026, 12, 19, 15, 31, 45, tzinfo=dt.timezone.utc)
WORKFLOW_REF = "edmilsonalmeida-ai/general-comandante/.github/workflows/general26-deepseek-metadata-readonly-lab.yml@refs/heads/main"
FIXED = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
    GITHUB_REPOSITORY="edmilsonalmeida-ai/general-comandante",
    GITHUB_REPOSITORY_ID="1389293938", GITHUB_REPOSITORY_OWNER="edmilsonalmeida-ai",
    GITHUB_ACTOR="edmilsonalmeida-ai", GITHUB_ACTOR_ID="334182461",
    GITHUB_TRIGGERING_ACTOR="edmilsonalmeida-ai",
    GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
    GITHUB_WORKFLOW_REF=WORKFLOW_REF, RUNNER_OS="Windows",
    RUNNER_NAME="GENERAL-LAB-WINDOWS")
BASE = dict(content_read=False, decrypted=False, key_copied=False,
            provider_calls=0, paid_usd=0, identity_attributed=False,
            billing_reconciled=False, operational_go=False)
class Stop(Exception):
    pass

def require(ok, reason):
    if not ok:
        raise Stop(reason)

def known_current_profile():
    """Read native current-user Known Folder paths only; no token or vault values."""
    import ctypes
    from ctypes import wintypes
    import uuid
    # System DLL search only. No user-supplied library or folder ID.
    shell=ctypes.WinDLL("shell32",winmode=0x800)
    ole=ctypes.WinDLL("ole32",winmode=0x800)
    GUID=ctypes.c_ubyte*16
    get=shell.SHGetKnownFolderPath
    get.argtypes=[ctypes.POINTER(GUID),wintypes.DWORD,wintypes.HANDLE,ctypes.POINTER(ctypes.c_void_p)]
    get.restype=ctypes.c_long
    free=ole.CoTaskMemFree
    free.argtypes=[ctypes.c_void_p]
    free.restype=None
    result=[]
    for pin in ("5E6C858F-0E22-4760-9AFE-EA3317B67173","F1B32785-6FBA-4FCF-9D55-7B8E7F157091"):
        guid=GUID.from_buffer_copy(uuid.UUID(pin).bytes_le)
        ptr=ctypes.c_void_p()
        try:
            rc=get(ctypes.byref(guid),0,None,ctypes.byref(ptr))
            require(rc==0 and bool(ptr.value),"NATIVE_PROFILE_UNAVAILABLE")
            value=ctypes.wstring_at(ptr.value)
            require(type(value) is str and 0<len(value)<=1024,"NATIVE_PROFILE_UNAVAILABLE")
            result.append(value)
        finally:
            if ptr.value:free(ptr)
    return tuple(result)

def components(env):
    profile, local = env.get("USERPROFILE", ""), env.get("LOCALAPPDATA", "")
    for p in (profile, local):
        drive, tail = ntpath.splitdrive(p)
        require(ntpath.normcase(drive)=="c:" and tail.startswith("\\")
                and not p.startswith("\\\\") and "/" not in p
                and ntpath.normpath(p)==p and ":" not in tail
                and all(v and v not in (".","..") and not v.endswith((".", " "))
                        for v in tail[1:].split("\\")), "PATH_INVALID")
    require(ntpath.normcase(local)==ntpath.normcase(
            ntpath.join(profile,"AppData","Local")), "PROFILE_MISMATCH")
    # No path input or discovery besides the existing verified Windows profile.
    target=ntpath.join(local,"GENERAL","deepseek_key.dpapi")
    drive, tail=ntpath.splitdrive(target)
    items=[drive+"\\"]
    for part in tail[1:].split("\\"):
        items.append(ntpath.join(items[-1],part))
    return items

def metadata(paths, lstat, version):
    rows=[]
    for i,p in enumerate(paths):
        s=lstat(p)
        require(type(s.st_file_attributes) is int and
                not (s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                and not stat.S_ISLNK(s.st_mode), "REPARSE_REFUSED")
        require(stat.S_ISREG(s.st_mode) if i==len(paths)-1
                else stat.S_ISDIR(s.st_mode), "TYPE_REFUSED")
        require(i<len(paths)-1 or s.st_nlink==1,"HARDLINK_REFUSED")
        born=s.st_birthtime_ns if version >= (3,12) else s.st_ctime_ns
        modified=s.st_mtime_ns
        require(type(born) is int and type(modified) is int and born>0 and modified>0,
                "TIME_INVALID")
        require(type(s.st_ino) is int and s.st_ino>0 and
                type(s.st_dev) is int and s.st_dev>0,"FILE_ID_UNAVAILABLE")
        # Metadata only; no stat size/content/hash/key, IDs never emitted.
        rows.append((s.st_mode,s.st_file_attributes,s.st_dev,s.st_ino,born,modified))
    require(len({r[2] for r in rows})==1 and len({r[3] for r in rows})==len(rows),
            "VOLUME_OR_ALIAS_REFUSED")
    return rows

EPOCH=dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)
def epoch_ns(value):
    delta=value-EPOCH
    return ((delta.days*86400+delta.seconds)*1_000_000+delta.microseconds)*1000

def utc(ns):
    seconds,subsecond=divmod(ns,1_000_000_000)
    stamp=EPOCH+dt.timedelta(seconds=seconds)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S")+f".{subsecond:09d}Z"


def probe(env, platform, version, lstat, native_profile):
    try:
        require(platform=="win32" and (3,11)<=version<(4,0),"NATIVE_WINDOWS_REQUIRED")
        require(all(env.get(k)==v for k,v in FIXED.items()) and env.get("RUNNER_DEBUG")!="1",
                "CONTEXT_REFUSED")
        run=env.get("GITHUB_RUN_ID","")
        sha=env.get("GITHUB_SHA","")
        require(type(run) is str and re.fullmatch("[1-9][0-9]{0,19}",run)
                and type(sha) is str and re.fullmatch("[a-f0-9]{40}",sha)
                and env.get("GITHUB_WORKFLOW_SHA")==sha, "RUN_REFUSED")
        paths=components(env)
        native=native_profile()
        require(type(native) is tuple and len(native)==2 and all(type(v) is str for v in native)
                and tuple(ntpath.normcase(v) for v in native)==
                tuple(ntpath.normcase(env[k]) for k in ("USERPROFILE","LOCALAPPDATA")),
                "NATIVE_PROFILE_MISMATCH")
        before=metadata(paths,lstat,version)
        after=metadata(paths,lstat,version)
        require(before==after,"METADATA_CHANGED")
        born,modified=after[-1][-2:]
        return dict(BASE,status="E26_METADATA_ONLY",
            source_sha=sha,run_id=run,
            native_profile_matched=True,creation_utc=utc(born),
            modified_utc=utc(modified),
            creation_by_first_known=born<=epoch_ns(FIRST),modified_by_first_known=modified<=epoch_ns(FIRST),
            creation_by_balance_verified=born<=epoch_ns(BALANCE),modified_by_balance_verified=modified<=epoch_ns(BALANCE))
    except Stop as exc:
        return dict(BASE,status="E26_METADATA_STOP",reason=str(exc))
    except (OSError,AttributeError,TypeError,ValueError,OverflowError):
        return dict(BASE,status="E26_METADATA_STOP",reason="METADATA_UNAVAILABLE")

if __name__=="__main__":
    if sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site:
        result=probe(os.environ,sys.platform,sys.version_info[:2],os.lstat,known_current_profile)
    else:
        result=dict(BASE,status="E26_METADATA_STOP",reason="INTERPRETER_REFUSED")
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    raise SystemExit(0 if result["status"]=="E26_METADATA_ONLY" else 2)
