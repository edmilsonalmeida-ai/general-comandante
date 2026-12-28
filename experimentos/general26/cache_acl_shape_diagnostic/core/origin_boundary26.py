"""Inactive read-only origin observer for the pinned GENERAL runner root.

The native API is name-based and not race-free. Only aggregate counts leave
this module; no source path, SID, mask or per-ACE identity is returned.
No writer, no traversal, no repair authority.
"""
import ntpath
from eligibility26 import ALLOWED, valid_sid, SYSTEM, ADMIN

ROOT = r"C:\actions-runner-general"
VOLUME = "C:\\"

def classify_sources(aces, trusted, sources):
    def result(status, **kw):
        return dict(status=status, repair_authorized=False,
                    race_exclusion_proven=False, writes=0, **kw)
    if (type(aces) is not list or len(aces)!=6 or
        type(sources) is not list or len(sources)!=len(aces) or
        type(trusted) is not set or len(trusted)!=3 or
        not {SYSTEM,ADMIN} <= trusted or not all(valid_sid(s) for s in trusted)):
        return result("ORIGIN_UNPROVEN")
    bins=dict(explicit=0, inherited_volume=0, unknown=0)
    for a, source in zip(aces,sources):
        if (type(a) is not dict or set(a)!={"kind","sid","mask","flags"} or
            a["kind"]!="allow" or not valid_sid(a["sid"]) or
            type(a["mask"]) is not int or not 0<=a["mask"]<2**32 or
            type(a["flags"]) is not int or not 0<=a["flags"]<=31 or
            type(source) is not tuple or len(source)!=2 or type(source[0]) is not int):
            return result("ORIGIN_UNPROVEN")
        gap,name=source
        inherited=bool(a["flags"]&16)
        if not inherited and gap==0 and name is None:
            category="explicit"
        elif inherited and gap==1 and type(name) is str and len(name)<=8 and ntpath.normcase(name)==ntpath.normcase(VOLUME):
            category="inherited_volume"
        else:
            category="unknown"
        # Every ACE must have a coherent origin, even a trusted/non-excess grant.
        # Otherwise an aggregate result could conceal an inconclusive native row.
        if category=="unknown":
            return result("ORIGIN_UNPROVEN")
        if a["sid"] not in trusted and a["mask"]&~ALLOWED:
            bins[category]+=1
    if bins["unknown"] or bins["explicit"]!=1 or bins["inherited_volume"]!=2:
        return result("ORIGIN_UNPROVEN",excess_origins=bins)
    return result("VOLUME_ORIGIN_OUTSIDE_REPAIR_SCOPE",excess_origins=bins)

def native_sources(api,dacl,aces,trusted):
    c,w=api.c,api.w
    class Mapping(c.Structure):
        _fields_=[(k,w.DWORD) for k in ("read","write","execute","all")]
    class Source(c.Structure):
        _fields_=[("gap",w.LONG),("name",c.c_void_p)]
    if type(aces) is not list or len(aces)!=6:
        raise PermissionError("ORIGIN_UNPROVEN")
    adv=c.WinDLL("advapi32.dll",winmode=0x800,use_last_error=True)
    valid=adv.IsValidAcl
    valid.argtypes=(c.c_void_p,);valid.restype=w.BOOL
    if not valid(dacl) or c.c_ushort.from_address(dacl.value+4).value!=len(aces):
        raise PermissionError("ORIGIN_UNPROVEN")
    query=adv.GetInheritanceSourceW
    query.argtypes=(w.LPWSTR,c.c_int,w.DWORD,w.BOOL,c.c_void_p,w.DWORD,c.c_void_p,c.c_void_p,c.POINTER(Mapping),c.POINTER(Source))
    query.restype=w.DWORD
    free=adv.FreeInheritedFromArray
    free.argtypes=(c.POINTER(Source),w.WORD,c.c_void_p);free.restype=w.DWORD
    rows=(Source*len(aces))()
    mapping=Mapping(0x120089,0x120116,0x1200a0,0x1f01ff)
    name=c.create_unicode_buffer(ROOT)
    if query(name,1,4,True,None,0,dacl,None,c.byref(mapping),rows)!=0:
        raise PermissionError("ORIGIN_QUERY_REFUSED")
    try:
        # Names are OS-owned null-terminated strings; never emit them.
        sources=[(int(row.gap),c.wstring_at(row.name) if row.name else None) for row in rows]
        return classify_sources(aces,trusted,sources)
    finally:
        if free(rows,len(aces),None)!=0:
            raise PermissionError("ORIGIN_FREE_REFUSED")
