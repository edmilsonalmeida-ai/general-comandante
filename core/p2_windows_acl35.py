"""Read-only GENERAL LAB Windows journal-directory preflight; inactive candidate.

No creation, ACL change, service, user, credentials, database, or network.
A trusted, already-authorized Windows runner invokes native_preflight() before
any journal creation. The evidence excludes privileged admin/SYSTEM compromise,
same-user processes and time-of-check/time-of-use races. No blind retry.
"""
from pathlib import PureWindowsPath
import base64
import json
import ntpath
import re
import sys

JOURNAL = 'p2-gen2-cycle1.sqlite'
TARGETS = (JOURNAL, JOURNAL+'-journal', JOURNAL+'-wal', JOURNAL+'-shm')
SID = re.compile(r'S-1-(?:[0-9]{1,12}-){1,14}[0-9]{1,12}\Z', re.ASCII)
ADMIN = 'S-1-5-32-544'
SYSTEM = 'S-1-5-18'
DIRECTORY = 0x10
REPARSE = 0x400
INHERIT_ONLY = 0x08
OBJECT_INHERIT = 0x01
FILE_GENERIC_READ = 0x120089
FILE_GENERIC_WRITE = 0x120116
FILE_GENERIC_EXECUTE = 0x1200A0
FILE_ALL_ACCESS = 0x1F01FF
# Existing directory: list/traverse, add file, read attributes/DACL, sync.
DIR_REQUIRED = 0x1 | 0x2 | 0x20 | 0x80 | 0x20000 | 0x100000
# New journal/sidecars: read/write/append + delete (SQLite cleanup).
FILE_REQUIRED = FILE_GENERIC_READ | FILE_GENERIC_WRITE | 0x10000
# Only these untrusted ancestor ACE bits are understood to be non-mutating:
# read/list, traverse, read attributes/EA, READ_CONTROL, SYNCHRONIZE,
# GENERIC_READ/GENERIC_EXECUTE. Unknown/generic-all/write/delete rights refuse.
ANCESTOR_READ = 0x1 | 0x8 | 0x20 | 0x80 | 0x20000 | 0x100000 | 0x80000000 | 0x20000000
ACE_FLAGS = 0x1F
MAX_OUTPUT = 131072

def require(ok):
    if not ok:
        raise PermissionError('P2_WINDOWS_ACL_STOP_READ_ONLY')

def strict_path(value):
    require(type(value) is str and len(value) < 240 and re.fullmatch(r'[A-Za-z]:\\[^\x00-\x1f<>:"|?*/]+',value)
            and ntpath.normpath(value).casefold()==value.casefold())
    p=PureWindowsPath(value)
    require(p.is_absolute() and re.fullmatch(r'[A-Za-z]:',p.drive)
            and all(x not in ('.','..') and x and not x.endswith((' ','.')) for x in p.parts[1:]))
    return p

def _samepath(a,b):
    return type(a) is str and a.casefold()==str(b).casefold()

def _sid(value):
    require(type(value) is str and SID.fullmatch(value))
    return value

def _expand_mask(mask):
    # Windows file-object generic mapping. Unknown bits stay present and
    # cannot manufacture a missing specific right.
    for generic, mapped in ((0x80000000, FILE_GENERIC_READ),
                            (0x40000000, FILE_GENERIC_WRITE),
                            (0x20000000, FILE_GENERIC_EXECUTE),
                            (0x10000000, FILE_ALL_ACCESS)):
        if mask & generic:mask=(mask & ~generic)|mapped
    return mask

def _acl(item, trusted, current, leaf):
    require(type(item) is dict and item.keys()=={'path','attributes','owner','dacl_present','aces'})
    require(type(item['attributes']) is int and 0<=item['attributes']<2**32 and
            item['attributes']&DIRECTORY and not item['attributes']&REPARSE)
    require(_sid(item['owner']) in trusted and item['dacl_present'] is True)
    aces=item['aces']
    require(type(aces) is list and 0<len(aces)<=256)
    directory_allow=0; child_allow=0
    for ace in aces:
        require(type(ace) is dict and ace.keys()=={'kind','sid','mask','flags'})
        sid=_sid(ace['sid']); kind=ace['kind']; mask=ace['mask']; flags=ace['flags']
        require(kind in ('allow','deny') and type(mask) is int and 0<=mask<2**32
                and type(flags) is int and flags&~ACE_FLAGS==0)
        rights=_expand_mask(mask)
        if kind=='deny':
            # A deny can target an effective token group, including an unknown
            # SID. For the leaf refuse any applicable relevant deny rather
            # than infer the caller is not a member. Future direct child file
            # inheritance is checked separately below.
            if leaf:
                require(not ((not flags&INHERIT_ONLY and rights&DIR_REQUIRED)
                             or (flags&OBJECT_INHERIT and rights&FILE_REQUIRED)))
            continue
        if sid not in trusted:
            # At leaf, even inherit-only grants can reach the future DB/sidecar;
            # any untrusted ALLOW is unacceptable (including read).
            # At ancestors, ignore only inherited-to-children-only ACEs; each
            # actual descendant is examined separately.
            require(mask==0 or (not leaf and
                    ((flags&INHERIT_ONLY)!=0 or (mask&~ANCESTOR_READ)==0)))
        elif leaf and sid==current:
            if not flags&INHERIT_ONLY:directory_allow|=rights
            if flags&OBJECT_INHERIT:child_allow|=rights
    if leaf:
        require(directory_allow&DIR_REQUIRED==DIR_REQUIRED and child_allow&FILE_REQUIRED==FILE_REQUIRED)

def verify_observation(doc):
    """Validate private native evidence, not caller-submitted authority."""
    require(type(doc) is dict and doc.keys()=={'identity','native_local','env_local','volume',
                                               'dirs','present_targets'})
    sid=_sid(doc['identity'])
    require(sid not in (ADMIN,SYSTEM) and sid.startswith('S-1-5-21-'))
    local=strict_path(doc['native_local'])
    require(_samepath(doc['env_local'],local) and _samepath(str(strict_path(doc['env_local'])),local))
    leaf=local/'GENERAL'
    require(len(str(leaf/('p2-gen2-cycle1.sqlite-journal')))<260)
    vol=doc['volume']
    require(type(vol) is dict and vol.keys()=={'root','type','format','device'} and
            _samepath(vol['root'],local.anchor) and vol['type']=='Fixed' and vol['format']=='NTFS'
            and type(vol['device']) is str and re.fullmatch(r'\\Device\\HarddiskVolume[0-9]+',vol['device'],re.ASCII))
    wanted=list(reversed(leaf.parents))+[leaf]
    dirs=doc['dirs']
    require(type(dirs) is list and len(dirs)==len(wanted))
    trusted={sid,ADMIN,SYSTEM}
    for i,(item,path) in enumerate(zip(dirs,wanted)):
        require(type(item) is dict and _samepath(item.get('path'),path))
        _acl(item,trusted,sid,i==len(wanted)-1)
    # Existing target, including dangling reparse point/sidecar, means STOP.
    # Recovery is a separate read-only procedure; never recreate the journal.
    require(type(doc['present_targets']) is list and doc['present_targets']==[])
    return {'status':'P2_WINDOWS_ACL_PREFLIGHT_MATCH_NOT_CREATION','native_observation_required':True,
            'effective_directory_access_verified':False, 'creation_proven':False,
            'future_file_acl_verified':False, 'existing_target_count':0,
            'directory_count':len(dirs),'writes':0}

# Fixed PowerShell only. No user-provided paths, shell commands or credentials.
# Raw ACL fields remain solely in private subprocess stdout; not printed/logged.
# ACE type must be an ordinary non-callback allow/deny (unknown ACE => stop).
POWERSHELL=r'''
$ErrorActionPreference='Stop'
$id=[Security.Principal.WindowsIdentity]::GetCurrent()
$sid=$id.User.Value
$n=[Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
$e=$env:LOCALAPPDATA
if ([String]::IsNullOrWhiteSpace($n) -or $n -ine $e) { throw 'profile' }
$leaf=[IO.Path]::Combine($n,'GENERAL')
$drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($leaf))
if ($drive.DriveType -ne [IO.DriveType]::Fixed -or $drive.DriveFormat -cne 'NTFS') { throw 'volume' }
# QueryDosDevice is checked separately by Python using built-in Win32 API.
function DirectoryEvidence([string]$p) {
    $item=Microsoft.PowerShell.Management\Get-Item -LiteralPath $p -Force
    if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'directory' }
    $acl=Microsoft.PowerShell.Security\Get-Acl -LiteralPath $p
    $sd=[Security.AccessControl.RawSecurityDescriptor]::new($acl.GetSecurityDescriptorBinaryForm(),0)
    $present=(($sd.ControlFlags -band [Security.AccessControl.ControlFlags]::DiscretionaryAclPresent) -ne 0 -and $null -ne $sd.DiscretionaryAcl)
    if (!$present -or $null -eq $sd.Owner) { throw 'acl' }
    $aces=@()
    foreach ($a in $sd.DiscretionaryAcl) {
        if ($a.GetType() -ne [Security.AccessControl.CommonAce] -or $a.IsCallback) { throw 'ace' }
        if ($a.AceQualifier -eq [Security.AccessControl.AceQualifier]::AccessAllowed -and $a.AceType -eq [Security.AccessControl.AceType]::AccessAllowed) { $kind='allow' }
        elseif ($a.AceQualifier -eq [Security.AccessControl.AceQualifier]::AccessDenied -and $a.AceType -eq [Security.AccessControl.AceType]::AccessDenied) { $kind='deny' }
        else { throw 'ace' }
        $mask=[BitConverter]::ToUInt32([BitConverter]::GetBytes([int]$a.AccessMask),0)
        $aces+=@{kind=$kind;sid=$a.SecurityIdentifier.Value;mask=$mask;flags=[int]$a.AceFlags}
    }
    return @{path=$item.FullName;attributes=[int]$item.Attributes;owner=$sd.Owner.Value;dacl_present=$present;aces=@($aces)}
}
$paths=@();$p=$leaf
while ($p) {$paths+=@($p);$p=[IO.Path]::GetDirectoryName($p)}
[array]::Reverse($paths)
$dirs=@();foreach ($p in $paths) {$dirs+=@(DirectoryEvidence $p)}
$future=@('p2-gen2-cycle1.sqlite','p2-gen2-cycle1.sqlite-journal','p2-gen2-cycle1.sqlite-wal','p2-gen2-cycle1.sqlite-shm')
$present=@(Microsoft.PowerShell.Management\Get-ChildItem -LiteralPath $leaf -Force | Where-Object {$future -icontains $_.Name} | ForEach-Object {$_.Name})
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
@{identity=$sid;native_local=$n;env_local=$e;volume=@{root=$drive.RootDirectory.FullName;type=$drive.DriveType.ToString();format=$drive.DriveFormat};dirs=@($dirs);present_targets=$present} | ConvertTo-Json -Depth 8 -Compress
'''

def _native_device(drive):
    import ctypes
    from ctypes import wintypes
    fn=ctypes.WinDLL('kernel32',use_last_error=True).QueryDosDeviceW
    fn.argtypes=(wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD)
    fn.restype=wintypes.DWORD
    buf=ctypes.create_unicode_buffer(2048)
    n=fn(drive,buf,len(buf))
    require(n>0)
    # Multiple device targets (or truncation) => stop, not guess.
    values=buf[:n].rstrip('\x00').split('\x00')
    require(len(values)==1)
    return values[0]

def _effective_directory_access(path, expected_sid):
    """Native AccessCheck against the current process token and leaf DACL.

    This proves only the requested rights at this instant. It is not CREATE_NEW,
    a mandatory-integrity proof, or a check of future inherited file ACLs.
    """
    import ctypes
    from ctypes import wintypes as w
    p=ctypes.c_void_p; pp=ctypes.POINTER(p)
    adv=ctypes.WinDLL('advapi32',use_last_error=True)
    kern=ctypes.WinDLL('kernel32',use_last_error=True)
    def typed(lib,name,args,restype):
        fn=getattr(lib,name);fn.argtypes=args;fn.restype=restype;return fn
    current=typed(kern,'GetCurrentProcess',(),w.HANDLE)
    close=typed(kern,'CloseHandle',(w.HANDLE,),w.BOOL)
    localfree=typed(kern,'LocalFree',(p,),p)
    open_token=typed(adv,'OpenProcessToken',(w.HANDLE,w.DWORD,ctypes.POINTER(w.HANDLE)),w.BOOL)
    dup=typed(adv,'DuplicateToken',(w.HANDLE,ctypes.c_int,ctypes.POINTER(w.HANDLE)),w.BOOL)
    token_info=typed(adv,'GetTokenInformation',(w.HANDLE,ctypes.c_int,p,w.DWORD,ctypes.POINTER(w.DWORD)),w.BOOL)
    sid_str=typed(adv,'ConvertSidToStringSidW',(p,ctypes.POINTER(w.LPWSTR)),w.BOOL)
    sec_info=typed(adv,'GetNamedSecurityInfoW',(w.LPWSTR,ctypes.c_int,w.DWORD,pp,pp,pp,pp,pp),w.DWORD)
    class Mapping(ctypes.Structure):
        _fields_=[('GenericRead',w.DWORD),('GenericWrite',w.DWORD),
                  ('GenericExecute',w.DWORD),('GenericAll',w.DWORD)]
    check=typed(adv,'AccessCheck',(p,w.HANDLE,w.DWORD,ctypes.POINTER(Mapping),p,
                                  ctypes.POINTER(w.DWORD),ctypes.POINTER(w.DWORD),
                                  ctypes.POINTER(w.BOOL)),w.BOOL)
    primary=w.HANDLE(); impersonation=w.HANDLE(); sd=p(); owner=p(); group=p(); dacl=p()
    text=w.LPWSTR()
    try:
        require(open_token(current(),0x0008|0x0002,ctypes.byref(primary)))
        # TokenUser=1, first field PSID. Bound native result and identify the
        # token against WindowsIdentity from the separate read-only observation.
        size=w.DWORD()
        require(not token_info(primary,1,None,0,ctypes.byref(size)) and 0<size.value<=4096)
        user=ctypes.create_string_buffer(size.value)
        require(token_info(primary,1,user,size,ctypes.byref(size)))
        psid=ctypes.cast(user,ctypes.POINTER(p)).contents
        require(bool(psid) and sid_str(psid,ctypes.byref(text)) and text.value==expected_sid)
        # SecurityImpersonation=2, required by AccessCheck for a process token.
        require(dup(primary,2,ctypes.byref(impersonation)))
        # SE_FILE_OBJECT=1; OWNER|GROUP|DACL_SECURITY_INFORMATION=0x7.
        require(sec_info(str(path),1,7,ctypes.byref(owner),ctypes.byref(group),
                         ctypes.byref(dacl),None,ctypes.byref(sd))==0 and
                bool(sd) and bool(owner) and bool(group) and bool(dacl))
        mapping=Mapping(FILE_GENERIC_READ,FILE_GENERIC_WRITE,FILE_GENERIC_EXECUTE,FILE_ALL_ACCESS)
        privileges=ctypes.create_string_buffer(4096);plen=w.DWORD(len(privileges))
        granted=w.DWORD();allowed=w.BOOL()
        require(check(sd,impersonation,DIR_REQUIRED,ctypes.byref(mapping),privileges,
                      ctypes.byref(plen),ctypes.byref(granted),ctypes.byref(allowed)) and
                allowed.value==1 and granted.value&DIR_REQUIRED==DIR_REQUIRED)
        return True
    finally:
        if text:localfree(ctypes.cast(text,p))
        if sd:localfree(sd)
        if impersonation:close(impersonation)
        if primary:close(primary)

def native_preflight():
    """No host mutation; no permission change. Never print SIDs or native rows."""
    import ctypes, os, subprocess
    from ctypes import wintypes
    from pathlib import Path
    require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
    local=strict_path(os.environ.get('LOCALAPPDATA'))
    device=_native_device(local.drive)
    require(re.fullmatch(r'\\Device\\HarddiskVolume[0-9]+',device,re.ASCII))
    fn=ctypes.WinDLL('kernel32',use_last_error=True).GetSystemDirectoryW
    fn.argtypes=(wintypes.LPWSTR,wintypes.UINT);fn.restype=wintypes.UINT
    b=ctypes.create_unicode_buffer(32768);n=fn(b,len(b))
    require(0<n<len(b))
    system=Path(b.value)
    exe=system/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    require(exe.is_file() and exe.resolve()==exe)
    # Strip credentials, custom module paths and shell profiles from the child.
    allow={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','USERPROFILE','LOCALAPPDATA','APPDATA',
           'USERNAME','COMPUTERNAME','TEMP','TMP'}
    env={k:v for k,v in os.environ.items() if k.upper() in allow}
    env['PATH']=str(system)
    env['PSModulePath']=str(system/'WindowsPowerShell'/'v1.0'/'Modules')
    command=base64.b64encode(POWERSHELL.encode('utf-16-le')).decode('ascii')
    try:
        p=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',command],
                         env=env,capture_output=True,timeout=30,check=False,stdin=subprocess.DEVNULL)
        require(p.returncode==0 and not p.stderr and 0<len(p.stdout)<=MAX_OUTPUT)
        def unique(pairs):
            out=dict(pairs);require(len(out)==len(pairs));return out
        doc=json.loads(p.stdout.decode('utf-8-sig'),object_pairs_hook=unique)
        require(type(doc) is dict and type(doc.get('volume')) is dict and 'device' not in doc['volume'])
        doc['volume']['device']=device
        result=verify_observation(doc)
        require(_effective_directory_access(local/'GENERAL',doc['identity']) is True)
        result['effective_directory_access_verified']=True
        return result
    except Exception:
        raise PermissionError('P2_WINDOWS_ACL_STOP_READ_ONLY') from None

if __name__=='__main__':
    try: print(json.dumps(native_preflight(),sort_keys=True))
    except BaseException:sys.exit('P2_WINDOWS_ACL_STOP_READ_ONLY')
