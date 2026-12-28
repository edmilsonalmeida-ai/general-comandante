"""RASTRO-01 observer: fixed root native RO snapshot plus structural comparison. No repair authority."""
from eligibility26 import observe, ALLOWED
from origin_boundary26 import native_sources
from runner_evidence26 import token_rights, task_scope
from contextlib import ExitStack
from hashlib import sha256
import json,ntpath,os,sys
from pathlib import Path,PureWindowsPath
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs
from pilot8_windows_store import parent_scope
ROOT=PureWindowsPath(r"C:\actions-runner-general")
WORK=ROOT/"_work"
CACHE=WORK/"_tool"
EXPECTED={"RUNNER_NAME":"GENERAL-LAB-WINDOWS","RUNNER_OS":"Windows",
    "RUNNER_TOOL_CACHE":str(CACHE),"RUNNER_TEMP":str(WORK/"_temp"),
    "GITHUB_WORKSPACE":str(WORK/"general-comandante"/"general-comandante")}
def cache_pin(env):
    def same(value,wanted):
        return type(value) is str and 0<len(value)<=1024 and ntpath.normpath(value)==value and ntpath.normcase(value)==ntpath.normcase(wanted)
    return all((same(env.get(k),v) if k not in ("RUNNER_NAME","RUNNER_OS") else env.get(k)==v) for k,v in EXPECTED.items())
from classify26 import classify
ROOT_ID="e5642a1476e7953e69f7fa54b66f9c02fe76941fa6f0fcaf264e3f0279b78cce"
class Stop(PermissionError):pass
def req(ok): 
    if not ok:raise Stop("DACL_OBSERVATION_UNPROVEN")
def unproven():
    return dict(status="DACL_OBSERVATION_UNPROVEN",root_native_verified=False,
                runner_token_verified=False,root_fileid_digest=None,writes=0,
                provider_calls=0,credential_accessed=False,ledger_read=False,
                scheduled_task_verified=False,repair_authorized=False,
                eligibility=dict(status="SHAPE_UNPROVEN",repair_authorized=False,
                target_identity_verified=False,effective_access_verified=False,
                scheduled_task_verified=False,writes=0))
def binder(api):
    c,w=api.c,api.w;p=c.c_void_p
    # Resolve new APIs through System32 only; existing #133 ancestor API unchanged.
    adv=c.WinDLL("advapi32.dll",winmode=0x800,use_last_error=True)
    valid=adv.IsValidSecurityDescriptor
    valid.argtypes=(p,);valid.restype=w.BOOL
    get=adv.GetSecurityDescriptorDacl
    get.argtypes=(p,c.POINTER(w.BOOL),c.POINTER(p),c.POINTER(w.BOOL))
    get.restype=w.BOOL
    return valid,get
def coherent_acl(api,h,binds,trusted):
    c,w=api.c,api.w;valid,get=binds
    sd,owner,group,dacl,second=(c.c_void_p() for _ in range(5))
    ctrl=w.WORD();rev=w.DWORD();present,defaulted=w.BOOL(),w.BOOL()
    try:
        req(api.sec(h,1,7,c.byref(owner),c.byref(group),c.byref(dacl),None,c.byref(sd))==0
            and sd and owner and group and dacl and valid(sd))
        req(api.control(sd,c.byref(ctrl),c.byref(rev)) and rev.value==1)
        req(get(sd,c.byref(present),c.byref(second),c.byref(defaulted))
            and present.value in (0,1) and defaulted.value in (0,1)
            and present.value==1 and second and second.value==dacl.value
            and bool(ctrl.value&4)==bool(present.value)
            and bool(ctrl.value&8)==bool(defaulted.value))
        # Full private semantic snapshot; never serialized or hashed for public output.
        aces=api.parse_aces(dacl)
        return ((rev.value,ctrl.value,bool(defaulted.value),
                 api.sid(owner),api.sid(group),aces), token_rights(api,sd,aces),
                native_sources(api,dacl,aces,trusted))
    finally:
        if sd:api.free(sd)
def native(scope,binds=None):
    api=scope.api;root=Path(ROOT);drive=Path(root.anchor)
    binds=binder(api) if binds is None else binds
    trusted={scope.sid,fs.acl.SYSTEM,fs.acl.ADMIN}
    def snapshot(h):
        ident=fs.metadata(api.metadata(h),directory=True,volume=scope.volume)
        return (ident,*coherent_acl(api,h,binds,trusted))
    with ExitStack() as stack:
        scope.check()
        dh=stack.enter_context(api.hold(drive,'PATH'))
        dmeta=fs.metadata(api.metadata(dh),directory=True,volume=scope.volume);dacl=api.read_acl(dh)
        old.ancestor(dacl,scope.sid,root=True,local=False)
        h=stack.enter_context(api.hold(root,'PATH'))
        # Validate exact prior identity before reading the root DACL.
        initial=fs.metadata(api.metadata(h),directory=True,volume=scope.volume)
        fid=sha256(json.dumps(initial,separators=(',',':')).encode('ascii')).hexdigest()
        req(initial!=dmeta and fid==ROOT_ID)
        req(ALLOWED == fs.acl.ANCESTOR_READ)
        first=snapshot(h);req(first[0]==initial)
        rev,ctrl,defaulted,owner,group,aces=first[1]
        trusted={scope.sid,fs.acl.SYSTEM,fs.acl.ADMIN}
        trial=classify(rev,ctrl,True,True,defaulted,owner in trusted,
                       [{'kind':a['kind'],'flags':a['flags']} for a in aces])
        req(trial['status']=='DACL_SHAPE_OBSERVED_ONLY')
        task=task_scope(api,scope.sid)
        scope.check()
        with api.hold(root,'PATH') as again:req(snapshot(again)==first)
        with api.hold(drive,'PATH') as again:
            req(fs.metadata(api.metadata(again),directory=True,volume=scope.volume)==dmeta
                and api.read_acl(again)==dacl)
        req(snapshot(h)==first);scope.check()
        req(task_scope(api,scope.sid)==task)
        scope.check()
        return dict(unproven(),**trial,root_native_verified=True,
                    runner_access=first[2][2],task_observation=task,
                    runner_token_verified=True,root_fileid_digest=fid,
                    eligibility=observe(first[1],trusted),
                    origin_boundary=first[3])
def run():
    try:
        req(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
        req(cache_pin(os.environ))
        with parent_scope() as scope:out=native(scope)
        return out
    except Exception:
        return unproven()
