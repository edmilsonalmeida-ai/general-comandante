"""Owner-approved, retained signed-client connection-only native proof; no SQL."""
import hashlib,json,os,pathlib,re,struct,subprocess,sys
from contextlib import contextmanager,ExitStack
from core import p2_windows_store35 as s
from core import p2_windows_filesystem35 as f
from core import p2_windows_acl35 as a
AREA='GENERAL-G4-SIGNED-CLIENT-18-7'
MANIFEST='02c7da04927d3a507d297665aecb65c5c22aa2f5aa2295eb77a6f314f7018672'
HOST_PIN='4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69'
STAGE='CONTEXT'
def require(x):
    if x is not True:raise ValueError

def signatures(dest,env):
    ps=pathlib.Path(env["SYSTEMROOT"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    script=r"""$ErrorActionPreference='Stop'
$files=@(Get-ChildItem -LiteralPath $env:G4_CLIENT_DIR -File)
if($files.Count -eq 0){exit 2}
foreach($f in $files){
 if($f.Extension -ine '.dll' -or ($f.Attributes -band [IO.FileAttributes]::ReparsePoint)){exit 2}
 $sig=Get-AuthenticodeSignature -LiteralPath $f.FullName
 if($sig.Status -ne 'Valid' -or !$sig.SignerCertificate -or $sig.SignerCertificate.Subject -notmatch '(^|,\s*)CN=EnterpriseDB Corporation(,|$)'){exit 3}
}
'G4_EDB_SIGNATURE_SET_VALID'
"""
    clean=dict(env,G4_CLIENT_DIR=str(dest))
    p=subprocess.run([str(ps),"-NoProfile","-NonInteractive","-Command",script],env=clean,cwd=dest,timeout=150,check=False,capture_output=True)
    require(p.returncode==0 and p.stderr==b"" and p.stdout.strip()==b"G4_EDB_SIGNATURE_SET_VALID")

@contextmanager
def reopen_client_root():
    api=s.Native(); token=api.token(); sid=s.owner(token); integrity=api.process_integrity()
    local=api.local(); leaf=local/AREA; refs=[]; volume=None
    with ExitStack() as stack:
        for path in [*reversed(local.parents),local]:
            opts={'root':path==pathlib.Path(local.anchor),'local':path==local}
            h=stack.enter_context(api.hold(path,'PATH'))
            row=s._directory(api,h,sid,volume,**opts); volume=row[0][0]; refs.append((path,row,opts))
        h=stack.enter_context(api.hold(leaf,'DIRECTORY_ACL'))
        row=s._directory(api,h,sid,volume,private=True); refs.append((leaf,row,{'private':True}))
        s.need(len({r[1][0] for r in refs})==len(refs),'DIRECTORY_CHANGE')
        s.need(a._effective_directory_access(leaf,sid) is True,'DIRECTORY_ACL')
        scope=s.Store(api,sid,leaf,refs,token,integrity)
        try:
            scope.check();yield scope;scope.check()
        finally:scope.active=False

def validate_inherited(row,sid,directory):
    require(type(row) is dict and row.keys()=={'owner','dacl_present','protected','aces'} and row['owner']==sid and row['dacl_present'] is True and row['protected'] is False and type(row['aces']) is list and len(row['aces'])==2)
    grants={sid:s.MODIFY,a.SYSTEM:a.FILE_ALL_ACCESS}
    for e in row['aces']:
        require(type(e) is dict and e.keys()=={'kind','sid','mask','flags'} and e['kind']=='allow' and e['sid'] in grants and type(e['mask']) is int and e['mask']==grants.pop(e['sid']) and type(e['flags']) is int and e['flags'] in ((s.INHERIT,s.INHERIT|s.INHERITED) if directory else (0,s.INHERITED)))
    require(not grants)

def checked_name(name):
    require(type(name) is str and 0<len(name)<=160 and re.fullmatch(r'[A-Za-z0-9_.+-]+',name) is not None and name not in ('.','..') and name==name.rstrip(' .') and re.fullmatch(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.].*)?',name,re.I) is None)

def tree_snapshot(scope):
    scope.check(); api=scope.api; refs={}; ids=set(); count=0
    def walk(directory,depth):
        nonlocal count
        require(depth<=64)
        names=os.listdir(directory);require(len(names)<=16000 and len({n.casefold() for n in names})==len(names))
        for n in sorted(names):
            checked_name(n);path=directory/n;count+=1;require(count<=16000)
            with api.hold(path,'PATH') as h:
                m=api.metadata(h); d=bool(m['attributes']&f.DIR)
                ident=f.metadata(m,directory=d,volume=scope.volume)
                require(ident not in ids);ids.add(ident)
                r=api.read_acl(h);api.object_integrity(h);validate_inherited(r,scope.sid,d)
                refs[path.relative_to(scope.directory).as_posix()]=(m,r)
                if d:walk(path,depth+1)
    walk(scope.directory,0);scope.check();return refs

def tree_digests(scope,snap):
    result={}
    for name,(m,_) in snap.items():
        if m['attributes']&f.DIR:continue
        h=hashlib.sha256();length=0
        with (scope.directory/name).open('rb') as inp:
            while True:
                b=inp.read(1024*1024)
                if not b:break
                length+=len(b);require(length<=m['size']);h.update(b)
        require(length==m['size'])
        result[name]=h.hexdigest()
    require(tree_snapshot(scope)==snap)
    return result

@contextmanager
def hold_client_dlls(scope,dlls):
    api=scope.api
    with ExitStack() as stack:
        handles=[]
        for p in sorted(dlls):
            # Only read sharing allowed, no delete/write while the probe runs.
            h=api.open(str(p),0x80000000|0x20080,1,None,3,0x00200080,None)
            require(h not in (None,api.invalid))
            stack.callback(api.close,h)
            meta=api.metadata(h);f.metadata(meta,directory=False,volume=scope.volume)
            validate_inherited(api.read_acl(h),scope.sid,False);api.object_integrity(h)
            handles.append((h,meta))
        yield
        require(all(api.metadata(h)==m for h,m in handles))

def enforce_predicates(reg_state,reg_type,status,length,flags):
    # Public, aggregate state only; never an App Control policy inventory.
    require(type(reg_state) is int and reg_state==1 and type(reg_type) is int and reg_type==4)
    require(type(status) is int and status==0 and type(length) is int and length==8)
    require(type(flags) is int and 0<=flags<2**32 and flags&0x04==0x04 and flags&0x9a==0)
    return (reg_state,flags)

def enforced_policy(env):
    # Registry read only; no writes, refresh, policy enumeration or elevation.
    import winreg,ctypes
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Control\CI\Policy",0,
                        winreg.KEY_QUERY_VALUE|winreg.KEY_WOW64_64KEY) as key:
        state,kind=winreg.QueryValueEx(key,"VerifiedAndReputablePolicyState")
    require(type(state) is int and state==1 and type(kind) is int and kind==winreg.REG_DWORD)
    # Microsoft NtQuerySystemInformation / SYSTEM_CODEINTEGRITY_INFORMATION.
    # 103 = SystemCodeIntegrityInformation. The 8-byte output is aggregate only.
    class SCI(ctypes.Structure):
        _fields_=[("Length",ctypes.c_uint32),("CodeIntegrityOptions",ctypes.c_uint32)]
    require(ctypes.sizeof(SCI)==8)
    ntdll=ctypes.WinDLL(str(pathlib.Path(env["SYSTEMROOT"])/"System32"/"ntdll.dll"))
    query=ntdll.NtQuerySystemInformation
    query.argtypes=(ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32,ctypes.POINTER(ctypes.c_uint32))
    query.restype=ctypes.c_int32
    row=SCI(8,0);length=ctypes.c_uint32(0)
    status=query(103,ctypes.byref(row),ctypes.sizeof(row),ctypes.byref(length))
    require(row.Length==8)
    return enforce_predicates(state,kind,status,length.value,row.CodeIntegrityOptions)

def manifest_digest(digests):
    require(type(digests) is dict and len(digests)==773 and all(type(k) is str and type(v) is str and re.fullmatch("[a-f0-9]{64}",v) for k,v in digests.items()))
    return hashlib.sha256(json.dumps(digests,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()

PROBE='import pathlib,sys,os,ctypes,ctypes.util,re,hashlib\nhost=os.environ.pop("PGHOST","");pw=os.environ.pop("PGPASSWORD","")\nassert re.fullmatch(r"[a-z0-9.-]+\\.neon\\.tech",host) and hashlib.sha256(host.encode("ascii")).hexdigest()=="4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69" and pw\nassert not any(k.upper().startswith(("PG","SSL_CERT_","OPENSSL_")) or k.upper()=="SSLKEYLOGFILE" for k in os.environ)\nfrom ctypes import wintypes\nkernel=ctypes.windll.kernel32\ndef loaded_modules():\n    kernel.GetCurrentProcess.restype=wintypes.HANDLE\n    kernel.K32EnumProcessModules.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.HMODULE),wintypes.DWORD,ctypes.POINTER(wintypes.DWORD))\n    kernel.K32EnumProcessModules.restype=wintypes.BOOL\n    fn=kernel.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD\n    handles=(wintypes.HMODULE*1024)();needed=wintypes.DWORD()\n    assert kernel.K32EnumProcessModules(kernel.GetCurrentProcess(),handles,ctypes.sizeof(handles),ctypes.byref(needed))\n    assert 0<needed.value<=ctypes.sizeof(handles) and needed.value%ctypes.sizeof(wintypes.HMODULE)==0\n    result=set()\n    for h in handles[:needed.value//ctypes.sizeof(wintypes.HMODULE)]:\n        b=ctypes.create_unicode_buffer(32768);n=fn(h,b,len(b));assert 0<n<len(b)\n        result.add(pathlib.Path(b.value).resolve(strict=True))\n    return result\nbaseline=loaded_modules()\nsite=pathlib.Path(os.environ["G4_SITE_DIR"]).resolve(strict=True)\nsys.path.insert(0,str(site))\nimport ssl\nclient=pathlib.Path(os.environ["G4_CLIENT_DIR"]).resolve(strict=True)\nhandle=os.add_dll_directory(str(client))\nassert pathlib.Path(ctypes.util.find_library("libpq.dll")).resolve(strict=True)==client/"libpq.dll"\nimport certifi,psycopg,typing_extensions,tzdata\nassert all(site in pathlib.Path(x.__file__).resolve(strict=True).parents for x in (psycopg,certifi,typing_extensions,tzdata))\nfrom psycopg.pq import _pq_ctypes\nlib=_pq_ctypes.pq\nfrom importlib.metadata import version\nassert version(\'psycopg\')==\'3.3.11\'\nassert version(\'typing-extensions\')==\'4.16.0\' and version(\'tzdata\')==\'2026.6\' and version(\'certifi\')==\'2026.10.23\'\nassert psycopg.pq.__impl__==\'python\' and psycopg.pq.version()>=170000\n# Inspect the actual loaded libpq via the Windows module handle.\nfrom ctypes import wintypes\nfn=ctypes.windll.kernel32.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD\nbuf=ctypes.create_unicode_buffer(32768);n=fn(lib._handle,buf,len(buf))\nassert 0<n<len(buf) and pathlib.Path(buf.value).resolve(strict=True)==client/\'libpq.dll\'\nassert psycopg.pq.version()==lib.PQlibVersion()\nassert psycopg.pq.version()==180007\nnew=loaded_modules()-baseline\nwin=pathlib.Path(os.environ["SYSTEMROOT"]).resolve(strict=True)\ntrusted=(win/"System32",win/"WinSxS",pathlib.Path(sys.base_prefix).resolve(strict=True))\nassert all(p.parent==client or any(q in p.parents for q in trusted) for p in new)\nassert client/"libpq.dll" in loaded_modules()\nca=pathlib.Path(certifi.where()).resolve(strict=True)\nassert site in ca.parents\nctx=ssl.create_default_context(cafile=str(ca))\nassert ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None\nos.environ["SSL_CERT_FILE"]=str(ca)\n# Exactly one application connection call. No execute/transaction/lease.\nconn=psycopg.connect(host=host,port=5432,dbname="general_lab",user="general35_host",password=pw,\n    sslmode="verify-full",sslrootcert="system",channel_binding="require",gssencmode="disable",\n    prepare_threshold=None,connect_timeout=12,autocommit=True,\n    options="-c statement_timeout=15000 -c lock_timeout=5000 -c default_transaction_read_only=on",\n    application_name="GENERAL35-broker-lab")\ntry:\n    del pw\n    assert conn.pgconn.ssl_in_use and conn.info.host==host and conn.info.port==5432 and conn.info.dbname=="general_lab" and conn.info.user=="general35_host"\nfinally:\n    conn.close()\nprint("G4_SIGNED_CLIENT_TLS_MATCH_ONLY",flush=True)\n'

def context_ok(platform,version,pointer_size,isolated,dont_write_bytecode,no_site):
    return (platform=="win32" and version==(3,11) and pointer_size==8
            and type(isolated) is int and isolated==1
            and type(dont_write_bytecode) is int and dont_write_bytecode==1
            and type(no_site) is int and no_site==1)

def run():
    global STAGE
    require(context_ok(sys.platform,sys.version_info[:2],struct.calcsize("P"),sys.flags.isolated,sys.flags.dont_write_bytecode,sys.flags.no_site))
    require(os.environ.pop("G4_TLS_SCOPE",None)=="NATIVE_APPROVED_CONNECTION_ONLY")
    require(pathlib.Path(sys.executable).resolve(strict=True)==pathlib.Path(os.environ["LOCALAPPDATA"])/"Programs"/"Python"/"Python311"/"python.exe")
    host=os.environ.pop("PGHOST","");pw=os.environ.pop("PGPASSWORD","")
    require(type(host) is str and re.fullmatch(r"[a-z0-9.-]+\.neon\.tech",host) is not None and hashlib.sha256(host.encode("ascii")).hexdigest()==HOST_PIN and bool(pw))
    require(not any(k.upper().startswith(("PG","SSL_CERT_","OPENSSL_","PSYCOPG_")) or k.upper()=="SSLKEYLOGFILE" for k in os.environ))
    keep={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA","TEMP","TMP","USERNAME","COMPUTERNAME"}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env["PATH"]=str(pathlib.Path(env["SYSTEMROOT"])/"System32")
    STAGE="CI_STATE"
    policy=enforced_policy(env)
    STAGE="REOPEN_RETAINED"
    with reopen_client_root() as scope:
        root=scope.directory;client=root/"client";site=root/"site"
        snap=tree_snapshot(scope);digests=tree_digests(scope,snap)
        require(manifest_digest(digests)==MANIFEST)
        dlls=list(client.iterdir())
        require(len(dlls)==28 and len({p.name.casefold() for p in dlls})==28 and all(p.suffix.casefold()==".dll" for p in dlls) and (client/"libpq.dll").is_file())
        STAGE="DLL_SIGNATURES"
        signatures(client,env)
        with hold_client_dlls(scope,dlls):
            require(tree_snapshot(scope)==snap and tree_digests(scope,snap)==digests)
            STAGE="CONNECT_ONCE"
            child=dict(env,G4_CLIENT_DIR=str(client),G4_SITE_DIR=str(site),PSYCOPG_IMPL="python",
                       PATH=str(client)+os.pathsep+env["PATH"],PGHOST=host,PGPASSWORD=pw)
            del host,pw
            try:
                r=subprocess.run([sys.executable,"-I","-B","-S","-c",PROBE],env=child,cwd=root,timeout=60,
                                 check=False,capture_output=True,stdin=subprocess.DEVNULL)
            finally:
                child.pop("PGHOST",None);child.pop("PGPASSWORD",None)
            require(r.returncode==0 and not r.stderr and r.stdout in
                    (b"G4_SIGNED_CLIENT_TLS_MATCH_ONLY\n",b"G4_SIGNED_CLIENT_TLS_MATCH_ONLY\r\n"))
            STAGE="READBACK"
            require(tree_snapshot(scope)==snap and tree_digests(scope,snap)==digests)
            signatures(client,env)
            require(enforced_policy(env)==policy)
    return {"status":"G4_SIGNED_CLIENT_NEON_TLS_MATCH_ONLY","manifest_sha256":MANIFEST,"files_verified":773,
            "signed_dlls":28,"connection_calls":1,"tls_verified":True,"authentication_verified":True,
            "application_sql_queries":0,"lease_acquired":False,"agent_sessions_opened":0,"db_writes":0,
            "provider_calls":0,"paid_usd":0,"operator_venv_modified":False,"retained_area_modified":False,
            "policy_modified":False,"selected_ci_predicates_unchanged":True,"full_policy_inventory_verified":False,
            "operational_go":False}
if __name__=="__main__":
    try:out=run()
    except BaseException:
        print("G4_SIGNED_CLIENT_NEON_TLS_STOP "+STAGE,flush=True);sys.exit(1)
    print(json.dumps(out,sort_keys=True,separators=(",",":")),flush=True)
