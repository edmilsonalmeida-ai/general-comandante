"""Native ctypes fixture: fixed candidate binding, synthetic namespace only."""
import os,sys,ntpath,json
from pathlib import Path
from unittest.mock import patch
if (sys.platform!="win32" or os.environ.get("GITHUB_EVENT_NAME")!="pull_request"
    or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
    or len(sys.argv)!=4):
    raise SystemExit("FIXTURE_ONLY")
parent,root,repo=map(Path,sys.argv[1:])
temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
if (parent.parent.parent.resolve(strict=True)!=temp or
    not parent.parent.name.startswith("e26-origin-ctypes-") or parent.name!="ancestor"
    or root.parent!=parent or root.name!="runner"
    or root.resolve(strict=True)!=root or parent.resolve(strict=True)!=parent):
    raise SystemExit("FIXTURE_BOUNDARY")
sys.path.insert(0,str(repo))
from core.p2_windows_filesystem35 import Win32,metadata
from eligibility26 import SYSTEM,ADMIN,ALLOWED
import origin_boundary26 as origin
api=Win32()
trusted={api.token()["sid"],SYSTEM,ADMIN}
if len(trusted)!=3:
    raise SystemExit("FIXTURE_TOKEN")
c=api.c
original=origin.classify_sources
def observe_fixture(aces,actual_trusted,sources):
    # Check the real OS-returned names before translating this *fixture*'s
    # ancestor into the production classifier's fixed volume sentinel.
    if len(aces)!=6 or len(sources)!=6 or trusted!=actual_trusted:
        raise AssertionError("SOURCE_COUNT")
    normalized=[]
    for ace,(gap,name) in zip(aces,sources):
        if ace["flags"]&16:
            if (gap!=1 or type(name) is not str or
                ntpath.normcase(ntpath.normpath(name))!=ntpath.normcase(str(parent))):
                raise AssertionError("NATIVE_INHERITANCE_MISMATCH")
            normalized.append((1,"C:\\"))
        else:
            if gap!=0 or name is not None:
                raise AssertionError("NATIVE_EXPLICIT_MISMATCH")
            normalized.append((0,None))
    return original(aces,actual_trusted,normalized)
def snapshot(handle):
    owner,group,dacl,sd=(c.c_void_p() for _ in range(4))
    try:
        if api.sec(handle,1,7,c.byref(owner),c.byref(group),c.byref(dacl),None,c.byref(sd)) or not sd or not dacl:
            raise AssertionError("SECURITY_QUERY")
        adv=c.WinDLL("advapi32.dll",winmode=0x800,use_last_error=True)
        length=adv.GetSecurityDescriptorLength
        length.argtypes=(c.c_void_p,);length.restype=api.w.DWORD
        n=length(sd)
        if not 20<=n<=65536:
            raise AssertionError("DESCRIPTOR_SIZE")
        raw=c.string_at(sd,n)
        aces=api.parse_aces(dacl)
        with patch.object(origin,"ROOT",str(root)),patch.object(origin,"classify_sources",observe_fixture):
            observed=origin.native_sources(api,dacl,aces,trusted)
        return raw,observed
    finally:
        if sd:api.free(sd)
with api.handle(parent) as ph,api.handle(root) as rh:
    pm=metadata(api.metadata(ph),directory=True)
    rm=metadata(api.metadata(rh),directory=True,volume=pm[0])
    pb=api.security(ph)
    first=snapshot(rh)
    with api.handle(root) as second:
        if metadata(api.metadata(second),directory=True,volume=pm[0])!=rm or snapshot(second)!=first:
            raise AssertionError("ROOT_DRIFT")
    if snapshot(rh)!=first or api.security(ph)!=pb or metadata(api.metadata(ph),directory=True)!=pm:
        raise AssertionError("DESCRIPTOR_DRIFT")
r=first[1]
expected=dict(status="VOLUME_ORIGIN_OUTSIDE_REPAIR_SCOPE",repair_authorized=False,
              race_exclusion_proven=False,writes=0,
              excess_origins=dict(explicit=1,inherited_volume=2,unknown=0))
if r!=expected:
    raise AssertionError("SANITIZED_OUTPUT")
print("E26_CTYPES_ORIGIN_NATIVE_PASS explicit=1 inherited=2 descriptor_unchanged=true host_eligible=false repair_authorized=false")
