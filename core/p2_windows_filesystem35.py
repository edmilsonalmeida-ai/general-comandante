"""Read-only native Windows filesystem evidence, GENERAL LAB inactive candidate.

No creation (including CREATE_NEW), SQLite open, ACL changes, credentials,
file writes or network. Stock sqlite3 may create sidecars and write sensitive
pages before an external check of actual new-object ACL: this probe cannot
authorize journal creation. Run only through separately approved preflight.
"""
from contextlib import contextmanager
import re
import sys
from core import p2_windows_acl35 as acl

ID = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
TARGETS = acl.TARGETS
DIR = 0x10
REPARSE = 0x400

FS_REASONS=frozenset((
    "FS_GENERIC","FS_PLATFORM","FS_NATIVE_API","FS_THREAD_TOKEN","FS_TOKEN_QUERY",
    "FS_TOKEN_USER","FS_TOKEN_DEFAULT_DACL","FS_TOKEN_ACE_SCHEMA",
    "FS_TOKEN_DENY","FS_TOKEN_UNTRUSTED_ALLOW","FS_TOKEN_CURRENT_RIGHTS",
    "FS_PATH","FS_HANDLE_OPEN","FS_TARGET_EXISTS","FS_TARGET_ABSENCE_UNVERIFIED",
    "FS_FILE_METADATA","FS_FILE_ID","FS_HANDLE_ACL","FS_HANDLE_RECHECK",
    "FS_TOKEN_RECHECK","FS_READBACK_POLICY","FS_UNKNOWN"
))
# Re-use the ACL module fixed enum. Never derive a label from exception text.
REASONS=FS_REASONS|acl.REASONS
class FsStop(PermissionError):
    def __init__(self,reason):
        self.reason=reason if type(reason) is str and reason in REASONS else "FS_UNKNOWN"
        super().__init__("P2_WINDOWS_FS_STOP_READ_ONLY")
def diagnostic_reason(exc,default="FS_UNKNOWN"):
    if type(exc) is FsStop and type(exc.reason) is str and exc.reason in REASONS:
        return exc.reason
    if type(exc) is acl.AclStop:
        return acl.diagnostic_reason(exc)
    return default if type(default) is str and default in REASONS else "FS_UNKNOWN"
def require(ok,reason="FS_GENERIC"):
    if not ok:raise FsStop(reason)

def uint(v,bits):
    return type(v) is int and 0 <= v < 2**bits

def strict_file_aces(aces,current,*,default=False):
    require(type(aces) is list and 0 < len(aces) <= 256,'FS_TOKEN_ACE_SCHEMA')
    trusted={current,acl.SYSTEM,acl.ADMIN}; held=0
    for a in aces:
        require(type(a) is dict and a.keys()=={"kind","sid","mask","flags"},'FS_TOKEN_ACE_SCHEMA')
        sid=acl._sid(a["sid"]);kind=a["kind"];mask=a["mask"];flags=a["flags"]
        require(kind in ("allow","deny") and uint(mask,32) and uint(flags,8)
                and flags & ~acl.ACE_FLAGS == 0,'FS_TOKEN_ACE_SCHEMA')
        if default:require(flags==0,'FS_TOKEN_ACE_SCHEMA')
        rights=acl._expand_mask(mask)
        if kind=="deny":
            require(not rights & acl.FILE_REQUIRED,'FS_TOKEN_DENY')
        else:
            require(sid in trusted or mask==0,'FS_TOKEN_UNTRUSTED_ALLOW')
            if sid==current and not flags & acl.INHERIT_ONLY:held|=rights
    require(held & acl.FILE_REQUIRED == acl.FILE_REQUIRED,'FS_TOKEN_CURRENT_RIGHTS')

def verify_default_dacl(token):
    require(type(token) is dict and token.keys()=={"sid","thread_impersonating","dacl_present","aces"},'FS_TOKEN_QUERY')
    sid=acl._sid(token["sid"])
    require(sid.startswith("S-1-5-21-"),'FS_TOKEN_USER')
    require(token["thread_impersonating"] is False,'FS_THREAD_TOKEN')
    require(token["dacl_present"] is True,'FS_TOKEN_DEFAULT_DACL')
    strict_file_aces(token["aces"],sid,default=True)
    return sid

def metadata(row,*,directory,volume=None):
    require(type(row) is dict and row.keys()=={"attributes","volume","file_id","nlink","size"})
    require(uint(row["attributes"],32) and not row["attributes"] & REPARSE
            and bool(row["attributes"] & DIR) == directory
            and uint(row["volume"],64) and row["volume"]>0
            and (volume is None or row["volume"]==volume)
            and type(row["file_id"]) is str and ID.fullmatch(row["file_id"])
            and row["file_id"]!="0"*32 and uint(row["nlink"],32)
            and row["nlink"]>0 and uint(row["size"],64))
    if not directory:require(row["nlink"]==1)
    return (row["volume"],row["file_id"])

def verify_empty_file_observation(current,obs,volume):
    """Fixture-compatible check of an existing empty target, not creation."""
    acl._sid(current)
    require(type(obs) is dict and obs.keys()=={"name","metadata","owner","dacl_present","aces"}
            and obs["name"]==acl.JOURNAL
            and acl._sid(obs["owner"]) in {current,acl.SYSTEM,acl.ADMIN}
            and obs["dacl_present"] is True)
    metadata(obs["metadata"],directory=False,volume=volume)
    require(obs["metadata"]["size"]==0)
    strict_file_aces(obs["aces"],current)
    return {"status":"EMPTY_FILE_OBSERVATION_MATCH_NOT_AUTHORIZATION",
            "payload_allowed":False,"sidecars_verified":False,"creation_proven":False}

def verify_preflight_observation(doc):
    """Pure validation of private native rows, not caller-supplied authority."""
    require(type(doc) is dict and doc.keys()=={"token","directories","rechecked_directories","targets"})
    current=verify_default_dacl(doc["token"])
    count=verify_path_observation(current,{k:doc[k] for k in ("directories","rechecked_directories","targets")})
    return {"status":"P2_WINDOWS_FS_READBACK_ONLY","directory_count":count,
            "targets_absent":True,"token_default_dacl_matches_policy":True,
            "native_execution_proven":False,"create_new_proven":False,
            "actual_new_file_acl_verified":False,"sidecar_acl_proven":False,
            "journal_write_authorized":False,"writes":0}

def verify_path_observation(current,doc):
    """Shared path predicates only; never creation or token-default authority."""
    acl._sid(current)
    require(type(doc) is dict and doc.keys()=={"directories","rechecked_directories","targets"},"FS_READBACK_POLICY")
    dirs=doc["directories"];again=doc["rechecked_directories"]
    require(type(dirs) is list and type(again) is list and 2<=len(dirs)<=32 and len(again)==len(dirs))
    require(all(type(row) is dict and row.keys()=={"path","metadata","owner","dacl_present","aces"} for row in dirs))
    leaf=acl.strict_path(dirs[-1]["path"])
    require(leaf.name.casefold()=="general")
    wanted=list(reversed(leaf.parents))+[leaf]
    require(len(wanted)==len(dirs))
    identifiers=[];volume=None
    for i,(row,path) in enumerate(zip(dirs,wanted)):
        require(acl._samepath(row["path"],path))
        m=row["metadata"]; ident=metadata(m,directory=True,volume=volume)
        if volume is None:volume=ident[0]
        identifiers.append(ident)
        acl._acl({"path":row["path"],"attributes":m["attributes"],"owner":row["owner"],
                  "dacl_present":row["dacl_present"],"aces":row["aces"]},
                 {current,acl.SYSTEM,acl.ADMIN},current,i==len(dirs)-1)
    require(len(set(identifiers))==len(dirs))
    # Canonical comparison refuses bool/int substitutions. Re-opened names
    # with matching IDs/ACL reduce but do not eliminate TOCTOU.
    import json
    def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
    require(canon(again)==canon(dirs))
    require(type(doc["targets"]) is dict and doc["targets"].keys()==set(TARGETS)
            and all(x=="ABSENT_FILE_NOT_FOUND" for x in doc["targets"].values()))
    return len(dirs)

class Win32:
    """No writes: only OPEN_EXISTING metadata handles and native access reads."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.c=ctypes; self.w=w;p=ctypes.c_void_p;pp=ctypes.POINTER(p)
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        a=ctypes.WinDLL("advapi32",use_last_error=True)
        def bind(lib,n,args,res):
            f=getattr(lib,n);f.argtypes=args;f.restype=res;return f
        self.close=bind(k,"CloseHandle",(w.HANDLE,),w.BOOL)
        self.free=bind(k,"LocalFree",(p,),p)
        self.process=bind(k,"GetCurrentProcess",(),w.HANDLE)
        self.thread=bind(k,"GetCurrentThread",(),w.HANDLE)
        self.process_token=bind(a,"OpenProcessToken",(w.HANDLE,w.DWORD,ctypes.POINTER(w.HANDLE)),w.BOOL)
        self.thread_token=bind(a,"OpenThreadToken",(w.HANDLE,w.DWORD,w.BOOL,ctypes.POINTER(w.HANDLE)),w.BOOL)
        self.info=bind(a,"GetTokenInformation",(w.HANDLE,ctypes.c_int,p,w.DWORD,ctypes.POINTER(w.DWORD)),w.BOOL)
        self.open=bind(k,"CreateFileW",(w.LPCWSTR,w.DWORD,w.DWORD,p,w.DWORD,w.DWORD,w.HANDLE),w.HANDLE)
        self.sec=bind(a,"GetSecurityInfo",(w.HANDLE,ctypes.c_int,w.DWORD,pp,pp,pp,pp,pp),w.DWORD)
        self.sid_text=bind(a,"ConvertSidToStringSidW",(p,ctypes.POINTER(w.LPWSTR)),w.BOOL)
        self.sid_valid=bind(a,"IsValidSid",(p,),w.BOOL)
        self.sid_length=bind(a,"GetLengthSid",(p,),w.DWORD)
        class AclSize(ctypes.Structure):
            _fields_=[("count",w.DWORD),("used",w.DWORD),("free",w.DWORD)]
        class Header(ctypes.Structure):
            _fields_=[("kind",ctypes.c_ubyte),("flags",ctypes.c_ubyte),("size",ctypes.c_ushort)]
        class Info(ctypes.Structure):
            _fields_=[("attributes",w.DWORD),("created",w.FILETIME),("accessed",w.FILETIME),
                      ("written",w.FILETIME),("serial32",w.DWORD),("high",w.DWORD),
                      ("low",w.DWORD),("links",w.DWORD),("index_high",w.DWORD),("index_low",w.DWORD)]
        class FileIdInfo(ctypes.Structure):
            _fields_=[("serial",ctypes.c_ulonglong),("file_id",ctypes.c_ubyte*16)]
        self.AclSize=AclSize; self.Header=Header;self.Info=Info;self.FileIdInfo=FileIdInfo
        self.acl_info=bind(a,"GetAclInformation",(p,p,w.DWORD,ctypes.c_int),w.BOOL)
        self.ace=bind(a,"GetAce",(p,w.DWORD,pp),w.BOOL)
        self.handle_info=bind(k,"GetFileInformationByHandle",(w.HANDLE,ctypes.POINTER(Info)),w.BOOL)
        self.ex_info=bind(k,"GetFileInformationByHandleEx",(w.HANDLE,ctypes.c_int,p,w.DWORD),w.BOOL)
        self.invalid=p(-1).value

    def no_impersonation(self):
        t=self.w.HANDLE()
        if self.thread_token(self.thread(),0x0008,True,self.c.byref(t)):
            if t:self.close(t)
            require(False,'FS_THREAD_TOKEN')
        require(self.c.get_last_error()==1008,'FS_THREAD_TOKEN')  # ERROR_NO_TOKEN only

    def sid(self,ptr):
        c=self.c;out=self.w.LPWSTR()
        try:
            require(bool(ptr) and self.sid_valid(ptr) and self.sid_text(ptr,c.byref(out)))
            return acl._sid(out.value)
        finally:
            if out:self.free(c.cast(out,c.c_void_p))

    def parse_aces(self,ptr):
        c=self.c;info=self.AclSize()
        require(bool(ptr) and self.acl_info(ptr,c.byref(info),c.sizeof(info),2))
        require(0<info.count<=256 and 8<=info.used<=65535)
        start=ptr.value if isinstance(ptr,c.c_void_p) else ptr
        require(type(start) is int and start>0)
        out=[]
        for idx in range(info.count):
            a=c.c_void_p()
            require(self.ace(ptr,idx,c.byref(a)) and bool(a)
                    and start+8<=a.value and a.value+c.sizeof(self.Header)<=start+info.used)
            h=self.Header.from_address(a.value)
            require(h.kind in (0,1) and 16<=h.size<=65535 and a.value+h.size<=start+info.used)
            addr=a.value+8
            # Explicit bounds before native SID accessors.
            rev=c.c_ubyte.from_address(addr).value
            count=c.c_ubyte.from_address(addr+1).value
            slen=8+4*count
            require(rev==1 and count<=15 and 8+slen==h.size
                    and self.sid_valid(addr) and self.sid_length(addr)==slen)
            out.append({"kind":"allow" if h.kind==0 else "deny","flags":int(h.flags),
                        "mask":c.c_uint32.from_address(a.value+4).value,"sid":self.sid(addr)})
        return out

    def token(self):
        c=self.c;w=self.w; self.no_impersonation();t=w.HANDLE()
        try:
            require(self.process_token(self.process(),0x0008,c.byref(t)),'FS_TOKEN_QUERY')
            def buffer(kind):
                size=w.DWORD()
                require(not self.info(t,kind,None,0,c.byref(size)) and 0<size.value<=65536,'FS_TOKEN_QUERY')
                raw=c.create_string_buffer(size.value)
                require(self.info(t,kind,raw,size,c.byref(size)),'FS_TOKEN_QUERY')
                return raw,size.value
            # TokenUser=1, TokenDefaultDacl=6. Both buffers remain alive.
            u,un=buffer(1);d,dn=buffer(6)
            psid=c.cast(u,c.POINTER(c.c_void_p)).contents
            pdacl=c.cast(d,c.POINTER(c.c_void_p)).contents
            require(bool(psid),'FS_TOKEN_USER');require(bool(pdacl),'FS_TOKEN_DEFAULT_DACL')
            require(c.addressof(d)<=pdacl.value<=c.addressof(d)+dn-8,'FS_TOKEN_DEFAULT_DACL')
            size=c.c_ushort.from_address(pdacl.value+2).value
            require(8<=size<=dn and pdacl.value+size<=c.addressof(d)+dn,'FS_TOKEN_DEFAULT_DACL')
            require(c.addressof(u)<=psid.value<=c.addressof(u)+un-8,'FS_TOKEN_USER')
            count=c.c_ubyte.from_address(psid.value+1).value
            require(count<=15 and psid.value+8+4*count<=c.addressof(u)+un and self.sid_valid(psid),'FS_TOKEN_USER')
            return {"sid":self.sid(psid),"thread_impersonating":False,
                    "dacl_present":True,"aces":self.parse_aces(pdacl)}
        finally:
            if t:self.close(t)

    @contextmanager
    def handle(self,path,*,absent_ok=False):
        c=self.c
        # OPEN_EXISTING=3 only; READ_CONTROL | FILE_READ_ATTRIBUTES;
        # OPEN_REPARSE_POINT|BACKUP_SEMANTICS. Read-only, not a rename fence.
        h=self.open(str(path),0x20000|0x80,7,None,3,0x00200000|0x02000000,None)
        if h==self.invalid or h is None:
            if absent_ok and c.get_last_error()==2:yield None;return
            require(False,'FS_TARGET_ABSENCE_UNVERIFIED' if absent_ok else 'FS_HANDLE_OPEN')
        try:yield h
        finally:require(bool(self.close(h)))

    def metadata(self,h):
        c=self.c;m=self.Info();fid=self.FileIdInfo()
        require(self.handle_info(h,c.byref(m)),'FS_FILE_METADATA')
        require(self.ex_info(h,18,c.byref(fid),c.sizeof(fid)),'FS_FILE_ID') # FileIdInfo
        return {"attributes":m.attributes,"volume":fid.serial,"file_id":bytes(fid.file_id).hex(),
                "nlink":m.links,"size":(m.high<<32)|m.low}

    def security(self,h):
        c=self.c;p=c.c_void_p
        owner=p();group=p();dacl=p();sd=p()
        try:
            # SE_FILE_OBJECT=1; OWNER|GROUP|DACL_SECURITY_INFORMATION=7.
            require(self.sec(h,1,7,c.byref(owner),c.byref(group),c.byref(dacl),None,c.byref(sd))==0
                    and bool(sd) and bool(owner) and bool(group) and bool(dacl),'FS_HANDLE_ACL')
            return {"owner":self.sid(owner),"dacl_present":True,"aces":self.parse_aces(dacl)}
        finally:
            if sd:self.free(sd)

    def directory(self,path):
        with self.handle(path) as h:
            meta=self.metadata(h);metadata(meta,directory=True)
            return {"path":str(path),"metadata":meta,**self.security(h)}

def native_filesystem_preflight():
    """Explicitly read-only. No actual native execution in offline tests."""
    import os
    stage="FS_PLATFORM"
    try:
        require(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode,stage)
        stage="FS_PATH"
        local=acl.strict_path(os.environ.get("LOCALAPPDATA"));leaf=local/"GENERAL"
        stage="FS_NATIVE_API"
        native=Win32()
        stage="FS_TOKEN_QUERY"
        first_token=native.token();verify_default_dacl(first_token)
        stage="ACL_EFFECTIVE_ACCESS"
        verified=acl.native_preflight()
        require(verified["effective_directory_access_verified"] is True
                and verified["creation_proven"] is False,stage)
        wanted=list(reversed(leaf.parents))+[leaf]
        stage="FS_HANDLE_OPEN"
        dirs=[native.directory(p) for p in wanted]
        stage="FS_TARGET_ABSENCE_UNVERIFIED"
        out={}
        for name in TARGETS:
            with native.handle(leaf/name,absent_ok=True) as h:
                require(h is None,"FS_TARGET_EXISTS");out[name]="ABSENT_FILE_NOT_FOUND"
        stage="FS_HANDLE_RECHECK"
        again=[native.directory(p) for p in wanted]
        stage="FS_TOKEN_RECHECK"
        require(first_token==native.token()
                and str(local).casefold()==str(acl.strict_path(os.environ.get("LOCALAPPDATA"))).casefold(),stage)
        stage="FS_READBACK_POLICY"
        result=verify_preflight_observation({"token":first_token,"directories":dirs,
                                              "rechecked_directories":again,"targets":out})
        result["native_execution_proven"]=True
        return result
    except Exception as exc:
        reason=diagnostic_reason(exc,stage)
        if reason in ("FS_GENERIC","ACL_GENERIC"):reason=stage
        raise FsStop(reason) from None

if __name__=="__main__":
    import json
    try:print(json.dumps(native_filesystem_preflight(),sort_keys=True))
    except BaseException as exc:sys.exit("P2_WINDOWS_FS_STOP_READ_ONLY reason="+diagnostic_reason(exc))
