"""Pure fixed-scope policy for proposed isolated Debian LAB registration.
No Windows/WSL commands, downloads, filesystem writes or model execution.
"""
import hashlib,io,pathlib,re,stat,tarfile
NAME='GENERAL-D3-DEBIAN13-LAB'
USER='general-d3'
ROOTFS_URL='https://salsa.debian.org/debian/WSL/-/jobs/9606244/artifacts/raw/Debian_WSL_AMD64_v1.26.0.0.wsl'
ROOTFS_BYTES=89228801
ROOTFS_SHA='5ec7dc68216e75d1d4d4761474e99d8461a98d316537110314b137122a879e0f'
MIN_FREE=8*2**30
MAX_MEMBERS=200000
MAX_EXPANDED=2*2**30
STATES=('RESERVED','ROOTFS_VERIFIED','IMPORT_ADMITTED','IMPORT_OBSERVED','NEW_DISTRO_CONFIGURED','READY_PUBLIC')
def require(ok,reason):
    if not ok:raise ValueError(reason)
def decode_wsl(raw):
    require(type(raw) is bytes and 0<len(raw)<=131072,'WSL_OUTPUT_BOUND')
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')):text=raw.decode('utf-16')
    elif b'\0' in raw:
        require(len(raw)%2==0,'WSL_ENCODING');text=raw.decode('utf-16-le')
    else:text=raw.decode('utf-8-sig')
    require('\0' not in text,'WSL_NUL')
    return text
def inventory(raw):
    names=[v.strip() for v in decode_wsl(raw).splitlines() if v.strip()]
    require(0<len(names)<=100 and all(0<len(n)<=128 and n.isprintable() for n in names),'WSL_INVENTORY')
    require(len({n.casefold() for n in names})==len(names),'WSL_DUPLICATE')
    return tuple(names)
def default_name(raw,names):
    stars=[line.lstrip()[1:].lstrip() for line in decode_wsl(raw).splitlines() if line.lstrip().startswith('*')]
    require(len(stars)==1,'WSL_DEFAULT')
    matches=[n for n in names if stars[0].startswith(n) and len(stars[0])>len(n) and stars[0][len(n)].isspace()]
    require(matches,'WSL_DEFAULT_UNKNOWN')
    n=max(matches,key=len)
    require(len([x for x in matches if len(x)==len(n)])==1,'WSL_DEFAULT_AMBIGUOUS')
    return n
def before_gate(names,default):
    require(type(names) is tuple and default in names and all(n.casefold()!=NAME.casefold() for n in names),'DISTRO_ALREADY_PRESENT')
def after_gate(before,default,after,new_default):
    before_gate(before,default)
    require(type(after) is tuple and len(after)==len(before)+1 and set(after)==set(before)|{NAME} and new_default==default,'EXISTING_DISTRO_DRIFT')
def target_paths(localappdata):
    require(type(localappdata) is str and localappdata.isascii() and '\0' not in localappdata,'PATH_SHAPE')
    p=pathlib.PureWindowsPath(localappdata)
    require(p.is_absolute() and p.drive.casefold()=='c:' and all(x not in ('.','..') and not x.endswith(('.', ' ')) and ':' not in x for x in p.parts[1:]),'PATH_SCOPE')
    require(len(p.parts)>=4 and p.parts[-2:].__eq__(('AppData','Local')),'PROFILE_PATH_SHAPE')
    root=p/NAME
    return root,root/'source.wsl',root/'instance'
def disk_gate(free):
    require(type(free) is int and free>=MIN_FREE,'DISK_BUDGET')
def append_state(history,next_state):
    require(type(history) is tuple and history==STATES[:len(history)] and len(history)<len(STATES) and next_state==STATES[len(history)],'STATE_NO_RETRY')
    return (*history,next_state)
def archive_name(value):
    require(type(value) is str and len(value)<=4096 and '\0' not in value and '\\' not in value and ':' not in value,'TAR_NAME')
    parts=[]
    for x in value.split('/'):
        if x in ('','.'):continue
        require(x!='..','TAR_TRAVERSAL')
        parts.append(x)
    return '/'.join(parts)
def target_name(member,link,hard=False):
    require(type(link) is str and len(link)<=4096 and '\0' not in link and '\\' not in link and ':' not in link,'TAR_LINK')
    path=[] if hard or link.startswith('/') else member.split('/')[:-1]
    for x in link.split('/'):
        if x in ('','.'):continue
        if x=='..':
            require(bool(path),'TAR_LINK_ESCAPE');path.pop()
        else:path.append(x)
    return '/'.join(path)
def os_release(raw):
    require(type(raw) is bytes and 0<len(raw)<=4096,'OS_RELEASE_BOUND')
    text=raw.decode('utf-8');ids=[x for x in text.splitlines() if x.startswith('ID=')];versions=[x for x in text.splitlines() if x.startswith('VERSION_ID=')]
    require(ids in (['ID=debian'],['ID="debian"']) and versions in (['VERSION_ID=13'],['VERSION_ID="13"']),'NOT_DEBIAN13')
def inspect_rootfs(fileobj):
    # Read only. Never extract the supplied tar to the current filesystem.
    with tarfile.open(fileobj=fileobj,mode='r:*') as archive:
        members={};links={};total=0;count=0
        for q in archive:
            count+=1;require(count<=MAX_MEMBERS and 0<=q.size<=MAX_EXPANDED,'TAR_BOUND');total+=q.size;require(total<=MAX_EXPANDED,'TAR_EXPANDED_BOUND')
            n=archive_name(q.name)
            if not n:
                require(q.isdir(),'TAR_ROOT');continue
            require(n not in members,'TAR_DUPLICATE')
            require(q.isreg() or q.isdir() or q.issym() or q.islnk(),'TAR_SPECIAL')
            members[n]=q
            if q.issym() or q.islnk():links[n]=target_name(n,q.linkname,hard=q.islnk())
        n='etc/os-release';seen=set()
        while n in links:
            require(n not in seen and len(seen)<8,'TAR_LINK_CYCLE');seen.add(n);n=links[n]
        require(n in members and members[n].isreg() and 0<members[n].size<=4096,'TAR_RELEASE_MISSING')
        with archive.extractfile(members[n]) as f:raw=f.read(4097)
        os_release(raw)
        return dict(debian13=True,members=count,expanded_bytes=total)
def verify_rootfs(fileobj):
    fileobj.seek(0);h=hashlib.sha256();count=0
    while chunk:=fileobj.read(2**20):
        count+=len(chunk);require(count<=ROOTFS_BYTES,'ROOTFS_SIZE');h.update(chunk)
    require(count==ROOTFS_BYTES and h.hexdigest()==ROOTFS_SHA,'ROOTFS_PIN');fileobj.seek(0)
    return inspect_rootfs(fileobj)
