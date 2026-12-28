"""Public disposable Windows fixture for EDB signed client; never permanent host."""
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
def run():
    global STAGE
    require(sys.platform=="win32" and sys.version_info[:2]==(3,11) and struct.calcsize("P")==8
            and sys.flags.isolated and sys.flags.dont_write_bytecode
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_EVENT_NAME")=="pull_request"
            and os.environ.get("GITHUB_REPOSITORY")=="edmilsonalmeida-ai/general-comandante"
            and os.environ.get("GITHUB_HEAD_REF")=="lab/g4-signed-libpq-disposable-20261228"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1")
    keep={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA","TEMP","TMP","USERNAME","COMPUTERNAME"}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env["PATH"]=str(pathlib.Path(os.environ["SYSTEMROOT"])/"System32")
    require(not any(k.upper() in ("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR","OPENSSL_CONF") for k in os.environ))
    ctx=ssl.create_default_context();ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    require(ctx.check_hostname is True and ctx.verify_mode==ssl.CERT_REQUIRED and ctx.keylog_filename is None)
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),Direct(),urllib.request.HTTPSHandler(context=ctx))
    with tempfile.TemporaryDirectory(prefix="g4-disposable-driver-") as t:
        root=pathlib.Path(t);STAGE="WHEELS"
        wheels=[acquire(p,client,root) for p in PINS]
        STAGE="EDB_DOWNLOAD";archive=download_archive(client,root)
        STAGE="EDB_EXTRACT";client_dir,dll_count=extract_client(archive,root,22285)
        STAGE="EDB_SIGNATURES";signatures(client_dir,env)
        STAGE="VENV"
        venv=root/"venv";subprocess.run([sys.executable,"-I","-B","-m","venv",str(venv)],env=env,cwd=root,timeout=60,check=True,capture_output=True)
        py=venv/"Scripts"/"python.exe";require(py.is_file())
        STAGE="OFFLINE_INSTALL"
        # Only hash-verified local wheel files. No index, dependency resolution, upgrade, cache or other provider.
        subprocess.run([str(py),"-I","-B","-m","pip","--isolated","--disable-pip-version-check","install","--no-index","--no-deps","--no-cache-dir",*map(str,wheels)],env=env,cwd=root,timeout=90,check=True,capture_output=True)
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
import ssl
client=pathlib.Path(os.environ["G4_CLIENT_DIR"]).resolve(strict=True)
handle=os.add_dll_directory(str(client))
assert pathlib.Path(ctypes.util.find_library("libpq.dll")).resolve(strict=True)==client/"libpq.dll"
import certifi,psycopg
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
assert pathlib.Path(sys.prefix).resolve() in ca.parents
ctx=ssl.create_default_context(cafile=str(ca))
assert ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None
print('G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH',flush=True)
"""
        child=dict(env,G4_CLIENT_DIR=str(client_dir),PSYCOPG_IMPL='python',PATH=str(client_dir)+os.pathsep+env['PATH'])
        r=subprocess.run([str(py),"-I","-B","-c",probe],env=child,cwd=root,timeout=30,check=False,capture_output=True)
        require(r.returncode==0 and r.stderr==b"" and r.stdout in (b"G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH\n",b"G4_SIGNED_CLIENT_PYTHON_LIBPQ_CA_MATCH\r\n"))
        STAGE="CLEANUP"
    return {"status":"G4_DISPOSABLE_SIGNED_CLIENT_MATCH_ONLY","wheels_verified":4,"signed_dlls":dll_count,"edb_sha256":EDB_SHA,"provider_calls":0,"db_calls":0,
            "credential_accessed":False,"real_host_touched":False,"operator_venv_modified":False,"paid_usd":0}
if __name__=="__main__":
    try:out=run()
    except BaseException:
        print("G4_DISPOSABLE_SIGNED_CLIENT_STOP "+STAGE,flush=True);sys.exit(1)
    print(json.dumps(out,sort_keys=True,separators=(",",":")),flush=True)
