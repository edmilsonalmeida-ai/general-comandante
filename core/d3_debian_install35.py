"""Fixed one-shot Debian LAB registration candidate; no runtime/model/heldout."""
from contextlib import ExitStack, contextmanager
import hashlib, http.client, io, json, os, pathlib, re, shutil, ssl, subprocess, sys, tarfile, time
from core import p2_windows_store35 as store
from core import p2_windows_filesystem35 as fs
from core import d3_debian_install_policy as p

CONFIG=b"[automount]\nenabled=false\nmountFsTab=false\n[interop]\nenabled=false\nappendWindowsPath=false\n[boot]\nsystemd=false\n"
FINAL_CONFIG=CONFIG+b"[user]\ndefault=general-d3\n"
CONFIG_NAMES=frozenset(("etc/wsl.conf","etc/wsl-distribution.conf"))
MAX_DERIVED=p.MAX_EXPANDED+128*2**20
WSL=r"C:\Windows\System32\wsl.exe"
WORKFLOW=".github/workflows/general35-d3-debian-install-lab.yml"
EXPECTED={"RUNNER_NAME":"GENERAL-LAB-WINDOWS","RUNNER_OS":"Windows","RUNNER_ARCH":"X64",
 "GITHUB_ACTIONS":"true","GITHUB_ACTOR":"edmilsonalmeida-ai","GITHUB_ACTOR_ID":"334182461",
 "GITHUB_TRIGGERING_ACTOR":"edmilsonalmeida-ai","GITHUB_REPOSITORY_OWNER":"edmilsonalmeida-ai",
 "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante","GITHUB_REPOSITORY_ID":"1389293938",
 "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1",
 "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/"+WORKFLOW+"@refs/heads/main"}
SAFE_ENV=frozenset(("SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA","TEMP","TMP","USERNAME","COMPUTERNAME"))
def need(ok, reason="STOP"):
    if not ok: raise ValueError(reason)
def environment(env):
    need(all(env.get(k)==v for k,v in EXPECTED.items()) and env.get("RUNNER_DEBUG")!="1")
    sha=env.get("GITHUB_SHA",""); run=env.get("GITHUB_RUN_ID","")
    need(re.fullmatch("[0-9a-f]{40}",sha) and env.get("GITHUB_WORKFLOW_SHA")==sha and re.fullmatch("[1-9][0-9]{0,19}",run))
    need(env.get("SystemRoot","").casefold()==r"c:\windows")
    result={k:v for k,v in env.items() if k.upper() in SAFE_ENV}
    result["PATH"]=r"C:\Windows\System32"
    return result

def derived_rootfs(source,output):
    """Known pinned source is verified again by native caller. Never extract to Windows."""
    source.seek(0); p.inspect_rootfs(source); source.seek(0)
    with tarfile.open(fileobj=source,mode="r:*") as original:
        rows={}
        root_seen=False
        for entry in original:
            name=p.archive_name(entry.name)
            need(not entry.name.startswith("/") and not entry.sparse,"TAR_SHAPE")
            need(not set(entry.pax_headers)-{"path","mtime","uid","gid","size","uname","gname","atime","ctime"},"TAR_EXTENDED_METADATA")
            if not name:
                need(not root_seen and entry.isdir(),"TAR_ROOT_DUPLICATE")
                root_seen=True;continue
            need(name not in rows,"TAR_DUPLICATE")
            rows[name]=entry
        need("etc" in rows and rows["etc"].isdir(),"TAR_ETC")
        for name,entry in rows.items():
            for j in range(1,len(name.split("/"))):
                parent="/".join(name.split("/")[:j])
                need(parent not in rows or rows[parent].isdir(),"TAR_ANCESTOR_LINK")
            if name in CONFIG_NAMES:need(entry.isreg(),"TAR_CONFIG_LINK")
            if entry.islnk():
                need(not entry.linkname.startswith("/") and ".." not in entry.linkname.split("/"),"TAR_HARDLINK_PATH")
                target=p.target_name(name,entry.linkname,hard=True)
                need(target in rows and rows[target].isreg() and target not in CONFIG_NAMES,"TAR_HARDLINK")
        with tarfile.open(fileobj=output,mode="w",format=tarfile.PAX_FORMAT) as result:
            for entry in original.getmembers():
                name=p.archive_name(entry.name)
                if name in CONFIG_NAMES:continue
                # Retain exact original filesystem metadata, including safe tar PAX fields.
                if entry.isreg():
                    with original.extractfile(entry) as raw:result.addfile(entry,raw)
                else:result.addfile(entry)
                need(output.tell()<=MAX_DERIVED,"TAR_DERIVED_BOUND")
            cfg=tarfile.TarInfo("etc/wsl.conf")
            cfg.mode=0o644;cfg.uid=cfg.gid=0;cfg.size=len(CONFIG)
            result.addfile(cfg,io.BytesIO(CONFIG))
    need(output.tell()<=MAX_DERIVED,"TAR_DERIVED_BOUND")
    output.flush();output.seek(0)
    p.inspect_rootfs(output);output.seek(0)
    with tarfile.open(fileobj=output,mode="r:") as check:
        need(check.extractfile("etc/wsl.conf").read()==CONFIG and not any(p.archive_name(x.name)=="etc/wsl-distribution.conf" for x in check),"CONFIG_DERIVATION")
    output.seek(0)

def rootfs_download(out):
    # Fixed official host/path, HTTPS verify, no proxy/redirect/auth/retry.
    host="salsa.debian.org"; path=p.ROOTFS_URL.split(host,1)[1]
    need(not ({"SSLKEYLOGFILE","SSL_CERT_FILE","SSL_CERT_DIR"} & {k.upper() for k in os.environ}),"TLS_ENV")
    context=ssl.create_default_context()
    need(context.check_hostname is True and context.verify_mode==ssl.CERT_REQUIRED and not context.keylog_filename,"TLS_CONTEXT")
    c=http.client.HTTPSConnection(host,timeout=20,context=context)
    try:
        c.request("GET",path,headers={"Accept-Encoding":"identity","User-Agent":"GENERAL-D3-LAB-public-rootfs"})
        r=c.getresponse()
        need(r.status==200 and r.getheader("Content-Length")==str(p.ROOTFS_BYTES)
             and r.getheader("Content-Encoding") in (None,"identity"),"ROOTFS_HTTP")
        n=0; h=hashlib.sha256();deadline=time.monotonic()+180
        while True:
            need(time.monotonic()<deadline,"ROOTFS_TIMEOUT")
            b=r.read(1024*1024)
            if not b:break
            n+=len(b);need(n<=p.ROOTFS_BYTES,"ROOTFS_SIZE");h.update(b);out.write(b)
        need(n==p.ROOTFS_BYTES and h.hexdigest()==p.ROOTFS_SHA,"ROOTFS_PIN")
        out.flush();os.fsync(out.fileno());out.seek(0);p.verify_rootfs(out)
    finally:c.close()

def run(args,env,*,data=None,timeout=60):
    need(type(args) is list and args and args[0]==WSL)
    r=subprocess.run(args,env=env,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False,cwd=r"C:\Windows\System32")
    need(r.returncode==0 and len(r.stdout)<=131072 and len(r.stderr)<=131072,"WSL_COMMAND")
    # WSL writes legitimate lifecycle notices; never log raw output. Callers pin expected output.
    return r.stdout

def wsl2_row(raw,names):
    need(names.count(p.NAME)==1,"WSL_NEW_NAME")
    matched=[]
    for line in p.decode_wsl(raw).splitlines():
        line=line.lstrip()
        if line.startswith("*"):line=line[1:].lstrip()
        if line.startswith(p.NAME) and len(line)>len(p.NAME) and line[len(p.NAME)].isspace():
            matched.append(line[len(p.NAME):].split())
    need(len(matched)==1 and len(matched[0])>=2 and matched[0][-1]=="2","WSL_NEW_VERSION")

def names(env,*,new=False):
    before=p.inventory(run([WSL,"--list","--quiet"],env))
    verbose=run([WSL,"--list","--verbose"],env)
    if new:wsl2_row(verbose,before)
    return before,p.default_name(verbose,before)

GUID=re.compile(r"\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}\Z")
def registry(env):
    """Read metadata only in current user's Lxss registry, never contents or credential."""
    import winreg
    rows={}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Lxss",0,
                        winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as root:
        default,kind=winreg.QueryValueEx(root,"DefaultDistribution")
        need(kind==winreg.REG_SZ and type(default) is str and GUID.fullmatch(default),"REG_DEFAULT")
        count,_,_=winreg.QueryInfoKey(root);need(0<count<=100,"REG_COUNT")
        for i in range(count):
            key=winreg.EnumKey(root,i)
            need(GUID.fullmatch(key) and key.lower() not in rows,"REG_GUID")
            with winreg.OpenKey(root,key,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as sub:
                name,nt=winreg.QueryValueEx(sub,"DistributionName")
                version,vt=winreg.QueryValueEx(sub,"Version")
                base,bt=winreg.QueryValueEx(sub,"BasePath")
                need(nt==winreg.REG_SZ and vt==winreg.REG_DWORD and bt==winreg.REG_SZ,"REG_TYPES")
                need(type(name) is str and 0<len(name)<=128 and name.isprintable() and type(version) is int and version in (1,2)
                     and type(base) is str and 0<len(base)<=32767 and "\0" not in base,"REG_VALUE")
                rows[key.lower()]=(name,version,base)
        need(winreg.QueryInfoKey(root)[0]==count,"REG_DRIFT")
    default=default.lower()
    need(default in rows and len({v[0].casefold() for v in rows.values()})==len(rows),"REG_NAMES")
    return default,rows

def canonical_base(raw,instance):
    need(type(raw) is str and raw.isascii() and "/" not in raw,"REG_BASE")
    if raw.startswith("\\\\?\\"):raw=raw[4:]
    target=pathlib.PureWindowsPath(raw)
    need(target.is_absolute() and target.drive.casefold()=="c:" and all(
        x not in (".","..") and not x.endswith(("."," ")) and ":" not in x for x in target.parts[1:]),"REG_BASE")
    # No trailing separator or spelling normalized away by PureWindowsPath.
    need(str(target).casefold()==raw.casefold()==str(instance).casefold(),"REG_BASE")

def registry_before(snapshot,names,default):
    key,rows=snapshot
    need(set(v[0] for v in rows.values())==set(names) and rows[key][0]==default,"REG_INVENTORY")
    need(all(v[0].casefold()!=p.NAME.casefold() for v in rows.values()),"REG_ALREADY_PRESENT")

def registry_after(old,new,instance):
    default,rows=old;current,after=new
    need(default==current and len(after)==len(rows)+1 and all(after.get(key)==value for key,value in rows.items()),"REG_DRIFT")
    added=set(after)-set(rows);need(len(added)==1,"REG_NEW_KEY")
    key=next(iter(added));name,version,base=after[key]
    need(name==p.NAME and type(version) is int and version==2,"REG_NEW_VERSION")
    canonical_base(base,instance)
    return key

def stopped(env,known):
    raw=run([WSL,"--list","--running","--quiet"],env)
    active=() if not raw or not p.decode_wsl(raw).strip() else p.inventory(raw)
    need(set(active)<=set(known) and p.NAME not in active,"DISTRO_NOT_STOPPED")

def disk_image(api,instance,sid,volume,prior_instance,prior_disk=None):
    # Must be observed only while the new WSL distro is stopped. No VHDX read.
    with api.hold(instance,"DIRECTORY_ACL") as h:
        need(store._directory(api,h,sid,volume,private=True)==prior_instance,"INSTANCE_DRIFT")
        need({entry.name for entry in instance.iterdir()}=={"ext4.vhdx"},"INSTANCE_INVENTORY")
        with api.hold(instance/"ext4.vhdx","FILE_ACL") as v:
            meta=api.metadata(v);identity=fs.metadata(meta,directory=False,volume=volume)
            need(meta["size"]>0,"VHDX_EMPTY")
            api.object_integrity(v)
            row=api.read_acl(v)
            # Explicit protected or exact safely inherited DACL; no other SID.
            store.verify_acl(row,sid,"database" if row["protected"] else "rollback")
            if prior_disk is not None:need((identity,row)==prior_disk,"VHDX_DRIFT")
            return identity,row

def explicit_command(user):
    need(user in (None,"root"))
    return [WSL,"--distribution",p.NAME]+([] if user is None else ["--user",user])+["--cd","/","--exec","/usr/bin/env","-i","PATH=/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL=C","/bin/sh","-s"]
# No reads of Windows host mounts. Reject Windows drives and interop if present.
COMMON=b"""set -eu
test -r /etc/os-release
. /etc/os-release
test "$ID:$VERSION_ID" = debian:13
test -r /proc/self/mountinfo
reject_match() {
  if grep -Eq "$1" /proc/self/mountinfo; then exit 31; else test "$?" = 1; fi
}
reject_match ' - (drvfs|9p) [^ ]*([A-Za-z]:|drvfs|aname=drvfs)'
reject_match ' /mnt/[a-zA-Z](/| )'
test ! -e /proc/sys/fs/binfmt_misc/WSLInterop
"""
BOOT=COMMON+b"""test "$(id -u)" = 0
test -f /etc/wsl.conf && test ! -L /etc/wsl.conf
test ! -e /etc/wsl-distribution.conf
test "$(cat /etc/wsl.conf)" = "$(printf '%s' '[automount]
enabled=false
mountFsTab=false
[interop]
enabled=false
appendWindowsPath=false
[boot]
systemd=false')"
absent_entry() { if getent "$1" "$2" >/dev/null; then exit 32; else test "$?" = 2; fi; }
absent_entry passwd general-d3
absent_entry passwd 35035
absent_entry group general-d3
absent_entry group 35035
test ! -e /home/general-d3
groupadd --gid 35035 general-d3
useradd --uid 35035 --gid 35035 --create-home --home-dir /home/general-d3 --shell /bin/sh --password '!' general-d3
chmod 0700 /home/general-d3
test "$(id -G general-d3)" = 35035
test "$(getent shadow general-d3 | cut -d: -f2)" = '!'
printf '%s\\n' '[user]' 'default=general-d3' >> /etc/wsl.conf
printf 'D3_NEW_DISTRO_CONFIGURED\\n'
"""
READBACK=COMMON+b"""test "$(id -u):$(id -g):$(id -G)" = 35035:35035:35035
test "$(id -un)" = general-d3
test "$(stat -c '%u:%g:%a' /home/general-d3)" = 35035:35035:700
test "$(cat /etc/wsl.conf)" = "$(printf '%s' '[automount]
enabled=false
mountFsTab=false
[interop]
enabled=false
appendWindowsPath=false
[boot]
systemd=false
[user]
default=general-d3')"
printf 'D3_NEW_DISTRO_READBACK\\n'
"""

@contextmanager
def private_file(api,path,sid,volume):
    import msvcrt
    identity=api.create_database(path,sid,volume)
    with open(path,"r+b") as f:
        h=msvcrt.get_osfhandle(f.fileno())
        def verify():
            need(fs.metadata(api.metadata(h),directory=False,volume=volume)==identity,"FILE_ID")
            api.object_integrity(h);store.verify_acl(api.read_acl(h),sid,"database")
        verify();yield f;f.flush();os.fsync(f.fileno());verify()

def open_metadata(api,file,volume):
    import msvcrt
    meta=api.metadata(msvcrt.get_osfhandle(file.fileno()))
    ident=fs.metadata(meta,directory=False,volume=volume)
    return ident,meta["size"]

def digest(file):
    file.seek(0); h=hashlib.sha256()
    while b:=file.read(1024*1024):h.update(b)
    file.seek(0);return h.hexdigest()

def native():
    need(sys.platform=="win32" and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
    env=environment(os.environ); wsl=pathlib.Path(WSL)
    need(wsl.is_file() and wsl.resolve(strict=True)==wsl,"WSL_EXE")
    before,default=names(env);p.before_gate(before,default)
    reg_before=registry(env);registry_before(reg_before,before,default)
    api=store.Native();token=api.token();sid=store.owner(token);integrity=api.process_integrity()
    local=api.local();root,source,instance=map(pathlib.Path,p.target_paths(str(local)))
    p.disk_gate(shutil.disk_usage(local).free)
    need(len(str(root/"derived.tar"))<248,"PATH_LENGTH")
    with ExitStack() as stack:
        references=[];volume=None
        for path in [*reversed(local.parents),local]:
            options={"root":path==pathlib.Path(local.anchor),"local":path==local}
            h=stack.enter_context(api.hold(path,"PATH"))
            entry=store._directory(api,h,sid,volume,**options);volume=entry[0][0]
            references.append((h,entry,options))
        need(len({entry[0] for _,entry,_ in references})==len(references),"PATH_IDS")
        # Root existence is durable one-shot fence; no retry or deletion after this.
        api.create_directory(root,sid)
        h=stack.enter_context(api.hold(root,"DIRECTORY_ACL"))
        entry=store._directory(api,h,sid,volume,private=True)
        references.append((h,entry,{"private":True}))
        need(len({v[1][0] for v in references})==len(references),"PATH_IDS")
        def fence():
            need(api.token()==token and api.process_integrity()==integrity,"TOKEN_CHANGED")
            for handle,entry,opts in references:
                need(store._directory(api,handle,sid,volume,**opts)==entry,"PATH_CHANGED")
        history=()
        with private_file(api,root/"admission.jsonl",sid,volume) as journal:
            def record(state,extra=None):
                nonlocal history
                fence();history=p.append_state(history,state)
                row={"state":state,**(extra or {})}
                journal.seek(0,2);journal.write((json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode("ascii"))
                journal.flush();os.fsync(journal.fileno())
            record("RESERVED")
            with private_file(api,source,sid,volume) as raw:
                rootfs_download(raw)
                with private_file(api,root/"derived.tar",sid,volume) as derived:
                    derived_rootfs(raw,derived);derived_sha=digest(derived)
                    derived.flush();os.fsync(derived.fileno())
                    derived_meta=open_metadata(api,derived,volume)
                    need(0<derived_meta[1]<=MAX_DERIVED,"DERIVED_SIZE")
            record("ROOTFS_VERIFIED",{"source_sha256":p.ROOTFS_SHA,"derived_sha256":derived_sha})
            api.create_directory(instance,sid)
            with api.hold(instance,"DIRECTORY_ACL") as q:
                instance_entry=store._directory(api,q,sid,volume,private=True)
                need(not list(instance.iterdir()),"INSTANCE_NOT_EMPTY")
            # Retain read/no-delete fence on verified derivative through import.
            q=api.open(str(root/"derived.tar"),0x20080,1,None,3,0x00200080,None)
            need(q not in (None,api.invalid),"DERIVED_HANDLE")
            try:
                def derivative_fence():
                    meta=api.metadata(q)
                    need((fs.metadata(meta,directory=False,volume=volume),meta["size"])==derived_meta,"DERIVED_CHANGED")
                    api.object_integrity(q);store.verify_acl(api.read_acl(q),sid,"database")
                derivative_fence()
                with open(root/"derived.tar","rb") as f:
                    need(open_metadata(api,f,volume)==derived_meta and digest(f)==derived_sha
                         and open_metadata(api,f,volume)==derived_meta,"DERIVED_CHANGED")
                derivative_fence()
                need(names(env)==(before,default) and registry(env)==reg_before,"DISTRO_DRIFT")
                record("IMPORT_ADMITTED")
                run([WSL,"--import",p.NAME,str(instance),str(root/"derived.tar"),"--version","2"],env,timeout=480)
                derivative_fence()
            finally:need(api.close(q),"DERIVED_HANDLE")
            after,new_default=names(env,new=True);p.after_gate(before,default,after,new_default)
            reg_import=registry(env);new_key=registry_after(reg_before,reg_import,instance)
            stopped(env,after)
            disk=disk_image(api,instance,sid,volume,instance_entry)
            record("IMPORT_OBSERVED")
            # Only the newly observed fixed distro, explicit root and fixed script.
            need(registry_after(reg_before,registry(env),instance)==new_key,"REG_NEW_DRIFT")
            fence()
            output=run(explicit_command("root"),env,data=BOOT,timeout=120)
            need(output==b"D3_NEW_DISTRO_CONFIGURED\n","BOOTSTRAP_OUTPUT")
            need(registry_after(reg_before,registry(env),instance)==new_key,"REG_NEW_DRIFT")
            run([WSL,"--terminate",p.NAME],env,timeout=60)
            stopped(env,after)
            disk_image(api,instance,sid,volume,instance_entry,disk)
            need(registry_after(reg_before,registry(env),instance)==new_key,"REG_NEW_DRIFT")
            need(run(explicit_command(None),env,data=READBACK,timeout=120)==b"D3_NEW_DISTRO_READBACK\n","READBACK_OUTPUT")
            need(registry_after(reg_before,registry(env),instance)==new_key,"REG_NEW_DRIFT")
            run([WSL,"--terminate",p.NAME],env,timeout=60)
            stopped(env,after)
            disk_image(api,instance,sid,volume,instance_entry,disk)
            p.after_gate(before,default,*names(env,new=True))
            need(registry_after(reg_before,registry(env),instance)==new_key,"REG_NEW_DRIFT")
            record("NEW_DISTRO_CONFIGURED")
            print(json.dumps({"status":"D3_DEBIAN_ISOLATED_IMPORT_CONFIGURED","source_sha256":p.ROOTFS_SHA,
                 "derived_sha256":derived_sha,"new_user_verified":True,"existing_distro_names_default_unchanged":True,
                 "runtime_ready":False,"model_downloaded":False,"heldout_allowed":False,"paid_usd":0},sort_keys=True))
if __name__=="__main__":
    try:native()
    except BaseException:
        # Preserve all partial state; no raw exception, deletion, unregister or retry.
        print("D3_DEBIAN_INSTALL_STOP_PRESERVE",file=sys.stderr);sys.exit(1)
