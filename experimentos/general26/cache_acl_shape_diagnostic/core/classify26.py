"""INACTIVE PURE CLASSIFIER. Synthetic tests only; no native IO or authority."""
SUPPORTED={0x9004,0x9404}
KNOWN=0x8000|0x1000|0x400|0x100|0x8|0x4
def refuse():
    return {'status':'DACL_OBSERVATION_UNPROVEN','repair_authorized':False}
def classify(revision,control,present,nonnull,defaulted,owner_trusted,entries):
    if not (type(revision) is int and revision==1 and type(control) is int
            and 0<=control<=0xffff and all(type(v) is bool for v in
                (present,nonnull,defaulted,owner_trusted))
            and present==bool(control&4) and defaulted==bool(control&8)
            and present and nonnull and owner_trusted
            and type(entries) is list and 0<len(entries)<=256):
        return refuse()
    if not all(type(a) is dict and set(a)=={'kind','flags'} and
               a['kind'] in ('allow','deny') and type(a['flags']) is int
               and 0<=a['flags']<=255 for a in entries):
        return refuse()
    protected=bool(control&0x1000)
    unknown=sum(bool(a['flags']&~0x1f) for a in entries)
    nonzero=sum(bool(a['flags']) for a in entries)
    # Overlapping counts are intentional; no individual entry, raw value or identity.
    category=('UNPROTECTED' if not protected else
        'PROTECTED_CONTROL_OUTSIDE_FIXTURE' if control not in SUPPORTED else
        'PROTECTED_ACE_FLAGS_OUTSIDE_FIXTURE' if nonzero else
        'PROTECTED_FIXTURE_SHAPE_ONLY')
    return dict(status='DACL_SHAPE_OBSERVED_ONLY',category=category,
        protected=protected,auto_inherited=bool(control&0x400),
        auto_inherit_requested=bool(control&0x100), defaulted=defaulted,
        self_relative=bool(control&0x8000),
        other_control_bits_present=bool(control&~KNOWN),
        control_fixture_match=control in SUPPORTED,
        entry_count=len(entries),allow_count=sum(a['kind']=='allow' for a in entries),
        deny_count=sum(a['kind']=='deny' for a in entries),
        inherited_count=sum(bool(a['flags']&0x10) for a in entries),
        child_inherit_count=sum(bool(a['flags']&3) for a in entries),
        inherit_only_count=sum(bool(a['flags']&8) for a in entries),
        no_propagate_count=sum(bool(a['flags']&4) for a in entries),
        unknown_flags_count=unknown,nonzero_flags_count=nonzero,repair_authorized=False)
