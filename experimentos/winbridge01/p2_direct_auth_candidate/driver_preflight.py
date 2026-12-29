"""Public disposable credentialless driver/CA observation; no connections."""
import hashlib
import os
from pathlib import Path
import re
import sys
import types

STAGES=frozenset(("CONTEXT","SOURCE","IMPORT","METADATA","ORIGIN","VERSION",
                  "MAP_SHAPE","MAP_PATH","OWNERSHIP","CA","FORMATTER"))
BRANCH="lab/p2-multiline-diagnostic-20261229"
SOURCE_SHA256="f4c7b059440cc75c253aad308d2694d8d4a684f882ab8324f70c12e111cd78e7"

def verify_formatter(module,pg,root):
    # Execute real pinned psycopg 3.3.11's formatter with DNS and TCP entry
    # points both mocked; no real socket/DNS, no credential or SQL.
    from unittest.mock import patch
    import psycopg.connection as pc
    import socket
    host="fixture.invalid";secret="SYNTHETIC_ONLY_FIXTURE"
    auth=module.load_auth(root)
    observed=[]
    addresses=("192.0.2.1","2001:db8::2")
    attempts=[{"host":host,"port":5432,"hostaddr":addr} for addr in addresses]
    def fake_attempt(conninfo,timeout):
        i=len(observed)
        if i>=len(addresses): raise RuntimeError()
        observed.append(i)
        addr=addresses[i]
        raise pg.OperationalError('connection failed: connection to server at "'+host+'" ('+addr+'), port 5432 failed: ERROR:  password authentication failed for user \'general_lab_p2_once\'')
    with patch.object(pc,"conninfo_attempts",return_value=attempts) as resolve,patch.object(pg.Connection,"_connect_attempt",side_effect=fake_attempt),patch.object(socket,"getaddrinfo",side_effect=RuntimeError),patch.object(socket,"socket",side_effect=RuntimeError):
        try:
            pg.Connection.connect(host=host,port=5432,user="fixture",dbname="fixture")
        except pg.OperationalError as exc:
            if module.aggregate_reason(str(exc),auth,host,secret)!=("PROXY_PASSWORD_AUTH_REFUSED",2):
                raise RuntimeError() from None
        else:
            raise RuntimeError()
        if observed!=[0,1] or resolve.call_count!=1: raise RuntimeError()

def run(env):
    stage="CONTEXT";version=None
    def observe(name,value=None):
        nonlocal stage,version
        if name not in STAGES: raise RuntimeError()
        stage=name
        if type(value) is int and 100000<=value<=999999:
            version=value
    try:
        if not (sys.platform=="linux" and sys.version_info[:2]==(3,11)
                and sys.flags.isolated==1 and sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1):
            raise RuntimeError()
        expected={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"pull_request",
                  "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
                  "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_HEAD_REF":BRANCH,
                  "GITHUB_BASE_REF":"main","RUNNER_OS":"Linux","RUNNER_ARCH":"X64",
                  "RUNNER_ENVIRONMENT":"github-hosted","GITHUB_RUN_ATTEMPT":"1"}
        if not all(env.get(k)==v for k,v in expected.items()): raise RuntimeError()
        if not re.fullmatch(r"refs/pull/[0-9]+/merge",env.get("GITHUB_REF","")): raise RuntimeError()
        if any(k.upper().startswith(("GENERAL_LAB_","PG","SSL_CERT_","OPENSSL_","PSYCOPG_"))
               or k.upper()=="SSLKEYLOGFILE" for k in env): raise RuntimeError()
        if env.get("RUNNER_DEBUG")=="1": raise RuntimeError()
        root=Path(env["GITHUB_WORKSPACE"]);temp=Path(env["RUNNER_TEMP"])
        base=Path(sys.base_prefix)
        if not (root.resolve(strict=True)==root and temp.resolve(strict=True)==temp
                and base.resolve(strict=True)==base and base.parent.parent==Path(env["RUNNER_TOOL_CACHE"])/"Python"
                and base.name=="x64" and re.fullmatch(r"3\.11\.\d+",base.parent.name)
                and env.get("pythonLocation")==str(base)):
            raise RuntimeError()
        stage="SOURCE"
        path=root/"experimentos/winbridge01/p2_direct_auth_candidate/direct_auth.py"
        if path.resolve(strict=True)!=path or not path.is_file(): raise RuntimeError()
        raw=path.read_bytes()
        if len(raw)>65536 or hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256: raise RuntimeError()
        module=types.ModuleType("p2_direct_driver_fixture")
        module.__file__=str(path)
        exec(compile(raw,str(path),"exec"),module.__dict__)
        if not module.loader_env_ok(env,base): raise RuntimeError()
        site=temp/module.SITE_NAME
        if not (site.is_dir() and not site.is_symlink() and site.resolve(strict=True)==site
                and site.stat().st_uid==os.getuid() and site.stat().st_mode&0o077==0): raise RuntimeError()
        pg,actual=module.verified_driver(site,lambda name:None,observe)
        if stage!="CA" or actual!=version: raise RuntimeError()
        stage="FORMATTER"
        verify_formatter(module,pg,root)
        return 0,"P2_DIRECT_DRIVER_MATCH libpq_version="+str(version)+" ca_verified=true connection_calls=0 formatter_fixture=true"
    except BaseException:
        return 1,"P2_DIRECT_DRIVER_STOP stage="+stage+" libpq_version="+(str(version) if version is not None else "UNKNOWN")+" connection_calls=0"

if __name__=="__main__":
    code,line=run(os.environ)
    print(line,flush=True)
    sys.exit(code)
