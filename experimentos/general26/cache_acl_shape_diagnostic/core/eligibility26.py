"""Read-only shape comparison against #143. No authorization or ACL writer.

A positive result is only a structural match. It does not establish target
identity, group membership, effective rights, scheduled task or repair safety.
All SID and mask values stay inside this function.
"""
import re

ALLOWED=0xA01200A9
SID=re.compile(r"S-1-(?:[0-9]{1,10}-){1,14}[0-9]{1,10}")

def observe(snapshot, trusted):
    def result(category, **extra):
        return dict(status=category, repair_authorized=False,
                    target_identity_verified=False, effective_access_verified=False,
                    scheduled_task_verified=False, writes=0, **extra)
    if type(snapshot) is not tuple or len(snapshot)!=6:
        return result("SHAPE_UNPROVEN")
    rev,control,defaulted,owner,group,aces=snapshot
    if (type(trusted) is not set or len(trusted)!=3 or
        any(type(s) is not str or not SID.fullmatch(s) for s in trusted) or
        type(rev) is not int or rev!=1 or type(control) is not int or control!=0x8404 or
        defaulted is not False or type(owner) is not str or owner not in trusted or
        type(group) is not str or not SID.fullmatch(group) or
        type(aces) is not list or len(aces)!=6):
        return result("SHAPE_OUTSIDE_FIXTURE")
    for a in aces:
        if (type(a) is not dict or set(a)!={"kind","sid","mask","flags"} or
            a["kind"]!="allow" or type(a["sid"]) is not str or not SID.fullmatch(a["sid"]) or
            type(a["mask"]) is not int or not 0<=a["mask"]<2**32 or
            type(a["flags"]) is not int or not 0<=a["flags"]<=0x1f):
            return result("ACE_UNPROVEN")
    if (sum(bool(a["flags"]&16) for a in aces)!=5 or
        sum(bool(a["flags"]&3) for a in aces)!=5 or
        sum(bool(a["flags"]&8) for a in aces)!=1):
        return result("SHAPE_OUTSIDE_FIXTURE")
    excess=[a for a in aces if a["sid"] not in trusted and a["mask"]&~ALLOWED]
    if len(excess)!=1:
        return result("NO_UNIQUE_EXCESS",excess_count=len(excess))
    offender=excess[0]
    if offender["flags"]!=0:
        return result("EXCESS_INHERITED_OR_PROPAGATING",excess_count=1)
    if not offender["mask"]&ALLOWED:
        return result("ZERO_REMAINDER_OUTSIDE_FIXTURE",excess_count=1)
    return result("EXPLICIT_LEAF_SHAPE_MATCH_ONLY",excess_count=1)
