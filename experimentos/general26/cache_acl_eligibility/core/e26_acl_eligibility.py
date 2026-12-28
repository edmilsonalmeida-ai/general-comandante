"""Read-only exact runner-root ACL eligibility; no repair authority."""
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
ALLOWED=fs.acl.ANCESTOR_READ
SUPPORTED={0x9004,0x9404}
REASONS=frozenset("NONE NATIVE_REQUIRED RUNNER_CONTEXT ROOT_METADATA ROOT_CHANGED NATIVE_REFUSED OWNER_UNTRUSTED DACL_UNSUPPORTED ACE_TYPE_UNSUPPORTED ACE_FLAGS_PRESENT NO_OFFENDER MULTIPLE_OFFENDERS SUBSET_REFUSED".split())
class Stop(PermissionError):pass
def req(ok,code):
    if not ok:raise Stop(code)
def flags():
    return dict(runner_token_verified=False,scheduled_task_verified=False,root_native_verified=False,root_fileid_digest=None,owner_trusted=False,dacl_supported=False,ace_types_known=False,all_flags_zero=False,exact_one_offender=False,proposed_subset=False,eligible_for_owner_review=False,repair_authorized=False,writes=0,provider_calls=0,credential_accessed=False,ledger_read=False)
def assess(row,control,sid,out):
    trusted={sid,fs.acl.SYSTEM,fs.acl.ADMIN}
    out['owner_trusted']=type(row) is dict and row.get('owner') in trusted
    if not out['owner_trusted']:return 'OWNER_UNTRUSTED'
    out['dacl_supported']=type(control) is int and control in SUPPORTED and row.get('dacl_present') is True and row.get('protected') is True
    if not out['dacl_supported']:return 'DACL_UNSUPPORTED'
    aces=row.get('aces')
    out['ace_types_known']=type(aces) is list and 0<len(aces)<=256 and all(type(a) is dict and a.keys()=={'kind','sid','mask','flags'} and a['kind'] in ('allow','deny') and type(a['sid']) is str and fs.uint(a['mask'],32) and fs.uint(a['flags'],8) and not a['flags'] & ~fs.acl.ACE_FLAGS for a in aces)
    if not out['ace_types_known']:return 'ACE_TYPE_UNSUPPORTED'
    out['all_flags_zero']=all(a['flags']==0 for a in aces)
    if not out['all_flags_zero']:return 'ACE_FLAGS_PRESENT'
    offenders=[a for a in aces if a['kind']=='allow' and a['sid'] not in trusted and a['mask'] & ~ALLOWED]
    if not offenders:return 'NO_OFFENDER'
    if len(offenders)!=1:return 'MULTIPLE_OFFENDERS'
    out['exact_one_offender']=True
    before=offenders[0]['mask'];after=before & ALLOWED
    out['proposed_subset']=after!=before and after & before==after
    if not out['proposed_subset']:return 'SUBSET_REFUSED'
    out['eligible_for_owner_review']=True
    return 'NONE'
def control(api,h):
    c,w=api.c,api.w;sd=c.c_void_p();owner=c.c_void_p();group=c.c_void_p();dacl=c.c_void_p();ctrl=w.WORD();rev=w.DWORD()
    try:
        req(api.sec(h,1,7,c.byref(owner),c.byref(group),c.byref(dacl),None,c.byref(sd))==0 and sd and owner and group and dacl,'NATIVE_REFUSED')
        req(api.control(sd,c.byref(ctrl),c.byref(rev)) and rev.value==1,'NATIVE_REFUSED')
        return ctrl.value
    finally:
        if sd:api.free(sd)
def native(scope,out):
    api=scope.api;root=Path(ROOT);drive=Path(root.anchor)
    def snapshot(h):
        ident=fs.metadata(api.metadata(h),directory=True,volume=scope.volume)
        return (ident,api.read_acl(h),control(api,h))
    with ExitStack() as stack:
        scope.check()
        dh=stack.enter_context(api.hold(drive,'PATH'))
        dmeta=fs.metadata(api.metadata(dh),directory=True,volume=scope.volume);dacl=api.read_acl(dh)
        old.ancestor(dacl,scope.sid,root=True,local=False)
        h=stack.enter_context(api.hold(root,'PATH'));first=snapshot(h)
        req(first[0]!=dmeta,'ROOT_METADATA')
        trial=flags();reason=assess(first[1],first[2],scope.sid,trial)
        scope.check()
        with api.hold(root,'PATH') as again:req(snapshot(again)==first,'ROOT_CHANGED')
        with api.hold(drive,'PATH') as again:req(fs.metadata(api.metadata(again),directory=True,volume=scope.volume)==dmeta and api.read_acl(again)==dacl,'ROOT_CHANGED')
        req(snapshot(h)==first,'ROOT_CHANGED');scope.check()
        trial.update(runner_token_verified=True,root_native_verified=True,root_fileid_digest=sha256(json.dumps(first[0],separators=(',',':')).encode('ascii')).hexdigest())
        out.update(trial);return reason
def run():
    out=flags()
    try:
        req(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,'NATIVE_REQUIRED')
        req(cache_pin(os.environ),'RUNNER_CONTEXT')
        with parent_scope() as scope:reason=native(scope,out)
        req(reason in REASONS,'NATIVE_REFUSED')
        status='ACL_SHAPE_ELIGIBLE_OWNER_REVIEW' if reason=='NONE' else 'ACL_SHAPE_NOT_ELIGIBLE'
        return dict(status=status,reason=reason,**out)
    except Exception as exc:
        reason=exc.args[0] if type(exc) is Stop and len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in REASONS else 'NATIVE_REFUSED'
        return dict(status='ACL_ELIGIBILITY_STOP',reason=reason,**flags())
