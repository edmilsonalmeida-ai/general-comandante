"""Inactive hosted direct TCP authentication comparator; no application SQL."""
import hashlib
import ipaddress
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
EXTRA_SQLSTATES=frozenset(("53300",))  # ERRCODE_TOO_MANY_CONNECTIONS

def error_shape(exc,auth,host,secret,category):
    # Local shape only. Never emit text, length, addresses or unknown SQLSTATE.
    try:
        cls=getattr(sys.modules.get("psycopg"),"Error",None)
        if not isinstance(cls,type) or not isinstance(exc,cls):
            return "NON_PG","UNAVAILABLE"
        state=getattr(exc,"sqlstate",None)
        state_shape=("ABSENT" if state is None else "RECOGNIZED"
                     if type(state) is str and state in (auth.SQLSTATES|EXTRA_SQLSTATES)-{"UNKNOWN"} else "OTHER")
        msg=str(exc)
        if not host or not secret or secret in msg:
            return "REDACTED",state_shape
        if len(msg)>8192 or not msg.isascii():
            return "MALFORMED",state_shape
        line=msg[:-2] if msg.endswith("\r\n") else msg[:-1] if msg.endswith("\n") else msg
        if "\r" in line or "\n" in line:
            return "MULTILINE",state_shape
        if len(msg)>2048 or not line or any(ord(c)<32 or ord(c)==127 for c in line):
            return "MALFORMED",state_shape
        return ("SINGLE_UNKNOWN" if category=="UNKNOWN" else "SINGLE_ALLOWLIST"),state_shape
    except BaseException:
        return "MALFORMED","UNAVAILABLE"

AGG_HEADER="Multiple connection attempts failed. All failures were:"
TCP_HINT="\tIs the server running on that host and accepting TCP/IP connections?"
TCP_REASONS={"Connection refused":"TCP_REFUSED","Connection timed out":"TCP_TIMEOUT",
             "No route to host":"TCP_UNREACHABLE","Network is unreachable":"TCP_UNREACHABLE"}
# Exact fixed option only; Neon documents pooler-specific unsupported startup
# parameters, and upstream PgBouncer client.c emits this fixed form.
OPTION_REASONS={
    "ERROR:  unsupported startup parameter in options: default_transaction_read_only":"STARTUP_OPTION_REFUSED",
    "FATAL:  unsupported startup parameter in options: default_transaction_read_only":"STARTUP_OPTION_REFUSED",
    "ERROR:  unsupported startup parameter: default_transaction_read_only":"STARTUP_OPTION_REFUSED",
    "FATAL:  unsupported startup parameter: default_transaction_read_only":"STARTUP_OPTION_REFUSED",
}
NEON_OPTION_SUFFIX=". Please use unpooled connection or remove this parameter from the startup package. More details: https://neon.com/docs/connect/connection-errors#unsupported-startup-parameter"
# REL_19_0 backend miscinit.c, backend_startup.c and postinit.c.
# Only exact FATAL wire literals verified; no invented proxy ERROR variants.
LIMIT_REASONS={
    'FATAL:  too many connections for role "general_lab_p2_once"':"ROLE_CONNECTION_LIMIT",
    "FATAL:  sorry, too many clients already":"GLOBAL_CONNECTION_LIMIT",
    "FATAL:  remaining connection slots are reserved for roles with the SUPERUSER attribute":"GLOBAL_RESERVED_SLOTS",
    'FATAL:  remaining connection slots are reserved for roles with privileges of the "pg_use_reserved_connections" role':"GLOBAL_RESERVED_SLOTS",
}
EXTRA_CATEGORIES=(frozenset(TCP_REASONS.values())|frozenset(LIMIT_REASONS.values())
                  |{"STARTUP_OPTION_REFUSED","MIXED","DNS_RESOLUTION"})

def safe_reason_text(message,host,secret):
    if (type(message) is not str or len(message)>8192 or not message.isascii()
            or type(host) is not str or re.fullmatch(r"[a-z0-9.-]+",host) is None
            or type(secret) is not str or not secret or secret in message):
        return None
    # CRLF from a Windows library may be canonicalized for grammar only.
    # Reject isolated CR, other controls and DEL; never emit normalized text.
    message=message.replace("\r\n","\n")
    if any((ord(c)<32 and c not in "\n\t") or ord(c)==127 for c in message):
        return None
    return message

def attempt_reason(block,address,auth,host,secret):
    line=block[:-1] if block.endswith("\n") else block
    if line=="connection timeout expired": return "TIMEOUT_MESSAGE"
    # Fixed psycopg generator prefix + fixed libpq host identity grammar.
    prefix=r'(?:connection failed: |connection is bad: )connection to server at "'+re.escape(host)+r'" \(([0-9A-Fa-f:.]+)\), port 5432 failed: '
    match=re.match(prefix,line)
    if match is None: return "UNKNOWN"
    try:
        if ipaddress.ip_address(match.group(1))!=ipaddress.ip_address(address):
            return "UNKNOWN"
    except ValueError:
        return "UNKNOWN"
    reason=line[match.end():]
    if reason.endswith("\n"+TCP_HINT):
        return TCP_REASONS.get(reason[:-len("\n"+TCP_HINT)],"UNKNOWN")
    if reason in TCP_REASONS: return TCP_REASONS[reason]
    if reason in LIMIT_REASONS: return LIMIT_REASONS[reason]
    for known,value in OPTION_REASONS.items():
        if reason==known or reason==known+NEON_OPTION_SUFFIX:
            return value
    # Exact existing approved single-line reason table, including certificate,
    # password/proxy role and channel binding. Unknown details remain unknown.
    return auth.REASONS.get(reason,"UNKNOWN")

def aggregate_reason(message,auth,host,secret):
    value=safe_reason_text(message,host,secret)
    if value is None: return "UNKNOWN",None
    # The preface repeats the last exception verbatim (not another attempt).
    lead,sep,body=value.partition("\n"+AGG_HEADER+"\n")
    if not sep or not lead or AGG_HEADER in lead or AGG_HEADER in body:
        return "UNKNOWN",None
    prefix=r"(?m)^- host: "+re.escape(repr(host))+r", port: 5432, hostaddr: '([0-9A-Fa-f:.]+)': "
    starts=list(re.finditer(prefix,body))
    if not 2<=len(starts)<=8 or starts[0].start()!=0:
        return "UNKNOWN",None
    outcomes=[];last=None
    for i,match in enumerate(starts):
        try: ipaddress.ip_address(match.group(1))
        except ValueError: return "UNKNOWN",None
        end=starts[i+1].start()-1 if i+1<len(starts) else len(body)
        if end<match.end(): return "UNKNOWN",None
        last=body[match.end():end]
        # Malformed descriptors elsewhere cannot be hidden as reason text.
        if not last or any(row.startswith("- host:") for row in last.split("\n")):
            return "UNKNOWN",None
        outcomes.append(attempt_reason(last,match.group(1),auth,host,secret))
    if lead!=last:
        return "UNKNOWN",None
    if "UNKNOWN" in outcomes: return "UNKNOWN",len(outcomes)
    return (outcomes[0] if len(set(outcomes))==1 else "MIXED"),len(outcomes)

def dns_reason(message,host,secret):
    value=safe_reason_text(message,host,secret)
    prefix="failed to resolve host "+repr(host)+": "
    if value is not None and value.startswith(prefix) and value[len(prefix):] in {
        "[Errno -2] Name or service not known",
        "[Errno -3] Temporary failure in name resolution",
    }:
        return "DNS_RESOLUTION"
    return "UNKNOWN"

def single_limit_reason(message,host,secret):
    value=safe_reason_text(message,host,secret)
    if value is None: return "UNKNOWN"
    if value.endswith("\n"): value=value[:-1]
    if "\n" in value or "\t" in value: return "UNKNOWN"
    if value in LIMIT_REASONS: return LIMIT_REASONS[value]
    prefix=r'(?:connection failed: |connection is bad: )connection to server at "'+re.escape(host)+r'"(?: \(([0-9A-Fa-f:.]+)\))?, port 5432 failed: '
    match=re.match(prefix,value)
    if match is None: return "UNKNOWN"
    if match.group(1) is not None:
        try: ipaddress.ip_address(match.group(1))
        except ValueError: return "UNKNOWN"
    return LIMIT_REASONS.get(value[match.end():],"UNKNOWN")

def extra_sqlstate(exc,state):
    try:
        cls=getattr(sys.modules.get("psycopg"),"Error",None)
        value=getattr(exc,"sqlstate",None)
        if isinstance(cls,type) and isinstance(exc,cls) and type(value) is str and value in EXTRA_SQLSTATES:
            return value
    except BaseException:
        pass
    return state

def stop_marker(phase,state,category,shape,state_shape,auth,attempts=None):
    # Exact finite grammar, including for non-connection stages.
    if phase not in PHASES: phase="CONTEXT"
    if auth is None or state not in auth.SQLSTATES|EXTRA_SQLSTATES or category not in auth.CATEGORIES|EXTRA_CATEGORIES:
        state=category="UNKNOWN"
    if shape not in ERROR_SHAPES: shape="MALFORMED"
    if state_shape not in STATE_SHAPES: state_shape="UNAVAILABLE"
    out=("P2_DIRECT_AUTH_STOP "+phase+" SQLSTATE="+state+" CATEGORY="+category+
         " ERROR_SHAPE="+shape+" SQLSTATE_SHAPE="+state_shape)
    if shape=="MULTILINE":
        out+=" ATTEMPTS="+(str(attempts) if type(attempts) is int and 2<=attempts<=8 else "UNKNOWN")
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
        attempts=None
        if phase=="CONNECT_BEGIN" and auth is not None:
            state,category=auth.error_fields(exc,host,secret)
            if state not in auth.SQLSTATES or category not in auth.CATEGORIES:
                state=category="UNKNOWN"
            state=extra_sqlstate(exc,state)
            shape,state_shape=error_shape(exc,auth,host,secret,category)
            if shape=="MULTILINE":
                category,attempts=aggregate_reason(str(exc),auth,host,secret)
            elif shape=="SINGLE_UNKNOWN":
                category=dns_reason(str(exc),host,secret)
                if category=="UNKNOWN": category=single_limit_reason(str(exc),host,secret)
        return 1,stop_marker(phase,state,category,shape,state_shape,auth,attempts)
    finally:
        host=secret=""
        for key in SECRETS: env.pop(key,None)

if __name__=="__main__":
    code,marker=run(os.environ)
    print(marker,flush=True)
    sys.exit(code)
