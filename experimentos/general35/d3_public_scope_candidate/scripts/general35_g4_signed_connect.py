"""Verified signed-client seam for G4 only. No new grants or credentials."""
import os,re,sys,ctypes,stat
from ctypes import wintypes
from pathlib import Path
from hashlib import sha256
from core.ring9_runtime import require as _require
from core.p2_windows_store35 import Native
HOST_PIN="4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69"
VERIFY_PROBE='import pathlib,sys,os,ctypes,ctypes.util\nfrom ctypes import wintypes\nkernel=ctypes.windll.kernel32\ndef loaded_modules():\n    kernel.GetCurrentProcess.restype=wintypes.HANDLE\n    kernel.K32EnumProcessModules.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.HMODULE),wintypes.DWORD,ctypes.POINTER(wintypes.DWORD))\n    kernel.K32EnumProcessModules.restype=wintypes.BOOL\n    fn=kernel.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD\n    handles=(wintypes.HMODULE*1024)();needed=wintypes.DWORD()\n    assert kernel.K32EnumProcessModules(kernel.GetCurrentProcess(),handles,ctypes.sizeof(handles),ctypes.byref(needed))\n    assert 0<needed.value<=ctypes.sizeof(handles) and needed.value%ctypes.sizeof(wintypes.HMODULE)==0\n    result=set()\n    for h in handles[:needed.value//ctypes.sizeof(wintypes.HMODULE)]:\n        b=ctypes.create_unicode_buffer(32768);n=fn(h,b,len(b));assert 0<n<len(b)\n        result.add(pathlib.Path(b.value).resolve(strict=True))\n    return result\nbaseline=loaded_modules()\nsite=pathlib.Path(os.environ["G4_SITE_DIR"]).resolve(strict=True)\nsys.path.insert(0,str(site))\nimport ssl\nclient=pathlib.Path(os.environ["G4_CLIENT_DIR"]).resolve(strict=True)\nhandle=os.add_dll_directory(str(client))\nassert pathlib.Path(ctypes.util.find_library("libpq.dll")).resolve(strict=True)==client/"libpq.dll"\nimport certifi,psycopg,typing_extensions,tzdata\nassert all(site in pathlib.Path(x.__file__).resolve(strict=True).parents for x in (psycopg,certifi,typing_extensions,tzdata))\nfrom psycopg.pq import _pq_ctypes\nlib=_pq_ctypes.pq\nfrom importlib.metadata import version\nassert version(\'psycopg\')==\'3.3.11\'\nassert version(\'typing-extensions\')==\'4.16.0\' and version(\'tzdata\')==\'2026.6\' and version(\'certifi\')==\'2026.10.23\'\nassert psycopg.pq.__impl__==\'python\' and psycopg.pq.version()>=170000\n# Inspect the actual loaded libpq via the Windows module handle.\nfrom ctypes import wintypes\nfn=ctypes.windll.kernel32.GetModuleFileNameW;fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD\nbuf=ctypes.create_unicode_buffer(32768);n=fn(lib._handle,buf,len(buf))\nassert 0<n<len(buf) and pathlib.Path(buf.value).resolve(strict=True)==client/\'libpq.dll\'\nassert psycopg.pq.version()==lib.PQlibVersion()\nassert psycopg.pq.version()==180007\nnew=loaded_modules()-baseline\nwin=pathlib.Path(os.environ["SYSTEMROOT"]).resolve(strict=True)\ntrusted=(win/"System32",win/"WinSxS",pathlib.Path(sys.base_prefix).resolve(strict=True))\nassert all(p.parent==client or any(q in p.parents for q in trusted) for p in new)\nassert client/"libpq.dll" in loaded_modules()\nca=pathlib.Path(certifi.where()).resolve(strict=True)\nassert site in ca.parents\nctx=ssl.create_default_context(cafile=str(ca))\nassert ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None\n'

def require(ok,_reason):
    _require(bool(ok))

def client_paths():
    root=Native().local()/"GENERAL-G4-SIGNED-CLIENT-18-7"
    site=root/"site";client=root/"client"
    require(Path(os.environ["G4_SITE_DIR"])==site and site.resolve(strict=True)==site and
            Path(os.environ["G4_CLIENT_DIR"])==client and client.resolve(strict=True)==client,"path")
    return site,client

def regular_path(p,directory):
    meta=p.lstat()
    require(not getattr(meta,"st_file_attributes",0)&0x400 and p.resolve(strict=True)==p
            and (stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode)),"path")

def boot(workflow_id,source_sha,code_pin):
    try:
        host=os.environ.pop("PGHOST");pw=os.environ.pop("PGPASSWORD")
        require(host and pw,"credentials")
        require(sys.platform=="win32" and sys.version_info[:2]==(3,11) and
                sys.flags.isolated==1 and sys.flags.dont_write_bytecode==1 and
                sys.flags.no_site==1 and sys.flags.optimize==0,"context")
        local=Native().local()
        old=local/"GENERAL"/"operador-venv";legacy=old/"Lib"/"site-packages"
        exe=old/"Scripts"/"python.exe"
        for d in (local,local/"GENERAL",old,old/"Lib",legacy,old/"Scripts"):
            regular_path(d,True)
        regular_path(exe,False)
        require(Path(sys.executable)==exe,"context")
        regular_path(old/"pyvenv.cfg",False)
        cfg=(old/"pyvenv.cfg").read_bytes()
        require(len(cfg)<=4096 and [line.partition("=")[2].strip().lower() for line in cfg.decode("utf-8-sig").splitlines() if line.partition("=")[0].strip().lower()=="include-system-site-packages"]==["false"],"context")
        site,client=client_paths()
        require(os.environ.get("PSYCOPG_IMPL")=="python" and os.environ.get("PATH")==str(client)+os.pathsep+str(Path(os.environ["SYSTEMROOT"])/"System32"),"context")
        require(not any(k.split(".")[0] in ("psycopg","psycopg_binary","psycopg_c","certifi","typing_extensions","tzdata","cryptography") for k in sys.modules),"context")
        # Exact legacy site path, not site.main or processing .pth startup hooks.
        sys.path.append(str(legacy))
        namespace={"__name__":"_g4_signed_verified"}
        exec(compile(VERIFY_PROBE,"<reviewed-signed-driver>","exec"),namespace)
        require(namespace["site"]==site and namespace["client"]==client,"driver")
        # Existing prerequisite, never reinstall or replace cryptography.
        import cryptography
        from importlib.metadata import version
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        require(version("cryptography")=="51.0.1" and legacy in Path(cryptography.__file__).resolve(strict=True).parents,"legacy crypto")
        # namespace retains DLL directory handle across launch.
        from scripts.general35_g4_native_preflight import launch
        os.environ.update(PGHOST=host,PGPASSWORD=pw)
        del host,pw
        try:return launch(workflow_id,source_sha,code_pin)
        finally:
            os.environ.pop("PGHOST",None);os.environ.pop("PGPASSWORD",None)
    except BaseException:
        print("G4_NATIVE_PREFLIGHT_STOP SIGNED_RUNTIME RECONCILE_READ_ONLY",flush=True)
        return 1

def connect_host(host, password):
    require(
        host
        and re.fullmatch(r"[a-z0-9.-]+\.neon\.tech", host)
        and sha256(host.encode("ascii")).hexdigest() == HOST_PIN
        and password,
        "destination",
    )
    from importlib.metadata import version

    import certifi
    import psycopg

    site,client=client_paths()
    require(psycopg.pq.__impl__=="python" and psycopg.pq.version()==180007
            and version("psycopg")=="3.3.11" and version("certifi")=="2026.10.23"
            and all(site in Path(m.__file__).resolve(strict=True).parents for m in (psycopg,certifi)), "driver")
    ca=Path(certifi.where()).resolve(strict=True)
    require(ca==site/"certifi"/"cacert.pem", "trust")
    from psycopg.pq import _pq_ctypes
    fn=ctypes.windll.kernel32.GetModuleFileNameW
    fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD);fn.restype=wintypes.DWORD
    buf=ctypes.create_unicode_buffer(32768);n=fn(_pq_ctypes.pq._handle,buf,len(buf))
    require(0<n<len(buf) and Path(buf.value).resolve(strict=True)==client/"libpq.dll","driver")
    for name in list(os.environ):
        if name.upper().startswith(("PG", "SSL_CERT_", "OPENSSL_")):
            del os.environ[name]
    os.environ["SSL_CERT_FILE"] = str(ca)
    conn = psycopg.connect(
        host=host,
        port=5432,
        dbname="general_lab",
        user="general35_host",
        password=password,
        sslmode="verify-full",
        sslrootcert="system",
        channel_binding="require",
        gssencmode="disable",
        prepare_threshold=None,
        connect_timeout=12,
        autocommit=True,
        options="-c statement_timeout=15000 -c lock_timeout=5000",
        application_name="GENERAL35-broker-lab",
    )
    try:
        require(
            conn.pgconn.ssl_in_use
            and conn.info.host == host
            and conn.info.port == 5432
            and conn.info.user == "general35_host"
            and conn.info.dbname == "general_lab",
            "transport",
        )
        return conn
    except BaseException:
        conn.close()
        raise

