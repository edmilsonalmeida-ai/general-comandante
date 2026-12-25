"""Create deterministic synthetic archive; no clinical or user-provided inputs."""
import io
import os
from pathlib import Path
import zipfile
import archive_verify as g
def fixture_bytes():
    entries={**g.FILES,g.MANIFEST:g.canonical(g.expected_manifest())}
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(entries.items()):
            i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            i.create_system=3;i.external_attr=0o100600<<16
            i.compress_type=zipfile.ZIP_STORED
            z.writestr(i,data)
    return mem.getvalue()
if __name__=="__main__":
    raw=fixture_bytes();pin=g.digest(raw);g.verify_bytes(raw,pin)
    p=Path.cwd()/g.NAME
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(fd,"wb") as f: f.write(raw);f.flush();os.fsync(f.fileno())
    print(pin)
