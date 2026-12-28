"""G4 native dependency/trust diagnosis only. Never connects to PostgreSQL."""
import json
import os
import ssl
import stat
import sys
from pathlib import Path
from importlib.metadata import version

def result(status):
    return {"status": status, "credential_accessed": False, "postgres_connected": False,
            "network_calls": 0, "queries": 0, "lease_acquired": False,
            "actor_calls": 0, "provider_calls": 0, "writes": 0,
            "dispatch_authorized": False, "paid_usd": 0}

def diagnose(*,load_driver,load_certifi,prefix,context_factory):
    try: driver=load_driver()
    except Exception: return result("PSYCOPG_IMPORT_REFUSED")
    try: libpq=driver.pq.version()
    except Exception: return result("LIBPQ_VERSION_UNPROVEN")
    if type(libpq) is not int or libpq<170000: return result("LIBPQ_VERSION_REFUSED")
    try: certifi,package_version=load_certifi()
    except Exception: return result("CERTIFI_IMPORT_OR_METADATA_REFUSED")
    if package_version!="2026.10.23": return result("CERTIFI_VERSION_REFUSED")
    try:
        ca=Path(certifi.where()).resolve(strict=True)
        root=Path(prefix).resolve(strict=True)
        if root not in ca.parents: return result("CA_OUTSIDE_INTERPRETER")
        before=ca.stat()
        if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=1048576:
            return result("CA_FILE_REFUSED")
        with ca.open("rb") as f:
            if not f.read(1): return result("CA_FILE_REFUSED")
        after=ca.stat()
        if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):
            return result("CA_FILE_DRIFT")
    except Exception: return result("CA_FILE_UNPROVEN")
    try: ctx=context_factory(cafile=str(ca))
    except Exception: return result("PYTHON_CA_PARSE_REFUSED")
    if ctx.check_hostname is not True or ctx.verify_mode!=ssl.CERT_REQUIRED or ctx.keylog_filename is not None:
        return result("PYTHON_CA_CONTEXT_REFUSED")
    return result("TLS_STATIC_PREREQUISITES_MATCH_ONLY")

def native():
    if sys.platform!="win32" or not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        return result("NATIVE_CONTEXT_REFUSED")
    if any(k.upper().startswith(("PG","SSL_CERT_","OPENSSL_")) or k.upper() in
           ("SSLKEYLOGFILE","REQUESTS_CA_BUNDLE","CURL_CA_BUNDLE") for k in os.environ):
        return result("AMBIENT_CONTEXT_REFUSED")
    def driver():
        import psycopg
        return psycopg
    def ca():
        import certifi
        return certifi,version("certifi")
    return diagnose(load_driver=driver,load_certifi=ca,prefix=sys.prefix,context_factory=ssl.create_default_context)

if __name__=="__main__":
    try: record=native()
    except BaseException: record=result("STATIC_UNCLASSIFIED")
    print(json.dumps(record,sort_keys=True,separators=(",",":")),flush=True)
    sys.exit(0 if record["status"]=="TLS_STATIC_PREREQUISITES_MATCH_ONLY" else 1)
