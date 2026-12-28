"""Read-only #141 versus #143. No DACL writer or authorization result."""
import re

ALLOWED = 0xA01200A9  # must match p2_windows_acl35.ANCESTOR_READ
SYSTEM, ADMIN = "S-1-5-18", "S-1-5-32-544"
SID = re.compile(r"S-1-(?:0|[1-9][0-9]{0,9})(?:-(?:0|[1-9][0-9]{0,9})){1,15}")
BINS = ("explicit_leaf", "explicit_propagating", "explicit_inherit_only",
        "inherited_leaf", "inherited_propagating", "inherited_inherit_only")


def valid_sid(s):
    return (type(s) is str and SID.fullmatch(s) is not None
            and all(int(n) <= 0xffffffff for n in s.split("-")[2:]))


def bucket(flags):
    return ("inherited_" if flags & 16 else "explicit_") + (
        "inherit_only" if flags & 8 else "propagating" if flags & 3 else "leaf")


def observe(snapshot, trusted):
    """Only disclose disjoint counts, never descriptors, masks, SIDs or names.

    Inherit-only grants are reported separately. They are not effective on the
    root under the cache policy. They remain a risk for children and veto #143.
    """
    def result(status, **extra):
        return dict(status=status, repair_authorized=False, target_identity_verified=False,
                    effective_access_verified=False, scheduled_task_verified=False,
                    writes=0, **extra)
    if type(snapshot) is not tuple or len(snapshot) != 6:
        return result("SHAPE_UNPROVEN")
    rev, control, defaulted, owner, group, aces = snapshot
    if (type(trusted) is not set or len(trusted) != 3 or not {SYSTEM, ADMIN} <= trusted
            or not all(valid_sid(s) for s in trusted)
            or type(rev) is not int or rev != 1 or type(control) is not int
            or control != 0x8404 or defaulted is not False or not valid_sid(owner)
            or owner not in trusted or not valid_sid(group)
            or type(aces) is not list or len(aces) != 6):
        return result("SHAPE_OUTSIDE_FIXTURE")
    for a in aces:
        if (type(a) is not dict or set(a) != {"kind", "sid", "mask", "flags"}
                or type(a["kind"]) is not str or a["kind"] != "allow" or not valid_sid(a["sid"])
                or type(a["mask"]) is not int or not 0 <= a["mask"] < 2**32
                or type(a["flags"]) is not int or not 0 <= a["flags"] <= 31):
            return result("ACE_UNPROVEN")
    flags = [a["flags"] for a in aces]
    if ([bool(f & 16) for f in flags] != [False] + [True] * 5
            or sum(bool(f & 3) for f in flags) != 5
            or sum(bool(f & 8) for f in flags) != 1
            or any(f & 4 or (f & 8 and not f & 3) for f in flags)):
        return result("SHAPE_OUTSIDE_FIXTURE")
    excess = [a for a in aces if a["sid"] not in trusted and a["mask"] & ~ALLOWED]
    counts = dict.fromkeys(BINS, 0)
    for a in excess:
        counts[bucket(a["flags"])] += 1
    if len(excess) != 1:
        status = "NO_UNIQUE_EXCESS"
    elif excess[0]["flags"]:
        status = "EXCESS_INHERITED_OR_PROPAGATING"
    elif not excess[0]["mask"] & ALLOWED:
        status = "ZERO_REMAINDER_OUTSIDE_FIXTURE"
    else:
        status = "EXPLICIT_LEAF_SHAPE_MATCH_ONLY"
    return result(status, excess_count=len(excess), origins=counts)
