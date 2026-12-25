"""Read-only validator for a fixed HÓRUS synthetic Windows transport fixture.

Not an installer. Never executes, extracts, opens credentials, accepts clinical
archives, touches Windows profiles, sends data, or creates remote proof.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

NAME = "HORUS_SYNTHETIC_LAB.zip"
MANIFEST = "MANIFESTO_SYNTHETIC.json"
FILES = {
    "fixtures/timeline.json": b'{"classification":"synthetic","events":[{"date":"2026-01-02","event":"LAB_FIXTURE_A"}]}',
    "fixtures/status.json": b'{"classification":"synthetic","operational_go":false,"accepted_real_files":false}',
}
MAX_ARCHIVE = 64 * 1024
MAX_MEMBER = 16 * 1024
SHA = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}\Z", re.ASCII)
RESERVED = {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
class Refused(ValueError): pass
def check(ok,code):
    if not ok: raise Refused(code)
def digest(raw): return hashlib.sha256(raw).hexdigest()
def canonical(obj): return json.dumps(obj,ensure_ascii=True,separators=(",",":"),sort_keys=True).encode("ascii")
def pairs(items):
    out={}
    for k,v in items:
        check(k not in out,"DUPLICATE_MANIFEST_FIELD")
        out[k]=v
    return out
def strict_json(raw):
    try: return json.loads(raw.decode("utf8"),object_pairs_hook=pairs,
                           parse_constant=lambda x: check(False,"NONFINITE"))
    except Refused: raise
    except (UnicodeError, ValueError, RecursionError): raise Refused("MANIFEST_JSON") from None
def safe_name(value):
    check(type(value) is str and 0<len(value)<=160 and "\\" not in value,"WINDOWS_PATH")
    parts=value.split("/")
    check(all(PART.fullmatch(p) and not p.endswith((".", " ")) and p.split(".")[0].upper() not in RESERVED for p in parts),"WINDOWS_PATH")
    return value.casefold()
def expected_manifest():
    return {"schema":"HORUS_SYNTHETIC_TRANSPORT_V1","scope":"LAB_ONLY",
            "classification":"synthetic","operational_go":False,
            "files":[{"path":p,"bytes":len(v),"sha256":digest(v)}
                     for p,v in sorted(FILES.items())]}
def verify_bytes(raw,external_pin):
    check(type(raw) is bytes and 0<len(raw)<=MAX_ARCHIVE,"ARCHIVE_SIZE")
    check(type(external_pin) is str and SHA.fullmatch(external_pin) and digest(raw)==external_pin,"ARCHIVE_PIN")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            check(len(infos)==len(FILES)+1,"FILE_COUNT")
            names=set(); seen=set()
            for i in infos:
                # orig_filename catches embedded NUL that ZipInfo.filename truncates.
                check(i.orig_filename==i.filename and "\0" not in i.orig_filename,"WINDOWS_PATH")
                n=safe_name(i.filename)
                check(n not in seen,"WINDOWS_ALIAS");seen.add(n);names.add(i.filename)
                mode=(i.external_attr>>16)&0xFFFF
                check(not i.is_dir() and i.flag_bits&1==0 and
                      stat.S_IFMT(mode) in (0,stat.S_IFREG),"NONREGULAR_MEMBER")
                # DOS directory/reparse-point attributes are not permitted either.
                check(i.external_attr&0x410==0,"NONREGULAR_MEMBER")
                check(i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and
                      0<i.file_size<=MAX_MEMBER,"MEMBER_BOUND")
                check(i.compress_size>0 and i.file_size<=100*i.compress_size,"MEMBER_RATIO")
            check(names==set(FILES)|{MANIFEST},"FILE_SET")
            data={}
            for i in infos:
                with z.open(i) as stream:
                    b=stream.read(MAX_MEMBER+1)
                    check(len(b)==i.file_size and len(b)<=MAX_MEMBER and stream.read(1)==b"","MEMBER_BOUND")
                    data[i.filename]=b
            manifest=strict_json(data[MANIFEST])
            check(canonical(manifest)==canonical(expected_manifest()),"MANIFEST_CONTRACT")
            check(all(data[k]==v for k,v in FILES.items()),"FIXTURE_CONTENT")
    except Refused: raise
    except (zipfile.BadZipFile,RuntimeError,ValueError,NotImplementedError,OSError,EOFError):
        raise Refused("ARCHIVE_FORMAT") from None
    return {"status":"SYNTHETIC_ARCHIVE_VERIFIED","scope":"LAB_ONLY","archive_sha256":external_pin,
            "manifest_sha256":digest(canonical(expected_manifest())),
            "members":len(FILES)+1,"extracted":False,"executed":False,"windows_verified":False,
            "operational_go":False,"paid_calls":0}
def read_snapshot(path):
    p=Path(path)
    check(p.name==NAME and p.is_absolute() and not p.is_symlink(),"SYNTHETIC_FILE_REQUIRED")
    # No code extraction or local-profile inspection. Reject alias/special files.
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as f:
        before=os.fstat(f.fileno())
        check(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<before.st_size<=MAX_ARCHIVE,"ARCHIVE_FILE")
        raw=f.read(MAX_ARCHIVE+1);after=os.fstat(f.fileno())
        check(len(raw)==before.st_size and (before.st_size,before.st_mtime_ns,before.st_dev,before.st_ino)==
              (after.st_size,after.st_mtime_ns,after.st_dev,after.st_ino),"ARCHIVE_CHANGED")
        return raw
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fixture",required=True);p.add_argument("--sha256",required=True)
    a=p.parse_args()
    try: print(json.dumps(verify_bytes(read_snapshot(a.fixture),a.sha256),sort_keys=True));return 0
    except (Refused,OSError) as e:
        print(json.dumps({"status":"REFUSED","scope":"LAB_ONLY","reason":str(e) if isinstance(e,Refused) else "ARCHIVE_FILE","executed":False,"operational_go":False}));return 2
if __name__=="__main__":sys.exit(main())
