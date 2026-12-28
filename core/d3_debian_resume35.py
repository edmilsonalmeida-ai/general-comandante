"""Cause-specific one-shot continuation of the fixed 52163434926 RESERVED attempt.
No new RESERVED, no source download, no deletion/overwrite/retry. Existing evidence
must match #137 receipt. Only a new derived tar and instance may be created.
"""
from contextlib import contextmanager,ExitStack
import hashlib,io,json,os,pathlib,re,shutil,sys,tarfile
from core import d3_debian_install35 as old
from core import d3_debian_install_policy as p
from core import d3_debian_reconcile35 as obs
from core import p2_windows_store35 as store
from core import p2_windows_filesystem35 as fs

ROOT_ID="9ccac9403f151f197b9486ea4a6551768322e52791784725ef0b1d6f1d293f20"
SOURCE_ID="f387c6c484f3d4dad4dc5aaf5c295f22fab745113f1710bfb3e05611e2f6cfb3"
JOURNAL_ID="f0d981971ffe196968ce32ca5a7130ec77bb480f76cc265a81a7d17a2beee94d"
JOURNAL_SHA="9ae42e1f5dee50006c961454765f026141f0eff611306aee277c70098318397a"
RESERVED=b'{"state":"RESERVED"}\n'
WORKFLOW=".github/workflows/general35-d3-debian-resume-lab.yml"
EXPECTED={**old.EXPECTED,"GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/"+WORKFLOW+"@refs/heads/main"}
DEVICES={"dev/random":(1,8),"dev/tty":(5,0),"dev/full":(1,7),"dev/ptmx":(5,2),"dev/console":(5,1),
         "dev/urandom":(1,9),"dev/zero":(1,5),"dev/null":(1,3)}
MAN=re.compile(r"usr/share/man/man3/[A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)+\.3pm\.gz\Z")
DPKG=re.compile(r"var/lib/dpkg/info/[a-z0-9][a-z0-9+.-]{1,127}:amd64\.(?:list|md5sums|triggers|conffiles|shlibs|symbols|preinst|postinst|prerm|postrm|config|templates)\Z")
MAX_DERIVED=384*2**20
CERT="NetLock_Arany_=Class_Gold=_F\u0151tan\u00fas\u00edtv\u00e1ny"
CERT_PEM="etc/ssl/certs/"+CERT+".pem"
CERT_CRT="usr/share/ca-certificates/mozilla/"+CERT+".crt"
CERT_HASHLINK="etc/ssl/certs/988a38cb.0"
DERIVED_PAX={
    CERT_PEM:{"path":"./"+CERT_PEM,"linkpath":"/"+CERT_CRT},
    CERT_HASHLINK:{"linkpath":CERT+".pem"},
    CERT_CRT:{"path":"./"+CERT_CRT},
}
OFFICIAL_SHAPE={
    "source_members":10592,"source_payload_bytes":230348308,"allowed_devices_omitted":8,
    "source_colon_count":381,"source_colon_sha256":"b4faa0033e550fa13a3410b6452b63aca90635c09d54aa14e7ccb81521c24c6e",
    "source_types":{"regular":8332,"directory":1072,"symlink":1178,"hardlink":1,"character_device":8},
    "source_link_count":1179,"source_link_sha256":"c6c228a5091573df1068f86537a918eecd9653e1f6a6a30b80f458689e47d306",
    "source_os_release_sha256":"a757e4cae6c9e1aa1ddbbb7c8ad281bbda286b4c3a6a2762df78c05db9f90d82",
    "derived_pax_count":3,"debian13_verified":True,
}
DERIVED_BYTES=237998080
DERIVED_SHA="7c98f43c8c060c12151c1ffe516ba12ca91a9ea485233af0252eccac0704b486"
STAGE="CONTEXT"
STOP_CODES=frozenset(("RESUME_STOP","TAR_NAME","TAR_TRAVERSAL","TAR_COLON_SCOPE","SOURCE_SIZE","SOURCE_HASH","TAR_BOUND","TAR_EXPANDED_BOUND","TAR_METADATA","TAR_ROOT","TAR_DUPLICATE","TAR_SPECIAL","TAR_DEVICES","TAR_ETC","TAR_ANCESTOR_LINK","TAR_CONFIG_LINK","TAR_HARDLINK_PATH","TAR_HARDLINK","TAR_LINK","TAR_LINK_ESCAPE","TAR_RELEASE_CYCLE","TAR_RELEASE","TAR_DERIVED_BOUND","TAR_DERIVED_CONFIG","TAR_DERIVED_INVENTORY","SOURCE_SHAPE_PIN","DERIVED_PAX_PIN","DERIVED_FULL_PIN","EXISTING_HANDLE","EXISTING_FILE_ID","WSL_EXE","ROOT_ID","TOKEN_CHANGED","PATH_CHANGED","ROOT_INVENTORY","JOURNAL_PIN","JOURNAL_DRIFT","SOURCE_DRIFT","RESUME_DRIFT","DERIVED_PIN","INSTANCE_NOT_EMPTY","DERIVED_HANDLE","DERIVED_CHANGED","DISTRO_DRIFT","REG_NEW_DRIFT","BOOTSTRAP_OUTPUT","READBACK_OUTPUT","DEVICE_CHECK"))
def reason(exc):
    if type(exc) is ValueError and len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in STOP_CODES:return exc.args[0]
    if type(exc) is store.StoreStop:return store.reason(exc)
    if type(exc) is fs.FsStop:return fs.diagnostic_reason(exc)
    return "CHECK_FAILED"
class BoundedBuffer(io.BytesIO):
    def write(self,data):
        need(self.tell()+len(data)<=MAX_DERIVED,"TAR_DERIVED_BOUND")
        return super().write(data)
DEV_CHECK=b"".join((f"case \"$(readlink -f /{path})\" in /dev/*) ;; *) exit 33;; esac\ntest -c /{path}\ntest \"$(stat -L -c '%t:%T' /{path})\" = '{major:x}:{minor:x}'\n").encode("ascii") for path,(major,minor) in DEVICES.items())
BOOT=old.BOOT.replace(b'test "$(id -u)" = 0\n',b'test "$(id -u)" = 0\n'+DEV_CHECK,1)
READBACK=old.READBACK.replace(b"printf 'D3_NEW_DISTRO_READBACK\\n'\n",DEV_CHECK+b"printf 'D3_NEW_DISTRO_READBACK\\n'\n",1)
need_marker = b"test -c /dev/null"
if need_marker not in BOOT or need_marker not in READBACK:raise ValueError("DEVICE_CHECK")

def need(ok,reason="RESUME_STOP"):
    if not ok:raise ValueError(reason)
def context(env):
    need(all(env.get(k)==v for k,v in EXPECTED.items()) and env.get("RUNNER_DEBUG")!="1")
    sha=env.get("GITHUB_SHA","");run=env.get("GITHUB_RUN_ID","")
    need(re.fullmatch("[0-9a-f]{40}",sha) and env.get("GITHUB_WORKFLOW_SHA")==sha and re.fullmatch("[1-9][0-9]{0,19}",run))
    need(env.get("SystemRoot","").casefold()==r"c:\windows")
    result={k:v for k,v in env.items() if k.upper() in old.SAFE_ENV};result["PATH"]=r"C:\Windows\System32"
    return result
def linux_name(value):
    need(type(value) is str and len(value)<=4096 and not value.startswith("/") and value.isprintable() and "\0" not in value and "\\" not in value,"TAR_NAME")
    parts=[]
    for x in value.split("/"):
        if x in ("","."):continue
        need(x!="..","TAR_TRAVERSAL");parts.append(x)
    name="/".join(parts)
    if ":" in name:need(MAN.fullmatch(name) or DPKG.fullmatch(name),"TAR_COLON_SCOPE")
    return name
def linux_target(member,link,*,hard=False):
    need(type(link) is str and 0<len(link)<=4096 and link.isprintable() and "\\" not in link and "\0" not in link,"TAR_LINK")
    raw=link.split("/")
    need(not link.startswith("//") and not re.match(r"^[A-Za-z]:",link) and not any(":" in value for value in raw[:-1]),"TAR_LINK")
    need(not hard or (not link.startswith("/") and ".." not in raw),"TAR_HARDLINK_PATH")
    parts=[] if hard or link.startswith("/") else member.split("/")[:-1]
    for value in raw:
        if value in ("","."):continue
        if value=="..":
            need(bool(parts),"TAR_LINK_ESCAPE");parts.pop()
        else:parts.append(value)
    if ":" in raw[-1]:need(bool(parts) and parts[-1]==raw[-1],"TAR_LINK")
    return linux_name("/".join(parts))
def source_pin(source):
    source.seek(0);h=hashlib.sha256();size=0
    while b:=source.read(1024*1024):
        size+=len(b);need(size<=p.ROOTFS_BYTES,"SOURCE_SIZE");h.update(b)
    need(size==p.ROOTFS_BYTES and h.hexdigest()==p.ROOTFS_SHA,"SOURCE_HASH")
    source.seek(0)
def inventory(archive,*,official):
    rows={};root_seen=False;devs=set();total=0;count=0
    for q in archive:
        count+=1;need(count<=p.MAX_MEMBERS and 0<=q.size<=p.MAX_EXPANDED,"TAR_BOUND")
        total+=q.size;need(total<=p.MAX_EXPANDED,"TAR_EXPANDED_BOUND")
        name=linux_name(q.name)
        need(not q.sparse,"TAR_METADATA")
        # The pinned GNU source has no PAX. Python PAX encoding of its three
        # precise Unicode CA certificate records is the sole derived exception.
        expected={} if official else DERIVED_PAX.get(name,{})
        need(q.pax_headers==expected,"TAR_METADATA")
        if expected:
            need(("path" not in expected or expected["path"]==q.name)
                 and ("linkpath" not in expected or (q.issym() and expected["linkpath"]==q.linkname))
                 and (name!=CERT_CRT or q.isreg()),"TAR_METADATA")
        if not name:
            need(not root_seen and q.isdir(),"TAR_ROOT");root_seen=True;continue
        need(name not in rows and name not in devs,"TAR_DUPLICATE")
        if q.ischr():
            need(official and name in DEVICES and DEVICES[name]==(q.devmajor,q.devminor) and q.size==0 and q.mode==0o666 and q.uid==q.gid==0 and q.linkname=="","TAR_SPECIAL")
            devs.add(name);continue
        need(q.isreg() or q.isdir() or q.issym() or q.islnk(),"TAR_SPECIAL")
        rows[name]=q
    need(devs==set(DEVICES) if official else not devs,"TAR_DEVICES")
    need(total<=MAX_DERIVED-16*2**20,"TAR_DERIVED_BOUND")
    need("etc" in rows and rows["etc"].isdir(),"TAR_ETC")
    need("dev" in rows and rows["dev"].isdir(),"TAR_DEVICES")
    for name,q in rows.items():
        for i in range(1,len(name.split("/"))):
            parent="/".join(name.split("/")[:i])
            need(parent not in devs and (parent not in rows or rows[parent].isdir()),"TAR_ANCESTOR_LINK")
        if name in old.CONFIG_NAMES:need(q.isreg(),"TAR_CONFIG_LINK")
        if q.islnk():
            need(not q.linkname.startswith("/") and ".." not in q.linkname.split("/"),"TAR_HARDLINK_PATH")
            target=linux_target(name,q.linkname,hard=True)
            need(target in rows and rows[target].isreg() and target not in old.CONFIG_NAMES,"TAR_HARDLINK")
        if q.issym():linux_target(name,q.linkname)
    name="etc/os-release";seen=set()
    while name in rows and (rows[name].issym() or rows[name].islnk()):
        need(name not in seen and len(seen)<8,"TAR_RELEASE_CYCLE")
        seen.add(name);q=rows[name];name=linux_target(name,q.linkname,hard=q.islnk())
    need(name in rows and rows[name].isreg() and 0<rows[name].size<=4096,"TAR_RELEASE")
    with archive.extractfile(rows[name]) as f:release=f.read(4097)
    p.os_release(release)
    return rows,devs,count,total,hashlib.sha256(release).hexdigest()
def derive(source,output):
    """Inspect whole public source before creating any native derived file."""
    source.seek(0)
    with tarfile.open(fileobj=source,mode="r:*") as original:
        rows,devs,count,total,release_sha=inventory(original,official=True)
        with tarfile.open(fileobj=output,mode="w",format=tarfile.PAX_FORMAT) as result:
            for q in original.getmembers():
                name=linux_name(q.name)
                if name in devs or name in old.CONFIG_NAMES:continue
                if q.isreg():
                    with original.extractfile(q) as f:result.addfile(q,f)
                else:result.addfile(q)
                need(output.tell()<=MAX_DERIVED,"TAR_DERIVED_BOUND")
            cfg=tarfile.TarInfo("etc/wsl.conf");cfg.mode=0o644;cfg.uid=cfg.gid=0;cfg.size=len(old.CONFIG)
            result.addfile(cfg,io.BytesIO(old.CONFIG))
    need(output.tell()<=MAX_DERIVED,"TAR_DERIVED_BOUND")
    output.seek(0)
    with tarfile.open(fileobj=output,mode="r:") as result:
        after,devs2,_,_,release_after=inventory(result,official=False)
        need(release_after==release_sha,"TAR_RELEASE")
        need(not devs2 and "etc/wsl-distribution.conf" not in after and "etc/wsl.conf" in after,"TAR_DERIVED_CONFIG")
        with result.extractfile(after["etc/wsl.conf"]) as f:need(f.read()==old.CONFIG,"TAR_DERIVED_CONFIG")
        need(set(after)==(set(rows)-old.CONFIG_NAMES)|{"etc/wsl.conf"},"TAR_DERIVED_INVENTORY")
    output.seek(0)
    colon=sorted(name for name in rows if ":" in name)
    kinds={"regular":sum(q.isreg() for q in rows.values()),"directory":sum(q.isdir() for q in rows.values()),
           "symlink":sum(q.issym() for q in rows.values()),"hardlink":sum(q.islnk() for q in rows.values()),
           "character_device":len(devs)}
    links=[{"name":name,"type":q.type.hex(),"target":q.linkname} for name,q in rows.items() if q.issym() or q.islnk()]
    generated_pax={name:q.pax_headers for name,q in after.items() if q.pax_headers}
    return {"source_members":count,"source_payload_bytes":total,"allowed_devices_omitted":len(devs),
            "source_colon_count":len(colon),"source_colon_sha256":hashlib.sha256(obs.canonical(colon)).hexdigest(),
            "source_types":kinds,"source_link_count":len(links),"source_link_sha256":hashlib.sha256(obs.canonical(links)).hexdigest(),
            "source_os_release_sha256":release_sha,"derived_pax_count":len(generated_pax),
            "derived_pax_sha256":hashlib.sha256(obs.canonical(generated_pax)).hexdigest(),"debian13_verified":True}

def verify_official_transform(shape,output):
    expected={**OFFICIAL_SHAPE,"derived_pax_sha256":hashlib.sha256(obs.canonical(DERIVED_PAX)).hexdigest()}
    need(shape==expected,"SOURCE_SHAPE_PIN")
    output.seek(0,2);size=output.tell();output.seek(0)
    need(size==DERIVED_BYTES and old.digest(output)==DERIVED_SHA,"DERIVED_FULL_PIN")
    return DERIVED_SHA

@contextmanager
def existing_file(api,path,sid,volume,expected,*,write=False):
    import msvcrt
    # OPEN_EXISTING only; no sharing for journal, read/no-write/no-delete for source.
    flags=os.O_BINARY|(os.O_RDWR if write else os.O_RDONLY)
    access=0xc0000000 if write else 0x80000000
    h=api.open(str(path),access,0 if write else 1,None,3,0x00200080,None)
    need(h not in (None,api.invalid),"EXISTING_HANDLE")
    fd=None;native_owned=True
    try:
        def guard():
            meta=api.metadata(h);ident=fs.metadata(meta,directory=False,volume=volume)
            need(obs.identity_hash(ident)==expected,"EXISTING_FILE_ID")
            api.object_integrity(h);store.verify_acl(api.read_acl(h),sid,"database")
            return meta["size"]
        size=guard()
        fd=msvcrt.open_osfhandle(h,flags);native_owned=False
        with os.fdopen(fd,"r+b" if write else "rb",closefd=True) as f:
            fd=None
            try:yield f,guard,size
            finally:guard()
    finally:
        # Conversion transfers native handle ownership to CRT; close exactly once.
        if fd is not None:os.close(fd)
        elif native_owned:need(api.close(h),"EXISTING_HANDLE")

def native():
    global STAGE
    STAGE="CONTEXT"
    need(sys.platform=="win32" and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
    env=context(os.environ);wsl=pathlib.Path(old.WSL)
    need(wsl.is_file() and wsl.resolve(strict=True)==wsl,"WSL_EXE")
    STAGE="SCOPE";before,default=old.names(env);p.before_gate(before,default)
    reg_before=old.registry(env);old.registry_before(reg_before,before,default)
    api=store.Native();token=api.token();sid=store.owner(token);integrity=api.process_integrity()
    local=api.local();root,source,instance=map(pathlib.Path,p.target_paths(str(local)))
    p.disk_gate(shutil.disk_usage(local).free)
    derived_path=root/"derived.tar";journal_path=root/"admission.jsonl"
    with ExitStack() as stack:
        refs=[];volume=None
        for path in [*reversed(local.parents),local,root]:
            options={"root":path==pathlib.Path(local.anchor),"local":path==local} if path!=root else {"private":True}
            h=stack.enter_context(api.hold(path,"PATH"))
            entry=store._directory(api,h,sid,volume,**options);volume=entry[0][0];refs.append((h,entry,options))
        need(len({v[1][0] for v in refs})==len(refs) and obs.identity_hash(refs[-1][1][0])==ROOT_ID,"ROOT_ID")
        def fence():
            need(api.token()==token and api.process_integrity()==integrity,"TOKEN_CHANGED")
            for handle,entry,opts in refs:need(store._directory(api,handle,sid,volume,**opts)==entry,"PATH_CHANGED")
        # Exact original inventory; don't touch any unrelated entries.
        need({v.name for v in root.iterdir()}=={"source.wsl","admission.jsonl"},"ROOT_INVENTORY")
        STAGE="JOURNAL"
        with existing_file(api,journal_path,sid,volume,JOURNAL_ID,write=True) as (journal,guard_journal,initial_size):
            need(initial_size==len(RESERVED) and journal.read(len(RESERVED)+1)==RESERVED and hashlib.sha256(RESERVED).hexdigest()==JOURNAL_SHA,"JOURNAL_PIN")
            history=("RESERVED",);committed=RESERVED
            def record(state,extra=None):
                nonlocal history,committed
                fence();need(guard_journal()==len(committed),"JOURNAL_DRIFT")
                journal.seek(0);need(journal.read(len(committed)+1)==committed,"JOURNAL_DRIFT")
                history=p.append_state(history,state)
                row=obs.canonical({"state":state,**(extra or {})})+b"\n"
                journal.seek(0,2);journal.write(row);journal.flush();os.fsync(journal.fileno());committed+=row
                need(guard_journal()==len(committed),"JOURNAL_DRIFT")
            STAGE="SOURCE"
            with existing_file(api,source,sid,volume,SOURCE_ID) as (raw,guard_source,source_size):
                need(source_size==p.ROOTFS_BYTES,"SOURCE_SIZE");source_pin(raw)
                # Complete the inspected derivative in bounded memory FIRST.
                STAGE="TRANSFORM";output=BoundedBuffer();shape=derive(raw,output)
                need(guard_source()==p.ROOTFS_BYTES,"SOURCE_DRIFT")
                source_pin(raw);derived_sha=verify_official_transform(shape,output);fence()
                print(json.dumps({"status":"D3_PUBLIC_TRANSFORM_VERIFIED_IN_MEMORY","derived_sha256":derived_sha,**shape},sort_keys=True),flush=True)
                # No second RESERVED; first new durable object is the inspected derivative.
                need({v.name for v in root.iterdir()}=={"source.wsl","admission.jsonl"} and old.registry(env)==reg_before and old.names(env)==(before,default),"RESUME_DRIFT")
                STAGE="DERIVED_CREATE"
                with old.private_file(api,derived_path,sid,volume) as derived:
                    output.seek(0)
                    while b:=output.read(1024*1024):derived.write(b)
                    derived.flush();os.fsync(derived.fileno())
                    derived_meta=old.open_metadata(api,derived,volume)
                    need(0<derived_meta[1]<=MAX_DERIVED and old.digest(derived)==derived_sha,"DERIVED_PIN")
                output.close()
            STAGE="ROOTFS_VERIFIED";record("ROOTFS_VERIFIED",{"source_sha256":p.ROOTFS_SHA,"derived_sha256":derived_sha})
            STAGE="INSTANCE_CREATE";api.create_directory(instance,sid)
            with api.hold(instance,"DIRECTORY_ACL") as q:
                instance_entry=store._directory(api,q,sid,volume,private=True)
                need(not list(instance.iterdir()),"INSTANCE_NOT_EMPTY")
            q=api.open(str(derived_path),0x20080,1,None,3,0x00200080,None)
            need(q not in (None,api.invalid),"DERIVED_HANDLE")
            try:
                def derivative_fence():
                    meta=api.metadata(q)
                    need((fs.metadata(meta,directory=False,volume=volume),meta["size"])==derived_meta,"DERIVED_CHANGED")
                    api.object_integrity(q);store.verify_acl(api.read_acl(q),sid,"database")
                derivative_fence()
                with open(derived_path,"rb") as f:
                    need(old.open_metadata(api,f,volume)==derived_meta and old.digest(f)==derived_sha and old.open_metadata(api,f,volume)==derived_meta,"DERIVED_CHANGED")
                derivative_fence();need(old.names(env)==(before,default) and old.registry(env)==reg_before,"DISTRO_DRIFT")
                STAGE="IMPORT_ADMITTED";record("IMPORT_ADMITTED")
                old.run([old.WSL,"--import",p.NAME,str(instance),str(derived_path),"--version","2"],env,timeout=480);derivative_fence()
            finally:need(api.close(q),"DERIVED_HANDLE")
            STAGE="IMPORT_OBSERVED";after,new_default=old.names(env,new=True);p.after_gate(before,default,after,new_default)
            new_key=old.registry_after(reg_before,old.registry(env),instance)
            old.stopped(env,after);disk=old.disk_image(api,instance,sid,volume,instance_entry)
            record("IMPORT_OBSERVED");need(old.registry_after(reg_before,old.registry(env),instance)==new_key,"REG_NEW_DRIFT");fence()
            STAGE="BOOTSTRAP";need(old.run(old.explicit_command("root"),env,data=BOOT,timeout=120)==b"D3_NEW_DISTRO_CONFIGURED\n","BOOTSTRAP_OUTPUT")
            need(old.registry_after(reg_before,old.registry(env),instance)==new_key,"REG_NEW_DRIFT")
            old.run([old.WSL,"--terminate",p.NAME],env,timeout=60)
            old.stopped(env,after);old.disk_image(api,instance,sid,volume,instance_entry,disk)
            need(old.registry_after(reg_before,old.registry(env),instance)==new_key,"REG_NEW_DRIFT")
            STAGE="READBACK";need(old.run(old.explicit_command(None),env,data=READBACK,timeout=120)==b"D3_NEW_DISTRO_READBACK\n","READBACK_OUTPUT")
            need(old.registry_after(reg_before,old.registry(env),instance)==new_key,"REG_NEW_DRIFT")
            old.run([old.WSL,"--terminate",p.NAME],env,timeout=60)
            old.stopped(env,after);old.disk_image(api,instance,sid,volume,instance_entry,disk)
            p.after_gate(before,default,*old.names(env,new=True))
            need(old.registry_after(reg_before,old.registry(env),instance)==new_key,"REG_NEW_DRIFT")
            record("NEW_DISTRO_CONFIGURED")
            return {"status":"D3_DEBIAN_RESERVED_CONTINUATION_CONFIGURED","source_sha256":p.ROOTFS_SHA,"derived_sha256":derived_sha,
                    "source_downloads":0,"new_reserved_records":0,"import_admitted_once":True,"historical_default_unchanged_proven":False,
                    "current_pre_resume_default_unchanged":True,"new_user_verified":True,"runtime_ready":False,"heldout_allowed":False,
                    "paid_usd":0,**shape}
