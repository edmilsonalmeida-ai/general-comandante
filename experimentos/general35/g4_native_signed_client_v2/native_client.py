"""Native, owner-approved isolated signed EDB client. No DB or credentials."""
import hashlib,json,os,pathlib,re,ssl,stat,struct,subprocess,sys,tempfile,urllib.request,zipfile
PINS=(
("psycopg-3.3.11-py3-none-any.whl","fbb26d06a808607fd17bd53f2ea5af1f743b59ec798b3619d4fec29e6804f826","df7bcaeacddfe33dd05bf8d83b1ea575af3a1f79346f6a675f5f78d32eccc94e",229589),
("typing_extensions-4.16.0-py3-none-any.whl","49d3b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80","481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",45571),
("tzdata-2026.6-py2.py3-none-any.whl","0a669a06c2227fedfd4919f0eaaa8b94377d9730882a7e4f95823c9a331ab5e1","0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec",348210),
("certifi-2026.10.23-py3-none-any.whl","32d1a3652fe2c19134d0d15922177821d863cbd7e842d53a21bbe7e8e3a1b5ac","e9b54de76e530bb6cf0ccd036787103acb58fd42ba930ea8bf948ddbaa2f61d1",160000),
)
EDB_URL="https://get.enterprisedb.com/postgresql/postgresql-18.7-4-windows-x64-binaries.zip"
EDB_SHA="c9bf7cec5fc3943bd89a3212db22d23394b1b14fa021432395bd1cbd05e77347"
STAGE="CONTEXT"
def require(x):
    if x is not True:raise ValueError
class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):raise ValueError
def url(pin):
    name,b2,_,_=pin
    return "https://files.pythonhosted.org/packages/"+b2[:2]+"/"+b2[2:4]+"/"+b2[4:]+"/"+name
def verify(pin,data):
    return type(data) is bytes and 0<len(data)<=pin[3] and hashlib.sha256(data).hexdigest()==pin[2] and hashlib.blake2b(data,digest_size=32).hexdigest()==pin[1]
def acquire(pin,client,root):
    u=url(pin)
    with client.open(u,timeout=15) as r:
        require(r.status==200 and r.geturl()==u)
        b=r.read(pin[3]+1)
    require(verify(pin,b))
    p=root/pin[0]
    with p.open("xb") as f:f.write(b)
    return p
def download_archive(client,root):
    p=root/"edb-client-source.zip";h=hashlib.sha256();n=0
    with client.open(EDB_URL,timeout=45) as r,p.open("xb") as f:
        require(r.status==200 and r.geturl()==EDB_URL)
        while True:
            b=r.read(1024*1024)
            if not b:break
            n+=len(b);require(n<=768*1024*1024);h.update(b);f.write(b)
    require(n>0 and h.hexdigest()==EDB_SHA);return p
def bounded_directory(archive,expected_count):
    with archive.open("rb") as f:
        f.seek(0,2);size=f.tell();f.seek(max(0,size-65557));tail=f.read()
    marker=tail.rfind(b"PK\x05\x06")
    require(marker>=0 and len(tail)-marker>=22)
    classic=struct.unpack_from("<4s4H2LH",tail,marker)
    _,disk,cd_disk,entries_disk,count,central_size,central_offset,comment_len=classic
    require(disk==cd_disk==0 and entries_disk==count and marker+22+comment_len==len(tail))
    end=size-len(tail)+marker
    locator=marker>=20 and tail[marker-20:marker-16]==b"PK\x06\x07"
    sentinel=count==65535 or central_size==0xffffffff or central_offset==0xffffffff
    if locator:
        magic,loc_disk,loc_offset,loc_disks=struct.unpack_from("<4sLQL",tail,marker-20)
        require(magic==b"PK\x06\x07" and loc_disk==0 and loc_disks==1 and loc_offset+56<=size)
        with archive.open("rb") as f:
            f.seek(loc_offset);raw=f.read(56)
        require(len(raw)==56)
        magic,record_size,made,needed,disk,cd_disk,disk64,count64,size64,offset64=struct.unpack("<4sQ2H2L4Q",raw)
        require(magic==b"PK\x06\x06" and 44<=record_size<=4096 and disk==cd_disk==0 and disk64==count64)
        require(loc_offset+12+record_size==end-20)
        require((count==65535 or count==count64) and (central_size==0xffffffff or central_size==size64)
                and (central_offset==0xffffffff or central_offset==offset64))
        count,central_size,central_offset=count64,size64,offset64;end=loc_offset
    else:require(not sentinel)
    require(count==expected_count and count<=23000 and 0<central_size<=64*1024*1024)
    require(central_offset+central_size==end)
    return count

def extract_client(archive,root,expected_count):
    global STAGE
    STAGE="EDB_EXTRACT_DIRECTORY"
    count=bounded_directory(archive,expected_count)
    dest=root/"client";dest.mkdir();seen=set();total=0
    with zipfile.ZipFile(archive) as z:
        require(len(z.infolist())==count)
        for entry in z.infolist():
            n=entry.filename
            if re.fullmatch(r"pgsql/bin/[A-Za-z0-9_.-]+[.]dll",n,re.I) is None:continue
            name=n.split("/")[-1];fold=name.casefold()
            STAGE="EDB_EXTRACT_NAME"
            require(fold not in seen and name==name.rstrip(" .") and not re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.].*)?",name,re.I))
            STAGE="EDB_EXTRACT_TYPE"
            require(not stat.S_ISLNK((entry.external_attr>>16)&0xffff) and not entry.is_dir() and not entry.flag_bits&1 and entry.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED))
            STAGE="EDB_EXTRACT_SIZE"
            require(0<entry.file_size<=64*1024*1024)
            total+=entry.file_size;require(total<=512*1024*1024 and len(seen)<128)
            STAGE="EDB_EXTRACT_READ"
            with z.open(entry) as f,(dest/name).open("xb") as out:
                left=entry.file_size
                while left:
                    block=f.read(min(left,1024*1024));require(bool(block));out.write(block);left-=len(block)
                require(f.read(1)==b"")
            seen.add(fold)
    STAGE="EDB_EXTRACT_LIBPQ"
    require("libpq.dll" in seen and 0<len(seen)<=128)
    return dest,len(seen)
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
from contextlib import contextmanager,ExitStack
from core import p2_windows_store35 as s
from core import p2_windows_filesystem35 as f
from core import p2_windows_acl35 as a
AREA='GENERAL-G4-SIGNED-CLIENT-18-7'
@contextmanager
def fresh_client_root():
    api=s.Native(); token=api.token(); sid=s.owner(token); integrity=api.process_integrity()
    local=api.local(); leaf=local/AREA; refs=[]; volume=None
    with ExitStack() as stack:
        for path in [*reversed(local.parents),local]:
            opts={'root':path==pathlib.Path(local.anchor),'local':path==local}
            h=stack.enter_context(api.hold(path,'PATH'))
            row=s._directory(api,h,sid,volume,**opts); volume=row[0][0]; refs.append((path,row,opts))
        api.create_directory(leaf,sid)
        h=stack.enter_context(api.hold(leaf,'DIRECTORY_ACL'))
        row=s._directory(api,h,sid,volume,private=True); refs.append((leaf,row,{'private':True}))
        s.need(len({r[1][0] for r in refs})==len(refs),'DIRECTORY_CHANGE')
        s.need(a._effective_directory_access(leaf,sid) is True,'DIRECTORY_ACL')
        scope=s.Store(api,sid,leaf,refs,token,integrity)
        try:
            scope.check();s.need(not os.listdir(leaf),'DIRECTORY_CONTENTS');yield scope;scope.check()
        finally:scope.active=False

def validate_inherited(row,sid,directory):
    require(type(row) is dict and row.keys()=={'owner','dacl_present','protected','aces'} and row['owner']==sid and row['dacl_present'] is True and row['protected'] is False and type(row['aces']) is list and len(row['aces'])==2)
    grants={sid:s.MODIFY,a.SYSTEM:a.FILE_ALL_ACCESS}
    for e in row['aces']:
        require(type(e) is dict and e.keys()=={'kind','sid','mask','flags'} and e['kind']=='allow' and e['sid'] in grants and type(e['mask']) is int and e['mask']==grants.pop(e['sid']) and type(e['flags']) is int and e['flags'] in ((s.INHERIT,s.INHERIT|s.INHERITED) if directory else (0,s.INHERITED)))
    require(not grants)

def checked_name(name):
    require(type(name) is str and 0<len(name)<=160 and re.fullmatch(r'[A-Za-z0-9_.+-]+',name) is not None and name not in ('.','..') and name==name.rstrip(' .') and re.fullmatch(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.].*)?',name,re.I) is None)

def unpack_pure(wheels,root):
    site=root/'site';site.mkdir();seen={};total=0
    names=('psycopg','typing_extensions','tzdata','certifi')
    versions=('3.3.11','4.16.0','2026.6','2026.10.23')
    require(len(wheels)==4)
    for i,(wheel,name,ver) in enumerate(zip(wheels,names,versions)):
        require(verify(PINS[i],wheel.read_bytes()))
        dist=name+'-'+ver+'.dist-info'
        top={dist,name+'.py' if name=='typing_extensions' else name}
        with zipfile.ZipFile(wheel) as z:
            members=z.infolist();require(0<len(members)<=4096)
            for e in members:
                raw=e.filename; parts=raw.rstrip('/').split('/')
                require(0<len(parts)<=32 and parts[0] in top)
                for p in parts:checked_name(p)
                require(not e.flag_bits&1 and not stat.S_ISLNK((e.external_attr>>16)&0xffff) and e.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED))
                require(not any(p.casefold().endswith(('.pth','.exe','.dll','.pyd','.pyc','.ps1','.bat','.cmd','.pyw')) for p in parts))
                path=site.joinpath(*parts)
                for j in range(1,len(parts)+1):
                    subs=parts[:j]; key='/'.join(subs).casefold(); value=('/'.join(subs),j<len(parts) or e.is_dir())
                    if key in seen:
                        require(seen[key]==value and value[1])
                    else:
                        seen[key]=value
                        if value[1]:site.joinpath(*subs).mkdir()
                if e.is_dir():require(e.file_size==0);continue
                require(0<=e.file_size<=8*1024*1024);total+=e.file_size;require(total<=64*1024*1024 and len(seen)<=16000)
                with z.open(e) as inp,path.open('xb') as out:
                    b=inp.read(e.file_size+1);require(len(b)==e.file_size);out.write(b)
        require((site/dist/'METADATA').is_file() and (site/dist/'RECORD').is_file())
    return site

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

def run():
    global STAGE
    require(sys.platform=="win32" and sys.version_info[:2]==(3,11) and struct.calcsize("P")==8
            and sys.flags.isolated and sys.flags.dont_write_bytecode
            and sys.flags.no_site and os.environ.get("G4_NATIVE_SCOPE")=="NATIVE_APPROVED_ONE_SHOT")
    require(pathlib.Path(sys.executable).resolve(strict=True)==pathlib.Path(os.environ["LOCALAPPDATA"])/"Programs"/"Python"/"Python311"/"python.exe")
    keep={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA","TEMP","TMP","USERNAME","COMPUTERNAME"}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env["PATH"]=str(pathlib.Path(os.environ["SYSTEMROOT"])/"System32")
    require(not any(k.upper() in ("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR","OPENSSL_CONF") for k in os.environ))
    ctx=ssl.create_default_context();ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    require(ctx.check_hostname is True and ctx.verify_mode==ssl.CERT_REQUIRED and ctx.keylog_filename is None)
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),Direct(),urllib.request.HTTPSHandler(context=ctx))
    STAGE="CODE_INTEGRITY_RO";policy=enforced_policy(env)
    STAGE="PRIVATE_ROOT"
    with fresh_client_root() as scope:
        root=scope.directory;STAGE="WHEELS"
        wheels=[acquire(p,client,root) for p in PINS]
        STAGE="EDB_DOWNLOAD";archive=download_archive(client,root)
        STAGE="EDB_EXTRACT";client_dir,dll_count=extract_client(archive,root,22285)
        require(dll_count==28)
        STAGE="EDB_SIGNATURES";signatures(client_dir,env)
        STAGE="OFFLINE_UNPACK"
        site=unpack_pure(wheels,root)
        STAGE="PRIVATE_TREE"
        pre=tree_snapshot(scope);digests=tree_digests(scope,pre)
        STAGE="IMPORT"
        probe="""import pathlib,sys,os,ctypes,ctypes.util
from ctypes import wintypes
kernel=ctypes.windll.kernel32
def loaded_modules():
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.K32EnumProcessModules.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.HMODULE),wintypes.DWORD,ctypes.POINTER(wintypes.DWORD))
    kernel.K32EnumProcessModules.restype=wintypes.BOOL
    fn=kernel.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD
    handles=(wintypes.HMODULE*1024)();needed=wintypes.DWORD()
    assert kernel.K32EnumProcessModules(kernel.GetCurrentProcess(),handles,ctypes.sizeof(handles),ctypes.byref(needed))
    assert 0<needed.value<=ctypes.sizeof(handles) and needed.value%ctypes.sizeof(wintypes.HMODULE)==0
    result=set()
    for h in handles[:needed.value//ctypes.sizeof(wintypes.HMODULE)]:
        b=ctypes.create_unicode_buffer(32768);n=fn(h,b,len(b));assert 0<n<len(b)
        result.add(pathlib.Path(b.value).resolve(strict=True))
    return result
baseline=loaded_modules()
site=pathlib.Path(os.environ["G4_SITE_DIR"]).resolve(strict=True)
sys.path.insert(0,str(site))
import ssl
client=pathlib.Path(os.environ["G4_CLIENT_DIR"]).resolve(strict=True)
handle=os.add_dll_directory(str(client))
assert pathlib.Path(ctypes.util.find_library("libpq.dll")).resolve(strict=True)==client/"libpq.dll"
import certifi,psycopg,typing_extensions,tzdata
assert all(site in pathlib.Path(x.__file__).resolve(strict=True).parents for x in (psycopg,certifi,typing_extensions,tzdata))
from psycopg.pq import _pq_ctypes
lib=_pq_ctypes.pq
from importlib.metadata import version
assert version('psycopg')=='3.3.11'
assert version('typing-extensions')=='4.16.0' and version('tzdata')=='2026.6' and version('certifi')=='2026.10.23'
assert psycopg.pq.__impl__=='python' and psycopg.pq.version()>=170000
# Inspect the actual loaded libpq via the Windows module handle.
from ctypes import wintypes
fn=ctypes.windll.kernel32.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD
buf=ctypes.create_unicode_buffer(32768);n=fn(lib._handle,buf,len(buf))
assert 0<n<len(buf) and pathlib.Path(buf.value).resolve(strict=True)==client/'libpq.dll'
assert psycopg.pq.version()==lib.PQlibVersion()
assert psycopg.pq.version()==180007
new=loaded_modules()-baseline
win=pathlib.Path(os.environ["SYSTEMROOT"]).resolve(strict=True)
trusted=(win/"System32",win/"WinSxS",pathlib.Path(sys.base_prefix).resolve(strict=True))
assert all(p.parent==client or any(q in p.parents for q in trusted) for p in new)
assert client/"libpq.dll" in loaded_modules()
ca=pathlib.Path(certifi.where()).resolve(strict=True)
assert site in ca.parents
ctx=ssl.create_default_context(cafile=str(ca))
assert ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None
print('G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH',flush=True)
"""
        child=dict(env,G4_CLIENT_DIR=str(client_dir),G4_SITE_DIR=str(site),PSYCOPG_IMPL='python',PATH=str(client_dir)+os.pathsep+env['PATH'])
        with hold_client_dlls(scope,list(client_dir.iterdir())):
            require(tree_snapshot(scope)==pre and tree_digests(scope,pre)==digests)
            r=subprocess.run([sys.executable,"-I","-B","-S","-c",probe],env=child,cwd=root,timeout=45,check=False,capture_output=True,stdin=subprocess.DEVNULL)
            require(r.returncode==0 and r.stderr==b"" and r.stdout in (b"G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH\n",b"G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH\r\n"))
            STAGE="POST_READBACK"
            require(tree_snapshot(scope)==pre and tree_digests(scope,pre)==digests)
            signatures(client_dir,env)
            STAGE="POLICY_READBACK";require(enforced_policy(env)==policy)
        manifest=hashlib.sha256(json.dumps(digests,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    return {"status":"G4_NATIVE_SIGNED_CLIENT_SELECTED_CI_MATCH_ONLY","wheels_verified":4,"signed_dlls":dll_count,"edb_sha256":EDB_SHA,"provider_calls":0,"db_calls":0,
            "credential_accessed":False,"real_host_touched":True,"client_manifest_sha256":manifest,"files_verified":len(digests),"policy_modified":False,"sac_config_enforce":True,"umci_enforcement_observed":True,"selected_predicates_unchanged":True,"full_policy_inventory_verified":False,"operator_venv_modified":False,"paid_usd":0}
if __name__=="__main__":
    try:out=run()
    except BaseException:
        print("G4_NATIVE_SIGNED_CLIENT_STOP "+STAGE,flush=True);sys.exit(1)
    print(json.dumps(out,sort_keys=True,separators=(",",":")),flush=True)
