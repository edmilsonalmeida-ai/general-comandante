"""RASTRO-01 LAB only. Counterexamples for the #144 aggregate, never a repair.

The public entry point takes no input. All subjects are fictional labels.
Only ordinary, specific ALLOW bits are projected, with no protection changes,
generic rights, creator substitution, privilege, ownership or integrity effects.
The projection models fresh ordinary children, not Windows propagation on disk.
"""
from typing import NamedTuple

from core import p2_windows_store35 as store


_OI, _CI, _IO, _ID = 1, 2, 8, 16
_BOTH = _OI | _CI
_READ = 0x200A1
_CREATE = 0x06  # add file and add subdirectory on a directory
_SELF, _GROUP, _LEAF, _FUTURE = "model-self", "model-group", "model-leaf", "model-future"


class _Grant(NamedTuple):
    who: str
    bits: int
    flags: int


def _world(redundant):
    # Two indistinguishable summaries can conceal different dependencies.
    return (
        _Grant(_GROUP, _READ | _CREATE, _BOTH),
        _Grant(_LEAF, _READ | 2, _ID),
        _Grant(_SELF, _READ | (_CREATE if redundant else 0), _ID | _BOTH),
        _Grant("model-reader-a", _READ, _ID | _BOTH),
        _Grant("model-reader-b", _READ, _ID | _BOTH),
        _Grant(_FUTURE, _READ | 2, _ID | _OI | _IO),
    )


def _split_explicit(grants):
    """Replace only the fixed synthetic explicit grant, never inherited ones."""
    first = grants[0]
    if first != _Grant(_GROUP, _READ | _CREATE, _BOTH):
        raise ValueError("UNSUPPORTED_SYNTHETIC_CASE")
    return (_Grant(_GROUP, _READ, 0), first._replace(flags=_BOTH | _IO)) + grants[1:]


def _child(grants, *, directory):
    # OI alone reaches a folder as inherit-only. CI makes the grant effective
    # there. An ordinary file receives OI grants without further propagation.
    result = []
    for grant in grants:
        if grant.flags & ~(_BOTH | _ID | _IO):
            raise ValueError("UNSUPPORTED_SYNTHETIC_FLAGS")
        inheritance = grant.flags & _BOTH
        if directory and inheritance:
            flags = _ID | inheritance | (0 if inheritance & _CI else _IO)
        elif not directory and inheritance & _OI:
            flags = _ID
        else:
            continue
        result.append(grant._replace(flags=flags))
    return tuple(result)


def _allow_union(grants):
    # A counterexample for one fictional member, never an AccessCheck result.
    bits = 0
    for grant in grants:
        if grant.who in (_SELF, _GROUP) and not grant.flags & _IO:
            bits |= grant.bits
    return bits


def _veto(grants, *, add_denies=False):
    # Same local=True predicate used on the runner and every cache component.
    # The placeholder owner serves only the predicate's trust precondition.
    rows = [dict(kind="allow", sid=g.who, flags=g.flags, mask=g.bits) for g in grants]
    if add_denies:
        rows[:0] = [dict(kind="deny", sid=who, flags=0, mask=_CREATE)
                    for who in (_GROUP, _LEAF)]
    try:
        store.ancestor(dict(owner=_SELF, dacl_present=True, aces=rows), _SELF, local=True)
    except store.StoreStop as exc:
        if exc.code != "ANCESTOR_LOCAL":
            raise
        return True
    return False


def study():
    """Return only observations of fixed synthetic worlds. No host gate exists."""
    original = _world(False)
    split = _split_explicit(original)
    directory = _child(split, directory=True)
    file = _child(directory, directory=False)
    other = _world(True)
    return dict(
        status="SYNTHETIC_COUNTEREXAMPLES_ONLY",
        original_veto=_veto(original),
        deny_overlay_veto=_veto(original, add_denies=True),
        split_veto=_veto(split),
        inherited_leaf_alone_veto=_veto((split[2],)),
        new_folder_projection_equal=directory == _child(original, directory=True),
        new_file_projection_equal=_child(split, directory=False) == _child(original, directory=False),
        cache_folder_veto=_veto(directory),
        legacy_file_veto=_veto(file),
        group_dependent_loses_create=bool((_allow_union(original) & ~_allow_union(split)) & _CREATE),
        redundant_grant_preserves_create=_allow_union(other) == _allow_union(_split_explicit(other)),
        host_observed=False, effective_access_verified=False,
        repair_authorized=False, custody_match=False, pilot_ready=False,
        writes=0, provider_calls=0,
    )
