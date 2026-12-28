"""Read-only exact G4 venv diagnostic. No install, network, database or credentials."""
import importlib
import importlib.machinery as machinery
import base64, csv, hashlib, io, json, os, pathlib, re, stat, struct, sys
from email.parser import BytesParser
from types import MappingProxyType

PINS=MappingProxyType({"psycopg":("psycopg","3.3.11"),"psycopg-binary":("psycopg_binary","3.3.11"),
                     "typing-extensions":("typing_extensions","4.16.0"),"tzdata":("tzdata","2026.6"),
                     "certifi":("certifi","2026.10.23")})
MATCH="PIN_METADATA_AND_SPEC_MATCH"
MISSING="MISSING_CLEAN_CANDIDATE"
CATEGORIES={MATCH,MISSING,"UNPROVEN","ORPHAN_OR_UNPROVEN","DUPLICATE_METADATA","VERSION_MISMATCH","METADATA_SPEC_INCONSISTENT"}
STATUSES={"SCOPE_UNPROVEN","INVENTORY_UNPROVEN","MISSING_ONLY_NEEDS_REVIEW","INCONSISTENT_STOP_NO_REPAIR",
          "DRIVER_IMPORT_AND_LIBPQ_MATCH","KNOWN_DEPENDENCY_IMPORT_MISSING","MODULE_IMPORT_MISSING_OTHER",
          "IMPORT_OR_NATIVE_DLL_REFUSED","NATIVE_LOAD_REFUSED","IMPORT_OTHER_REFUSED","IMPORT_ORIGIN_MISMATCH",
          "LIBPQ_OR_IMPLEMENTATION_REFUSED","DRIVER_READBACK_UNPROVEN","AMBIENT_CONTEXT_REFUSED",
          "DLL_MISSING","DLL_ENTRYPOINT","DLL_ARCH","DLL_INIT","RECORD_UNPROVEN_STOP"}
def norm(s): return re.sub(r"[-_.]+","-",s).lower()
def classify(versions,spec_state,remnant,wanted):
    if type(versions) is not list or spec_state not in ("ABSENT","MATCH","FOREIGN","UNKNOWN") or type(remnant) is not bool:
        return "UNPROVEN"
    if not versions: return MISSING if spec_state=="ABSENT" and not remnant else "ORPHAN_OR_UNPROVEN"
    if len(versions)!=1: return "DUPLICATE_METADATA"
    if versions[0]!=wanted: return "VERSION_MISMATCH"
    return MATCH if spec_state=="MATCH" else "METADATA_SPEC_INCONSISTENT"
def safepath(path,*,directory):
    st=path.lstat()
    return not getattr(st,"st_file_attributes",0)&0x400 and (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode))
def scope():
    if (sys.platform!="win32" or sys.implementation.name!="cpython" or sys.version_info[:2]!=(3,11)
        or struct.calcsize("P")!=8 or not sys.flags.isolated or not sys.flags.dont_write_bytecode): return None
    local=pathlib.Path(os.environ["LOCALAPPDATA"]);venv=local/"GENERAL"/"operador-venv";site=venv/"Lib"/"site-packages";exe=venv/"Scripts"/"python.exe"
    if not local.is_absolute() or pathlib.Path(sys.prefix)!=venv or pathlib.Path(sys.executable)!=exe or sys.prefix==sys.base_prefix: return None
    if not all(safepath(p,directory=True) for p in (local,local/"GENERAL",venv,venv/"Lib",site,venv/"Scripts")) or not safepath(exe,directory=False): return None
    return site
def origin_match(site,module,origin):
    if type(origin) is not str:return False
    p=pathlib.Path(origin)
    return (p in (site/module/"__init__.py",site/(module+".py")) and safepath(p,directory=False)
            and (p.parent==site or safepath(p.parent,directory=True)))
def specstate(site,module):
    try:
        spec=machinery.PathFinder.find_spec(module,[str(site)])
        return "ABSENT" if spec is None else ("MATCH" if origin_match(site,module,spec.origin) else "FOREIGN")
    except Exception: return "UNKNOWN"
def need(ok):
    if not ok:raise ValueError("RECORD_UNPROVEN")
def record_bytes(site,parts,cap):
    p=site
    for part in parts[:-1]:
        p=p/part;need(safepath(p,directory=True))
    p=p/parts[-1];s=p.lstat()
    need(safepath(p,directory=False) and s.st_nlink==1 and 0<=s.st_size<=cap)
    with p.open("rb") as f:b=f.read(cap+1)
    t=p.lstat()
    need(len(b)==s.st_size and len(b)<=cap and (s.st_dev,s.st_ino,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(t.st_dev,t.st_ino,t.st_mode,t.st_nlink,t.st_size,t.st_mtime_ns,t.st_ctime_ns))
    return b

def verify_record(site,module,distribution,wanted):
    di=module+"-"+wanted+".dist-info"
    try:
        need(safepath(site/di,directory=True))
        meta=BytesParser().parsebytes(record_bytes(site,(di,"METADATA"),1048576))
        need(meta.get_all("Name") is not None and len(meta.get_all("Name"))==1 and norm(meta["Name"])==distribution and meta.get_all("Version")==[wanted])
        raw=record_bytes(site,(di,"RECORD"),1048576)
        rows=list(csv.reader(io.StringIO(raw.decode("utf-8"),newline=""),strict=True))
        need(0<len(rows)<=4096)
        seen=set();total=0;generated=False;record_seen=False
        for row in rows:
            need(len(row)==3);name,h,size=row
            need(name and not name.startswith("/") and chr(92) not in name and ":" not in name and chr(0) not in name)
            parts=tuple(name.split("/"))
            need(all(x not in ("",".","..") and x==x.rstrip(" .") and not any(c in x for c in '<>|?*"') and not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?",x,re.I) for x in parts))
            need(name.casefold() not in seen);seen.add(name.casefold())
            in_module=parts[0] in (module,module+".libs",di) or (len(parts)==1 and parts[0]==module+".py")
            pyc=parts[-1].endswith(".pyc") and ((parts[0]==module and "__pycache__" in parts) or (len(parts)==2 and parts[0]=="__pycache__" and parts[1].startswith(module+".")))
            need(in_module or pyc)
            if not h and not size:
                if parts==(di,"RECORD"):record_seen=True
                elif pyc:generated=True
                else:raise ValueError("RECORD_UNPROVEN")
                continue
            need(h.startswith("sha256=") and re.fullmatch(r"0|[1-9][0-9]{0,8}",size) is not None)
            count=int(size);need(count<=16*1024*1024 and total+count<=64*1024*1024)
            b=record_bytes(site,parts,count)
            need(len(b)==count and base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode("ascii")==h[7:]);total+=count
        need(record_seen and (di+"/METADATA").casefold() in seen)
        return "RECORD_HASHED_ENTRIES_MATCH_GENERATED_UNHASHED" if generated else "RECORD_HASHED_ENTRIES_MATCH_ONLY"
    except Exception:return "RECORD_UNPROVEN"

def collect(site):
    entries={}
    for i,x in enumerate(site.iterdir()):
        if i>=4096 or x.name.casefold() in entries:raise ValueError
        entries[x.name.casefold()]=x
    names=set(entries);rows={};records={}
    for name,(module,want) in PINS.items():
        prefix=module.casefold()+"-"
        dirs=[n for n in names if (n.startswith(prefix) or n.startswith(name+"-")) and n.endswith((".dist-info",".egg-info"))]
        expected=module+"-"+want+".dist-info"
        candidates={module.casefold(),(module+".py").casefold(),(module+".libs").casefold()}
        remnant=bool(names&candidates) or bool(dirs) or any(n.startswith(prefix) or n.startswith(name+"-") for n in names)
        if len(dirs)>1:versions=["duplicate","duplicate"]
        elif dirs and dirs[0]!=expected.casefold():versions=["other-version"]
        elif dirs:
            if not safepath(entries[dirs[0]],directory=True):raise ValueError
            meta=BytesParser().parsebytes(record_bytes(site,(expected,"METADATA"),1048576))
            if meta.get_all("Name") is None or len(meta.get_all("Name"))!=1 or norm(meta["Name"])!=name or meta.get_all("Version")!=[want]:
                versions=["other-version"]
            else:versions=[want]
        else:versions=[]
        # Generated remnants prevent a clean absence claim. Read names only, bounded.
        if not versions and "__pycache__" in entries:
            cache=entries["__pycache__"]
            if not safepath(cache,directory=True):raise ValueError
            for i,entry in enumerate(cache.iterdir()):
                if i>=4096:raise ValueError
                if entry.name.casefold().startswith(module.casefold()+"."):remnant=True
        rows[name]=classify(versions,specstate(site,module),remnant,want)
        records[name]=verify_record(site,module,name,want) if rows[name]==MATCH else "RECORD_NOT_CHECKED"
    return rows,records
def importcheck(site):
    try:
        for name in ("typing_extensions","tzdata","certifi","psycopg","psycopg_binary"):
            try:m=importlib.import_module(name)
            except ModuleNotFoundError as e:return "KNOWN_DEPENDENCY_IMPORT_MISSING" if e.name in {x[0] for x in PINS.values()} else "MODULE_IMPORT_MISSING_OTHER"
            except ImportError:return "IMPORT_OR_NATIVE_DLL_REFUSED"
            except OSError as e:return {126:"DLL_MISSING",127:"DLL_ENTRYPOINT",193:"DLL_ARCH",1114:"DLL_INIT"}.get(getattr(e,"winerror",None),"NATIVE_LOAD_REFUSED")
            except Exception:return "IMPORT_OTHER_REFUSED"
            if not origin_match(site,name,m.__file__):return "IMPORT_ORIGIN_MISMATCH"
        pq=importlib.import_module("psycopg").pq
        v=pq.version()
        return "DRIVER_IMPORT_AND_LIBPQ_MATCH" if type(v) is int and v>=170000 and pq.__impl__=="binary" else "LIBPQ_OR_IMPLEMENTATION_REFUSED"
    except Exception:return "DRIVER_READBACK_UNPROVEN"
def result(status="SCOPE_UNPROVEN",packages=None,records=None):
    return {"status":status,"packages":{} if packages is None else packages,"records":{} if records is None else records,"network_calls":0,
            "credential_accessed":False,"writes":0,"sql_queries":0,"repair_authorized":False,
            "postgres_connected":False,"provider_calls":0,"paid_usd":0,"lease_acquired":False}
def run():
    try:
        if any(k.upper().startswith(("PG","SSL_CERT_","OPENSSL_","PSYCOPG_")) or k.upper() in
               ("SSLKEYLOGFILE","REQUESTS_CA_BUNDLE","CURL_CA_BUNDLE") for k in os.environ):
            return result("AMBIENT_CONTEXT_REFUSED")
        site=scope()
        if site is None:return result()
        rows,records=collect(site)
        if any(v=="RECORD_UNPROVEN" for v in records.values()):return result("RECORD_UNPROVEN_STOP",rows,records)
        if all(v==MATCH for v in rows.values()):return result(importcheck(site),rows,records)
        if all(v in (MATCH,MISSING) for v in rows.values()):return result("MISSING_ONLY_NEEDS_REVIEW",rows,records)
        return result("INCONSISTENT_STOP_NO_REPAIR",rows,records)
    except BaseException:return result("INVENTORY_UNPROVEN")
if __name__=="__main__":
    record=run()
    print(json.dumps(record,sort_keys=True,separators=(",",":")),flush=True)
    sys.exit(0 if record["status"]=="DRIVER_IMPORT_AND_LIBPQ_MATCH" else 1)
