"""Read-only public WSL readiness. No model, download, private data or mutation."""
import ctypes as C,ctypes.util,errno,hashlib,json,os,pathlib,pwd,re,stat,subprocess,sys
SYSTEM=pathlib.Path('/usr/lib/x86_64-linux-gnu')
RUNNER_SHA='116534407ca368680eff006fd617913ea66347ec9f706b55ee6f761f66617564'
RESTORE_SHA='c007d54acc27dbd28dc6a875d5007841b6eb631afab3b43d36b85183083e24de'
ELF_SHA='a913e82a4c729a260e93f906d8e23c31612015a057fc39f876ae204a5d8787be'
DEPS={
'ld-linux-x86-64.so.2':'b2df024c2ba0a5885e975534a53531a4af5294a1427deb5518ceea2280e8fdd5',
'libc.so.6':'c66a84daaeb6dc9e981282f22685037ba36914860f749c45dff6ab4273f4ffde',
'libcrypto.so.3':'95b6c56e628dbd98abd9b4a3c1b1e9784352d9209a05d29eb31e11aeb20178ab',
'libgcc_s.so.1':'30c61ab012a4241bed033725a09b61f5fdd3bb7df95ee852d0b096520524c7af',
'libgomp.so.1':'6456b504ac347bd50c419667440b691f6966ad8aff5309d2f06c977fe2f9debe',
'libm.so.6':'6d567d53e895273ca14a1f9dc164fc6c8d39aed2f60aa46a733c2784228915f3',
'libssl.so.3':'3a1d053113aa86882196c6d649222261e2e12cb5bc279a434952124cc4fcff20',
'libstdc++.so.6':'972bb2a18b71140dab0240f8a1f68ab3fb1d56bcd4c4f824a91b70888faf5a00',
'libz.so.1':'6c13931760210e8b391b63a337dfe4071346c4ad6e3827694edb7b6989bb16dd',
'libzstd.so.1':'2b6086dc619ad12d716a5a6a6cec162b7ff9a71bd772b1d07b51751c503afefd'}
DENY='socket socketpair connect bind listen accept accept4 sendto recvfrom sendmsg recvmsg sendmmsg recvmmsg shutdown getsockname getpeername getsockopt setsockopt io_uring_setup io_uring_enter io_uring_register bpf ptrace process_vm_readv process_vm_writev pidfd_getfd open_by_handle_at name_to_handle_at mount umount2 move_mount fsopen fsconfig fsmount open_tree mount_setattr setns unshare pivot_root chroot'.split()
def require(ok):
    if not ok:raise ValueError('PREFLIGHT_STOP')
def trusted_file(path,expected_dir,require_no_capability=False):
    try:
        # Only direct files in these fixed system directories. Resolve symlinked
        # library aliases to a trusted sibling, never a user-controlled target.
        require(path.is_absolute() and path.parent==expected_dir and expected_dir.resolve(strict=True)==expected_dir)
        p=path.resolve(strict=True);require(p.parent==expected_dir)
        for d in (expected_dir,*expected_dir.parents):
            s=d.lstat();require(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022)
        s=p.lstat()
        require(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&(0o022|stat.S_ISUID|stat.S_ISGID))
        if require_no_capability:
            try:
                os.getxattr(p,'security.capability',follow_symlinks=False)
                return False  # A present xattr, even empty, is not proof of absence.
            except OSError as exc:
                require(exc.errno==errno.ENODATA)
        return True
    except (OSError,ValueError):return False
def dependency_match(name,expected):
    try:
        require(name in DEPS and expected==DEPS[name])
        p=(SYSTEM/name).resolve(strict=True);require(p.parent==SYSTEM and trusted_file(p,SYSTEM))
        a=p.stat()
        require(a.st_size<16*2**20)
        with p.open('rb') as f:
            b=os.fstat(f.fileno());require((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns))
            h=hashlib.file_digest(f,'sha256').hexdigest()
            c=os.fstat(f.fileno())
        d=p.stat()
        require((b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns)==(c.st_dev,c.st_ino,c.st_size,c.st_mtime_ns)==(d.st_dev,d.st_ino,d.st_size,d.st_mtime_ns))
        return h==expected
    except (OSError,ValueError):return False
def filter_fd():
    lib=C.CDLL(str(SYSTEM/'libseccomp.so.2'),use_errno=True)
    lib.seccomp_init.argtypes=[C.c_uint32];lib.seccomp_init.restype=C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p];lib.seccomp_syscall_resolve_name.restype=C.c_int
    lib.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint];lib.seccomp_rule_add.restype=C.c_int
    lib.seccomp_export_bpf.argtypes=[C.c_void_p,C.c_int];lib.seccomp_export_bpf.restype=C.c_int
    lib.seccomp_release.argtypes=[C.c_void_p];lib.seccomp_arch_native.restype=C.c_uint32
    require(lib.seccomp_arch_native()==0xc000003e)
    ctx=lib.seccomp_init(0x7fff0000);require(ctx)
    fd=os.memfd_create('public-preflight-filter',os.MFD_CLOEXEC)
    try:
        for n in DENY:
            num=lib.seccomp_syscall_resolve_name(n.encode());require(num>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,num,0)==0)
        require(lib.seccomp_export_bpf(ctx,fd)==0);os.lseek(fd,0,0);return fd
    except BaseException:os.close(fd);raise
    finally:lib.seccomp_release(ctx)
CHILD="""import ctypes as C,errno,os,socket
assert set(os.environ)<= {'LC_ALL','PWD','PATH'} and os.environ.get('LC_ALL')=='C'
for p in ('/home','/mnt','/workspace','/etc','/proc','/sys','/dev','/run'):assert not os.path.exists(p)
for f in (lambda:socket.socket(socket.AF_INET),lambda:socket.socket(socket.AF_UNIX),lambda:socket.socketpair()):
 try:f();raise AssertionError('socket allowed')
 except PermissionError as e:assert e.errno==errno.EPERM
lib=C.CDLL(None,use_errno=True);assert lib.syscall(425,1,0)==-1 and C.get_errno()==errno.EPERM
for n in range(3,128):
 try:os.fstat(n)
 except OSError as e:assert e.errno==errno.EBADF
 else:raise AssertionError('unexpected fd')
print('D3_WSL_ISOLATION_PUBLIC_OK')
"""
def isolation():
    fd=None
    try:
        # System directories only; no host profile, WSL home, private repo, data or model.
        fd=filter_fd()
        cmd=['/usr/bin/bwrap','--unshare-user','--unshare-pid','--unshare-ipc','--unshare-uts','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv','--setenv','LC_ALL','C','--setenv','PATH','/usr/bin',
             '--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64','--seccomp',str(fd),'--chdir','/','--','/usr/bin/python3','-I','-B','-S','-c',CHILD]
        p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,pass_fds=(fd,),timeout=15,env={'LC_ALL':'C','PATH':'/usr/bin'})
        return p.returncode==0 and p.stdout==b'D3_WSL_ISOLATION_PUBLIC_OK\n' and not p.stderr
    except (OSError,ValueError,subprocess.TimeoutExpired):return False
    finally:
        if fd is not None:os.close(fd)
def ubuntu_2404(raw):
    require(type(raw) is str and 0<len(raw)<=4096)
    lines=raw.splitlines()
    ids=[x for x in lines if x.startswith('ID=')]
    versions=[x for x in lines if x.startswith('VERSION_ID=')]
    return ids in (['ID=ubuntu'],['ID="ubuntu"']) and versions in (['VERSION_ID=24.04'],['VERSION_ID="24.04"'])
def observe():
    require(sys.platform=='linux' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
    require(os.getuid()!=0 and os.geteuid()==os.getuid() and pwd.getpwuid(os.getuid()).pw_name=='user')
    release=pathlib.Path('/proc/sys/kernel/osrelease').read_text('ascii').lower();require('microsoft' in release and os.uname().machine=='x86_64')
    require(ubuntu_2404(pathlib.Path('/etc/os-release').read_text('utf-8')))
    version=sys.version_info>=(3,11)
    cpu=len(os.sched_getaffinity(0))>=2
    bwrap=trusted_file(pathlib.Path('/usr/bin/bwrap'),pathlib.Path('/usr/bin'),require_no_capability=True);readelf=trusted_file(pathlib.Path('/usr/bin/readelf'),pathlib.Path('/usr/bin'))
    seccomp=trusted_file(SYSTEM/'libseccomp.so.2',SYSTEM)
    matches=sum(dependency_match(n,h) for n,h in DEPS.items())
    isolated=isolation() if version and bwrap and seccomp else False
    return result(version,cpu,bwrap,readelf,seccomp,matches,isolated)
def result(version,cpu,bwrap,readelf,seccomp,matches,isolated):
    require(all(type(x) is bool for x in (version,cpu,bwrap,readelf,seccomp,isolated)) and type(matches) is int and 0<=matches<=len(DEPS))
    require(not isolated or (version and bwrap and seccomp))
    return dict(status='D3_WSL_PUBLIC_PREFLIGHT_ONLY',wsl_identity_verified=True,python_supported=version,cpu_two_available=cpu,
                bwrap_available=bwrap,readelf_available=readelf,seccomp_available=seccomp,
                system_dependencies_matching=matches,system_dependencies_expected=len(DEPS),
                frozen_system_compatible=matches==len(DEPS),isolation_verified=isolated,
                prerequisites_match=all((version,cpu,bwrap,readelf,seccomp,isolated,matches==len(DEPS))),
                frozen_runner_sha256=RUNNER_SHA,frozen_restore_sha256=RESTORE_SHA,frozen_elf_manifest_sha256=ELF_SHA,
                canary_allowed=False,heldout_allowed=False,model_downloaded=False,provider_calls=0,paid_usd=0,operational_go=False)
def main():
    try:print(json.dumps(observe(),sort_keys=True,separators=(',',':')),flush=True)
    except BaseException:print('D3_WSL_PUBLIC_PREFLIGHT_STOP_IDENTITY_OR_RUNTIME',flush=True);return 1
    return 0
if __name__=='__main__':sys.exit(main())
