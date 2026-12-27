"""Actor-safe exact row validator. No source lookup, host rubric or I/O."""
import re
from core.ring9_runtime import require,digest
from core.micelio_ledger import token
from core.p2_solver35 import LESSON_PIN
REF='sha256:'+LESSON_PIN
HEX=re.compile('[a-f0-9]{64}')

def legacy_pin(row):
    return digest(['general35-opaque-legacy-reference',row])

def validate_rows(rows,key,reference,opaque_allowlist):
    """Validate the full authenticated response; only resolve exact D1 target.
    Opaque non-target refs must match separately attested GEN1 row digests.
    No raw legacy value escapes this function; no filtering of authenticated data.
    """
    require(type(rows) is list and len(rows)<=64 and type(opaque_allowlist) is frozenset
            and all(type(v) is str and HEX.fullmatch(v) for v in opaque_allowlist)
            and type(key) is str and re.fullmatch('p2[.]lesson[.][a-f0-9]{64}',key)
            and reference==REF)
    seen=set();found=0;opaque=set()
    for row in rows:
        require(type(row) is list and len(row)==3 and type(row[0]) is str and row[0] not in seen
                and type(row[1]) is int and 0<row[1]<=2**63-1 and type(row[2]) is dict
                and set(row[2])=={'ref'} and type(row[2]['ref']) is str)
        try: token(row[0]);token(row[2]['ref'])
        except (TypeError,ValueError):raise PermissionError('D2_INVALID_MEMORY_TOKEN') from None
        seen.add(row[0])
        if row[0]==key:
            require(row==[key,1,{'ref':reference}]);found+=1
        elif not re.fullmatch('sha256:[a-f0-9]{64}',row[2]['ref']):
            pin=legacy_pin(row);require(pin in opaque_allowlist and pin not in opaque);opaque.add(pin)
    require(found==1 and opaque==opaque_allowlist)
    return len(opaque)
