"""Inactive hosted direct TCP authentication comparator; no application SQL."""
import hashlib
import os
from pathlib import Path
import re
import ssl
import sys
import types
import stat

AUTH_SOURCE="experimentos/winbridge01/p2_temp_role_auth_candidate/auth_only.py"
AUTH_SHA256="6612f4d143f19a6cf20135b614fe210b669ad8072ef7f8d60554305d0b1a211f"
SITE_NAME="general26-p2-direct-auth-site"
SECRETS=frozenset(("GENERAL_LAB_PGHOST","GENERAL_LAB_P2_ONCE_PASSWORD"))
PHASES=frozenset(("CONTEXT","SOURCE","DESTINATION","DRIVER","CA","CONNECT_BEGIN",
                  "CONNECT_RETURNED","CONTEXT_VERIFIED","CLOSED"))
EXPECTED={"P2_DIRECT_AUTH_SCOPE":"EXPIRED_PERMIT_AUTH_ONLY",
          "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/.github/workflows/general26-p2-direct-auth-lab.yml@refs/heads/main",
          "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
          "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_ACTOR":"edmilsonalmeida-ai",
          "GITHUB_ACTOR_ID":"334182461","GITHUB_TRIGGERING_ACTOR":"edmilsonalmeida-ai",
          "GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main",
          "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1",
          "RUNNER_OS":"Linux","RUNNER_ARCH":"X64","RUNNER_ENVIRONMENT":"github-hosted"}

class Refusal(Exception): pass

def need(ok):
    if not ok: raise Refusal()

def loader_env_ok(env,base):
    # Pinned setup-python action on Linux exports its exact installDir/lib.
    # Refuse any additional loader directory or LD_* variable.
    if any(k.upper().startswith("LD_") and k!="LD_LIBRARY_PATH" for k in env):
        return False
    value=env.get("LD_LIBRARY_PATH")
    return value is None or value==str(base/"lib")


def context(env):
    need(sys.platform=="linux" and sys.version_info[:2]==(3,11)
         and sys.flags.isolated==1 and sys.flags.no_site==1
         and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0)
    need(all(env.get(k)==v for k,v in EXPECTED.items()))
    need(env.get("RUNNER_DEBUG")!="1" and env.get("GITHUB_WORKFLOW_SHA")==env.get("GITHUB_SHA")
         and re.fullmatch("[a-f0-9]{40}",env.get("GITHUB_SHA","")) is not None)
    gate=env.get("P2_AUTH_OWNER_GATE_SHA256","")
    need(type(gate) is str and re.fullmatch("[a-f0-9]{64}",gate) is not None and gate!="0"*64)
    need(not any(k.upper().startswith(("PG","SSL_CERT_","OPENSSL_","PSYCOPG_"))
        or k.upper()=="SSLKEYLOGFILE" or (k.upper().startswith("GENERAL_LAB_") and k.upper() not in SECRETS)
        for k in env))
    base=Path(sys.base_prefix);cache=Path(env["RUNNER_TOOL_CACHE"])
    need(base.resolve(strict=True)==base and base.parent.parent==cache/"Python"
         and base.name=="x64" and re.fullmatch(r"3\.11\.\d+",base.parent.name) is not None
         and env.get("pythonLocation")==str(base) and loader_env_ok(env,base))
    root=Path(env["GITHUB_WORKSPACE"]);temp=Path(env["RUNNER_TEMP"])
    need(root.is_absolute() and root.resolve(strict=True)==root
         and temp.is_absolute() and temp.resolve(strict=True)==temp)
    need(Path(__file__).resolve()==root/"experimentos/winbridge01/p2_direct_auth_candidate/direct_auth.py")
    site=temp/SITE_NAME
    need(site.is_dir() and not site.is_symlink() and site.resolve(strict=True)==site
         and site.stat().st_uid==os.getuid() and site.stat().st_mode&0o077==0)
    return root,site

def load_auth(root):
    path=root/AUTH_SOURCE
    need(path.resolve(strict=True)==path and path.is_file() and not path.is_symlink())
    raw=path.read_bytes()
    need(len(raw)<131072 and hashlib.sha256(raw).hexdigest()==AUTH_SHA256)
    module=types.ModuleType("p2_direct_fixed_auth")
    module.__file__=str(path)
    exec(compile(raw,str(path),"exec"),module.__dict__)
    need(module.ROLE=="general_lab_p2_once" and module.SECRETS==SECRETS)
    return module

def actual_libpq(observe=lambda stage,value=None:None):
    # Verify the actual mapped system library, not a claimed filename or a
    # Windows signature. Never emit paths or map contents.
    observe("MAP_SHAPE")
    found=set()
    for line in Path("/proc/self/maps").read_text(encoding="ascii").splitlines():
        parts=line.split(None,5)
        if len(parts)==6 and "/libpq.so." in parts[5]:
            found.add(parts[5])
    need(len(found)==1)
    observe("MAP_PATH")
    path=Path(found.pop())
    need(re.fullmatch(r"/usr/lib/x86_64-linux-gnu/libpq\.so\.5(?:\.\d+)*",str(path)) is not None
         and path.resolve(strict=True)==path)
    observe("OWNERSHIP")
    for part in [path,*path.parents]:
        info=part.stat()
        need(info.st_uid==0 and info.st_mode&0o022==0)
    need(stat.S_ISREG(path.stat().st_mode))

def supported_libpq(version):
    # Exact hosted 19.0 observed in credentialless CI 52539966663.
    # PostgreSQL 19 documents require channel binding and verify-full/system CA.
    return type(version) is int and (160000<=version<190000 or version==190000)

def verified_driver(site,mark,observe=lambda stage,value=None:None):
    observe("IMPORT")
    need("psycopg" not in sys.modules)
    sys.path.insert(0,str(site))
    os.environ["PSYCOPG_IMPL"]="python"
    import certifi,psycopg
    import importlib.metadata
    observe("METADATA")
    need(psycopg.pq.__impl__=="python" and importlib.metadata.version("psycopg")=="3.3.11"
         and importlib.metadata.version("certifi")=="2026.10.23")
    observe("ORIGIN")
    need(site in Path(psycopg.__file__).resolve(strict=True).parents
         and site in Path(certifi.__file__).resolve(strict=True).parents)
    observe("VERSION")
    version=psycopg.pq.version()
    observe("VERSION",version)
    need(supported_libpq(version))
    actual_libpq(observe)
    observe("CA")
    mark("CA")
    ca=Path(certifi.where()).resolve(strict=True)
    need(ca==site/"certifi"/"cacert.pem")
    ctx=ssl.create_default_context(cafile=str(ca))
    need(ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and ctx.keylog_filename is None)
    os.environ["SSL_CERT_FILE"]=str(ca)
    return psycopg,version

ERROR_SHAPES=frozenset(("NOT_APPLICABLE","NON_PG","REDACTED","MALFORMED",
                       "MULTILINE","SINGLE_UNKNOWN","SINGLE_ALLOWLIST"))
STATE_SHAPES=frozenset(("ABSENT","RECOGNIZED","OTHER","UNAVAILABLE"))

def error_shape(exc,auth,host,secret,category):
    # Local shape only. Never emit text, length, addresses or unknown SQLSTATE.
    try:
        cls=getattr(sys.modules.get("psycopg"),"Error",None)
        if not isinstance(cls,type) or not isinstance(exc,cls):
            return "NON_PG","UNAVAILABLE"
        state=getattr(exc,"sqlstate",None)
        state_shape=("ABSENT" if state is None else "RECOGNIZED"
                     if type(state) is str and state in auth.SQLSTATES-{"UNKNOWN"} else "OTHER")
        msg=str(exc)
        if not host or not secret or secret in msg:
            return "REDACTED",state_shape
        if len(msg)>2048 or not msg.isascii():
            return "MALFORMED",state_shape
        line=msg[:-2] if msg.endswith("\r\n") else msg[:-1] if msg.endswith("\n") else msg
        if "\r" in line or "\n" in line:
            return "MULTILINE",state_shape
        if not line or any(ord(c)<32 or ord(c)==127 for c in line):
            return "MALFORMED",state_shape
        return ("SINGLE_UNKNOWN" if category=="UNKNOWN" else "SINGLE_ALLOWLIST"),state_shape
    except BaseException:
        return "MALFORMED","UNAVAILABLE"

def stop_marker(phase,state,category,shape,state_shape,auth):
    # Exact finite grammar, including for non-connection stages.
    if phase not in PHASES: phase="CONTEXT"
    if auth is None or state not in auth.SQLSTATES or category not in auth.CATEGORIES:
        state=category="UNKNOWN"
    if shape not in ERROR_SHAPES: shape="MALFORMED"
    if state_shape not in STATE_SHAPES: state_shape="UNAVAILABLE"
    out=("P2_DIRECT_AUTH_STOP "+phase+" SQLSTATE="+state+" CATEGORY="+category+
         " ERROR_SHAPE="+shape+" SQLSTATE_SHAPE="+state_shape)
    need(len(out)<=256 and out.isascii() and "\n" not in out and "\r" not in out)
    return out

def secret_shape(secret):
    # Reject only; never trim, normalize, hash, measure or emit the secret.
    if type(secret) is not str or not secret:
        return "SECRET_INVALID"
    if "\r" in secret or "\n" in secret:
        return "SECRET_LINEBREAK"
    if secret[0].isspace() or secret[-1].isspace():
        return "SECRET_EDGE_WS"
    return "OK"

def run(env):
    phase="CONTEXT";host=secret="";auth=None
    def mark(value):
        nonlocal phase
        need(value in PHASES);phase=value
    try:
        root,site=context(env)
        mark("SOURCE")
        auth=load_auth(root)
        mark("DESTINATION")
        host,secret=auth.credentials(env)
        # The existing auth function pops both secrets before any driver import.
        need(not any(k in os.environ for k in SECRETS))
        credential_shape=secret_shape(secret)
        if credential_shape!="OK":
            # A closed pre-driver refusal; no connection or other effects.
            need(credential_shape in {"SECRET_INVALID","SECRET_LINEBREAK","SECRET_EDGE_WS"})
            return 1,"P2_DIRECT_AUTH_STOP DESTINATION SECRET_SHAPE="+credential_shape
        mark("DRIVER")
        pg,version=verified_driver(site,mark)
        auth.connect_and_close(pg,host,secret,mark)
        need(phase=="CLOSED")
        return 0,"P2_DIRECT_AUTH_MATCH libpq_version="+str(version)+" connection_api_calls=1 tls_context_verified=true closed=true application_sql=0 permit_calls=0"
    except BaseException as exc:
        state=category="UNKNOWN"
        shape,state_shape="NOT_APPLICABLE","UNAVAILABLE"
        if phase=="CONNECT_BEGIN" and auth is not None:
            state,category=auth.error_fields(exc,host,secret)
            if state not in auth.SQLSTATES or category not in auth.CATEGORIES:
                state=category="UNKNOWN"
            shape,state_shape=error_shape(exc,auth,host,secret,category)
        return 1,stop_marker(phase,state,category,shape,state_shape,auth)
    finally:
        host=secret=""
        for key in SECRETS: env.pop(key,None)

if __name__=="__main__":
    code,marker=run(os.environ)
    print(marker,flush=True)
    sys.exit(code)
