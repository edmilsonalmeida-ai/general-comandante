"""Public disposable Windows metadata-only observation of the official EDB archive."""
import hashlib,json,os,pathlib,re,ssl,stat,struct,subprocess,sys,tempfile,urllib.request,zipfile
EDB_URL="https://get.enterprisedb.com/postgresql/postgresql-18.7-4-windows-x64-binaries.zip"
EDB_SHA="c9bf7cec5fc3943bd89a3212db22d23394b1b14fa021432395bd1cbd05e77347"
STAGE="CONTEXT"
def require(x):
    if x is not True:raise ValueError
class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):raise ValueError
def download_archive(client,root):
    p=root/"edb-client-source.zip";h=hashlib.sha256();n=0
    with client.open(EDB_URL,timeout=45) as r,p.open("xb") as f:
        require(r.status==200 and r.geturl()==EDB_URL)
        while True:
            b=r.read(1024*1024)
            if not b:break
            n+=len(b);require(n<=768*1024*1024);h.update(b);f.write(b)
    require(n>0 and h.hexdigest()==EDB_SHA);return p
def observe_archive(archive):
    global STAGE
    STAGE="EDB_CENTRAL_DIRECTORY"
    # Only known hash-pinned bytes. Cap declared end-directory count before ZIP parser.
    with archive.open("rb") as f:
        f.seek(0,2);size=f.tell();f.seek(max(0,size-65557));tail=f.read()
    marker=tail.rfind(b"PK\x05\x06")
    require(marker>=0 and len(tail)-marker>=22)
    fields=struct.unpack_from("<4s4H2LH",tail,marker)
    _,disk,cd_disk,entries_disk,count,central_size,central_offset,comment_len=fields
    require(disk==cd_disk==0 and entries_disk==count and marker+22+comment_len==len(tail))
    if count==65535 or central_size==0xffffffff or central_offset==0xffffffff:
        STAGE="EDB_ZIP64_METADATA"
        require(marker>=20)
        magic,loc_disk,loc_offset,loc_disks=struct.unpack_from("<4sLQL",tail,marker-20)
        require(magic==b"PK\x06\x07" and loc_disk==0 and loc_disks==1 and loc_offset+56<=size)
        with archive.open("rb") as f:
            f.seek(loc_offset);raw=f.read(56)
        require(len(raw)==56)
        magic,record_size,made,needed,disk,cd_disk,entries_disk,count,central_size,central_offset=struct.unpack("<4sQ2H2L4Q",raw)
        require(magic==b"PK\x06\x06" and 44<=record_size<=4096 and disk==cd_disk==0 and entries_disk==count)
        require(loc_offset+12+record_size==size-len(tail)+marker-20)
    require(count<=100000)
    require(central_size<=64*1024*1024 and central_offset+central_size<=size)
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist();require(len(entries)==count)
        parents=[]
        for e in entries:
            if e.filename.lower().endswith("/libpq.dll") or e.filename.lower()=="libpq.dll":
                parts=e.filename.split("/")
                if len(parts)>=2 and all(re.fullmatch(r"[A-Za-z0-9_. -]+",v) is not None and v not in (".","..") for v in parts):
                    parents.append("/".join(parts[:-1]).casefold())
        roots=[v for v in parents if v in ("pgsql/bin","bin","postgresql-18.7-4-windows-x64-binaries/pgsql/bin")]
        observed={"entries":len(entries),"libpq_candidates":len(parents),"client_bin_candidates":len(roots),
                  "known_root_shapes":sorted(set(roots)),"other_safe_parent_sha256":[hashlib.sha256(v.encode()).hexdigest() for v in sorted(set(parents)-set(roots))][:8]}
        if len(entries)>20000:
            return dict(observed,status="ENTRY_COUNT_CAP")
        if len(roots)!=1:return dict(observed,status="CLIENT_ROOT_UNPROVEN")
        parent=roots[0]
        candidates=[]
        for e in entries:
            if e.filename.casefold().startswith(parent+"/"):
                relative=e.filename[len(parent)+1:]
                if re.fullmatch(r"[A-Za-z0-9_.-]+[.]dll",relative,re.I):candidates.append((relative,e))
        observed["dll_count"]=len(candidates)
        observed["declared_dll_bytes"]=sum(e.file_size for _,e in candidates)
        seen=set();total=0
        for name,e in candidates:
            fold=name.casefold()
            if fold in seen or re.fullmatch(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.].*)?",name,re.I):return dict(observed,status="NAME_REFUSED")
            if stat.S_ISLNK((e.external_attr>>16)&0xffff) or e.is_dir() or e.flag_bits&1:return dict(observed,status="TYPE_REFUSED")
            if e.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):return dict(observed,status="COMPRESSION_REFUSED")
            if not 0<e.file_size<=64*1024*1024:return dict(observed,status="INDIVIDUAL_SIZE_REFUSED")
            total+=e.file_size
            if total>512*1024*1024 or len(seen)>=128:return dict(observed,status="TOTAL_OR_COUNT_REFUSED")
            seen.add(fold)
        if "libpq.dll" not in seen:return dict(observed,status="LIBPQ_NOT_FOUND")
        # Distinct metadata+CRC observation, no extracted files or execution.
        manifest=[]
        STAGE="EDB_CENTRAL_DIRECTORY_CRC"
        for name,e in sorted(candidates):
            h=hashlib.sha256();n=0
            with z.open(e) as f:
                while n<e.file_size:
                    b=f.read(min(1024*1024,e.file_size-n));require(bool(b));n+=len(b);h.update(b)
                require(n==e.file_size and f.read(1)==b"")
            manifest.append([name,h.hexdigest(),n])
        observed["client_manifest_sha256"]=hashlib.sha256(json.dumps(manifest,separators=(",",":")).encode()).hexdigest()
        observed["libpq_sha256"]=next(h for name,h,n in manifest if name.casefold()=="libpq.dll")
        return dict(observed,status="ARCHIVE_CLIENT_LAYOUT_AND_CRC_MATCH_ONLY")
def run():
    global STAGE
    require(sys.platform=="win32" and sys.version_info[:2]==(3,11) and struct.calcsize("P")==8
            and sys.flags.isolated and sys.flags.dont_write_bytecode
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("GITHUB_EVENT_NAME")=="pull_request"
            and os.environ.get("GITHUB_REPOSITORY")=="edmilsonalmeida-ai/general-comandante"
            and os.environ.get("GITHUB_HEAD_REF")=="lab/g4-signed-libpq-disposable-20261228"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1")
    require(not any(k.upper() in ("SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR","OPENSSL_CONF") for k in os.environ))
    ctx=ssl.create_default_context();ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    require(ctx.check_hostname is True and ctx.verify_mode==ssl.CERT_REQUIRED and ctx.keylog_filename is None)
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),Direct(),urllib.request.HTTPSHandler(context=ctx))
    with tempfile.TemporaryDirectory(prefix="g4-edb-metadata-") as t:
        root=pathlib.Path(t);STAGE="EDB_DOWNLOAD";archive=download_archive(client,root)
        observed=observe_archive(archive)
    return {"status":observed.pop("status"),"archive":observed,"edb_sha256":EDB_SHA,"provider_calls":0,"db_calls":0,
            "credential_accessed":False,"real_host_touched":False,"dll_extracted":0,"dll_loaded":0,"paid_usd":0}
if __name__=="__main__":
    try:out=run()
    except BaseException:
        print("G4_DISPOSABLE_SIGNED_CLIENT_STOP "+STAGE,flush=True);sys.exit(1)
    print("G4_EDB_METADATA_RESULT "+json.dumps(out,sort_keys=True,separators=(",",":")),flush=True)
    sys.exit(0 if out["status"]=="ARCHIVE_CLIENT_LAYOUT_AND_CRC_MATCH_ONLY" else 1)
