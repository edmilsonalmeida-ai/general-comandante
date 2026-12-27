"""E26 pilot balance-only GET. No inference, purchases, ledger or credential output."""
import ctypes
from ctypes import wintypes
import decimal
import ssl
from pathlib import Path
import urllib.request
import json
import ntpath
import os
import re
import stat
import sys

WORKFLOW_REF = "edmilsonalmeida-ai/general-comandante/.github/workflows/general26-deepseek-pilot-credit-readonly-lab.yml@refs/heads/main"
FIXED = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
    GITHUB_REPOSITORY="edmilsonalmeida-ai/general-comandante",
    GITHUB_REPOSITORY_ID="1389293938", GITHUB_REPOSITORY_OWNER="edmilsonalmeida-ai",
    GITHUB_ACTOR="edmilsonalmeida-ai", GITHUB_ACTOR_ID="334182461",
    GITHUB_TRIGGERING_ACTOR="edmilsonalmeida-ai",
    GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
    GITHUB_WORKFLOW_REF=WORKFLOW_REF, RUNNER_OS="Windows",
    RUNNER_NAME="GENERAL-LAB-WINDOWS")
BASE = dict(inference_calls=0,purchase_calls=0,key_exported=False,currency="USD",
            paid_usd=0,identity_attributed=False,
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


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protected_key(path, expected):
    # Verify the opened file identity BEFORE reading any protected bytes.
    with path.open("rb") as f:
        s = os.fstat(f.fileno())
        require((s.st_dev,s.st_ino)==(expected[2],expected[3]) and s.st_nlink==1
                and stat.S_ISREG(s.st_mode), "FILE_ID_CHANGED")
        born=s.st_birthtime_ns if sys.version_info[:2]>=(3,12) else s.st_ctime_ns
        require((s.st_mode,s.st_file_attributes,born,s.st_mtime_ns)==
                (expected[0],expected[1],expected[4],expected[5]),"FILE_ID_CHANGED")
        buf = f.read(4097)
    require(0<len(buf)<=4096, "credencial_local_indisponivel")
    raw = ctypes.create_string_buffer(buf)
    source, output = Blob(len(buf), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte))), Blob()
    api = ctypes.WinDLL('crypt32',winmode=0x800).CryptUnprotectData
    api.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    api.restype = wintypes.BOOL
    try:
        require(api(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)),
                "credencial_nao_disponivel_nesta_conta_windows")
        require(bool(output.data) and 0<output.size<=1024,"formato_da_credencial_nao_validado")
        key = ctypes.string_at(output.data, output.size).decode("ascii").strip()
    finally:
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            fn = ctypes.WinDLL('kernel32',winmode=0x800).LocalFree
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = ctypes.c_void_p
            fn(output.data)
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{8,180}", key):
        raise Stop("formato_da_credencial_nao_validado")
    return key


THRESHOLD = decimal.Decimal("0.315773")
URL = "https://api.deepseek.com/user/balance"
LIMIT = 32768
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def unique(items):
    out={}
    for k,v in items:
        if k in out: raise Stop("INVALID_JSON")
        out[k]=v
    return out

def classify(raw):
    require(type(raw) is bytes and 0<len(raw)<=LIMIT,"RESPONSE_SIZE")
    d=json.loads(raw, object_pairs_hook=unique,
                 parse_constant=lambda _: (_ for _ in ()).throw(Stop("INVALID_JSON")))
    require(type(d) is dict and type(d.get("is_available")) is bool,"INVALID_CONTRACT")
    balances=d.get("balance_infos")
    require(type(balances) is list and 1<=len(balances)<=10,"INVALID_CONTRACT")
    usd=[]
    for row in balances:
        require(type(row) is dict and type(row.get("currency")) is str,"INVALID_CONTRACT")
        if row["currency"]=="USD": usd.append(row)
    require(len(usd)==1,"USD_NOT_UNIQUE")
    value=usd[0].get("total_balance")
    require(type(value) is str and 1<=len(value)<=32 and value.isascii()
        and value.count(".")<=1 and all(p.isdecimal() for p in value.split(".")),"INVALID_BALANCE")
    amount=decimal.Decimal(value)
    return d["is_available"] and amount>=THRESHOLD

def direct_get(key):
    require(not any(os.environ.get(v) for v in ("SSL_CERT_FILE","SSL_CERT_DIR","SSLKEYLOGFILE")),"TLS_REFUSED")
    context=ssl.create_default_context()
    require(context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED,"TLS_REFUSED")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),
        NoRedirect(),urllib.request.HTTPSHandler(context=context))
    request=urllib.request.Request(URL,method="GET",
        headers={"Authorization":"Bearer "+key,"Accept":"application/json"})
    with opener.open(request,timeout=15) as response:
        require(response.status==200 and response.geturl()==URL,"HTTP_REFUSED")
        require(response.headers.get_content_type()=="application/json","CONTENT_TYPE")
        return response.read(LIMIT+1)

def probe(env, platform, version, lstat, native_profile, unlock, transport):
    attempted=0
    try:
        require(platform=="win32" and (3,11)<=version<(4,0),"NATIVE_WINDOWS_REQUIRED")
        require(all(env.get(k)==v for k,v in FIXED.items()) and env.get("RUNNER_DEBUG")!="1",
                "CONTEXT_REFUSED")
        run=env.get("GITHUB_RUN_ID","")
        sha=env.get("GITHUB_SHA","")
        require(type(run) is str and re.fullmatch("[1-9][0-9]{0,19}",run)
                and type(sha) is str and re.fullmatch("[a-f0-9]{40}",sha)
                and env.get("GITHUB_WORKFLOW_SHA")==sha,"RUN_REFUSED")
        paths=components(env)
        native=native_profile()
        require(type(native) is tuple and len(native)==2 and all(type(v) is str for v in native)
                and tuple(ntpath.normcase(v) for v in native)==
                tuple(ntpath.normcase(env[k]) for k in ("USERPROFILE","LOCALAPPDATA")),
                "NATIVE_PROFILE_MISMATCH")
        before=metadata(paths,lstat,version)
        require(before==metadata(paths,lstat,version),"METADATA_CHANGED")
        key=unlock(Path(paths[-1]),before[-1])
        try:
            require(type(key) is str and re.fullmatch(r"sk-[A-Za-z0-9_-]{8,180}",key),"CREDENTIAL_REFUSED")
            require(before==metadata(paths,lstat,version),"METADATA_CHANGED")
            attempted=1
            raw=transport(key)
        finally:
            del key
        sufficient=classify(raw)
        return dict(BASE,status="E26_PILOT_CREDIT_VERIFIED",balance_request_attempted=attempted,balance_request_verified=True,
                    sufficient_usd_0315773=sufficient,source_sha=sha,run_id=run)
    except Stop as exc:
        allowed={"NATIVE_WINDOWS_REQUIRED","CONTEXT_REFUSED","RUN_REFUSED","PATH_INVALID",
                 "PROFILE_MISMATCH","NATIVE_PROFILE_UNAVAILABLE","NATIVE_PROFILE_MISMATCH",
                 "REPARSE_REFUSED","TYPE_REFUSED","HARDLINK_REFUSED","TIME_INVALID",
                 "FILE_ID_UNAVAILABLE","VOLUME_OR_ALIAS_REFUSED","METADATA_CHANGED","FILE_ID_CHANGED",
                 "CREDENTIAL_REFUSED","TLS_REFUSED","HTTP_REFUSED","CONTENT_TYPE",
                 "RESPONSE_SIZE","INVALID_JSON","INVALID_CONTRACT","USD_NOT_UNIQUE",
                 "INVALID_BALANCE","credencial_local_indisponivel",
                 "credencial_nao_disponivel_nesta_conta_windows","formato_da_credencial_nao_validado"}
        code=str(exc)
        return dict(BASE,status="E26_PILOT_CREDIT_STOP",reason=code if code in allowed else "UNVERIFIED",
                    balance_request_attempted=attempted,balance_request_verified=False,sufficient_usd_0315773=False)
    except Exception:
        return dict(BASE,status="E26_PILOT_CREDIT_STOP",reason="UNVERIFIED",
                    balance_request_attempted=attempted,balance_request_verified=False,sufficient_usd_0315773=False)

if __name__=="__main__":
    if sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site:
        result=probe(os.environ,sys.platform,sys.version_info[:2],os.lstat,known_current_profile,
                     protected_key,direct_get)
    else:
        result=dict(BASE,status="E26_PILOT_CREDIT_STOP",reason="INTERPRETER_REFUSED",
                    balance_request_attempted=0,balance_request_verified=False,sufficient_usd_0315773=False)
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    raise SystemExit(0 if result["status"]=="E26_PILOT_CREDIT_VERIFIED" and result["sufficient_usd_0315773"] else 2)
