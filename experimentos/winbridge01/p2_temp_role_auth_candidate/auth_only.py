"""Inactive authentication-only diagnostic for the existing temporary LAB role.

No permit, reservation, application SQL, key, provider, ACL or role action.
The prospective entrypoint requires its own separately reviewed protected run.
"""
import ctypes
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys

ROLE="general_lab_p2_once"
HOST_PIN="4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69"
SECRETS=frozenset(("GENERAL_LAB_PGHOST","GENERAL_LAB_P2_ONCE_PASSWORD"))
CONTEXT=frozenset(("SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA",
    "TEMP","TMP","USERNAME","COMPUTERNAME","RUNNER_NAME","RUNNER_ENVIRONMENT",
    "RUNNER_OS","RUNNER_ARCH","GITHUB_REPOSITORY","GITHUB_REPOSITORY_ID",
    "GITHUB_REF","GITHUB_EVENT_NAME","GITHUB_RUN_ATTEMPT","GITHUB_ACTOR",
    "GITHUB_ACTOR_ID","GITHUB_TRIGGERING_ACTOR","GITHUB_ACTIONS","GITHUB_RUN_ID",
    "GITHUB_SHA","GITHUB_WORKFLOW_SHA","GITHUB_WORKFLOW_REF","P2_TEMP_AUTH_SCOPE","P2_AUTH_OWNER_GATE_SHA256"))
STAGES=frozenset(("CONTEXT","DESTINATION","DRIVER","CA","CONNECT_BEGIN",
    "CONNECT_RETURNED","CONTEXT_VERIFIED","CLOSED","PARENT_POLICY","PARENT_CLIENT_ROOT",
    "PARENT_MANIFEST","PARENT_SIGNATURES","PARENT_DLL_FENCE","PARENT_POST_FENCE",
    "PARENT_SPAWN","PARENT_CHILD_UNPROVEN"))
SQLSTATES=frozenset(("28P01","28000","08001","08003","08004","08006","08007",
                     "08P01","57P03","42501","57014","P0001","UNKNOWN"))
# Fixed English reason literals from official PostgreSQL REL_18_7 source.
# Unknown locale, additional text, mixed/multiple errors => UNKNOWN.
REASONS={
    "server does not support SSL, but SSL was required":"SSL_REQUIRED_UNAVAILABLE",
    "server sent an error response during SSL exchange":"SSL_NEGOTIATION_ERROR",
    "SSL SYSCALL error: EOF detected":"TLS_EOF",
    "SSL connection has been closed unexpectedly":"TLS_CLOSED",
    "SSL error: certificate verify failed: unable to get local issuer certificate":"TLS_CA",
    "channel binding required, but SSL not in use":"CHANNEL_BINDING",
    "channel binding is required, but client does not support it":"CHANNEL_BINDING",
    "channel binding required but not supported by server's authentication request":"CHANNEL_BINDING",
    "channel binding is required, but server did not offer an authentication method that supports channel binding":"CHANNEL_BINDING",
    "channel binding required, but server authenticated client without channel binding":"CHANNEL_BINDING",
    "server offered SCRAM-SHA-256-PLUS authentication over a non-SSL connection":"CHANNEL_BINDING",
    'FATAL:  password authentication failed for user "general_lab_p2_once"':"PASSWORD_AUTH_REFUSED",
    # Neon proxy exact documented ERROR spelling, distinct from Pg FATAL.
    # https://neon.com/docs/connect/connection-errors
    "ERROR:  password authentication failed for user 'general_lab_p2_once'":"PROXY_PASSWORD_AUTH_REFUSED",
    'FATAL:  role "general_lab_p2_once" is not permitted to log in':"ROLE_LOGIN_REFUSED",
    "timeout expired":"TIMEOUT_MESSAGE",
    "connection timeout expired":"TIMEOUT_MESSAGE",
}
CATEGORIES=frozenset(REASONS.values())|{"DNS","TIMEOUT_CLASS","UNKNOWN"}
MATCH="P2_TEMP_AUTH_MATCH"

class Refusal(Exception):
    pass

def need(ok):
    if not ok:
        raise Refusal()

def classify_message(message, host, secret):
    # The fixed host/address wrapper is parsed without ever returning its
    # contents. This is a diagnostic message shape, not proof of root cause.
    if (type(message) is not str or len(message)>2048 or not message.isascii()
            or type(host) is not str or not host or type(secret) is not str or not secret
            or secret in message):
        return "UNKNOWN"
    line=message[:-2] if message.endswith("\r\n") else message[:-1] if message.endswith("\n") else message
    if "\n" in line or "\r" in line or any(ord(c)<32 for c in line):
        return "UNKNOWN"
    # psycopg 3.3.11 generators.py wraps a single libpq failure with one
    # of these two fixed prefixes. No nested/unknown wrapper is accepted.
    for wrapper in ("connection failed: ","connection is bad: "):
        if line.startswith(wrapper):
            line=line[len(wrapper):]
            break
    dns='could not translate host name "'+host+'" to address: No such host is known.'
    if line==dns:
        return "DNS"
    prefix='connection to server at "'+host+'"'
    if line.startswith(prefix):
        tail=line[len(prefix):]
        if tail.startswith(" ("):
            address,sep,tail=tail[2:].partition(")")
            if not sep:
                return "UNKNOWN"
            try: ipaddress.ip_address(address)
            except ValueError: return "UNKNOWN"
        marker=", port 5432 failed: "
        if not tail.startswith(marker):
            return "UNKNOWN"
        line=tail[len(marker):]
    # Exact reason equality, not arbitrary regex or substring matching.
    return REASONS.get(line,"UNKNOWN")

def error_fields(exc, host, secret):
    try:
        module=sys.modules.get("psycopg")
        cls=getattr(module,"Error",None)
        if not isinstance(cls,type) or not isinstance(exc,cls):
            return "UNKNOWN","UNKNOWN"
        state=getattr(exc,"sqlstate",None)
        state=state if type(state) is str and state in SQLSTATES else "UNKNOWN"
        category=classify_message(str(exc),host,secret)
        timeout=getattr(getattr(module,"errors",None),"ConnectionTimeout",None)
        if isinstance(timeout,type) and type(exc) is timeout and category=="TIMEOUT_MESSAGE":
            category="TIMEOUT_CLASS"
        return state,category
    except BaseException:
        return "UNKNOWN","UNKNOWN"

def stop(phase,state="UNKNOWN",category="UNKNOWN"):
    return "P2_TEMP_AUTH_STOP "+(phase if phase in STAGES else "CONTEXT")+" SQLSTATE="+(
        state if state in SQLSTATES else "UNKNOWN")+" CATEGORY="+(category if category in CATEGORIES else "UNKNOWN")

def parse_child(code,raw,err):
    if type(raw) is not bytes or len(raw)>256 or err or type(code) is not int:
        return None
    if raw.endswith(b"\r\n"): raw=raw[:-2]
    elif raw.endswith(b"\n"): raw=raw[:-1]
    else: return None
    if code==0 and raw==MATCH.encode("ascii"):
        return MATCH
    if code!=1:
        return None
    for phase in STAGES:
        for state in SQLSTATES:
            for category in CATEGORIES:
                text=stop(phase,state,category)
                if raw==text.encode("ascii"):
                    return text
    return None

def valid_gate(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}',value) is not None and value!='0'*64


def context(env):
    expected={"P2_TEMP_AUTH_SCOPE":"EXPIRED_PERMIT_AUTH_ONLY",
        "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/.github/workflows/general26-p2-temp-role-auth-lab.yml@refs/heads/main",
        "GITHUB_ACTIONS":"true","GITHUB_REPOSITORY_ID":"1389293938","GITHUB_ACTOR_ID":"334182461",
        "GITHUB_TRIGGERING_ACTOR":"edmilsonalmeida-ai","RUNNER_OS":"Windows","RUNNER_ARCH":"X64"}
    need(all(env.get(k)==v for k,v in expected.items()))
    # External owner attestation commitment only; no runtime access or
    # claim that the database precondition was independently verified here.
    gate=env.get("P2_AUTH_OWNER_GATE_SHA256","")
    need(valid_gate(gate))
    need(sys.platform=="win32" and sys.flags.isolated==1 and sys.flags.no_site==1
         and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0
         and env.get("GITHUB_WORKFLOW_SHA")==env.get("GITHUB_SHA"))
    need(not any(k.upper().startswith(("PG","OPENSSL_","SSL_CERT_","PSYCOPG_"))
        or k.upper()=="SSLKEYLOGFILE" or (k.upper().startswith("GENERAL_LAB_") and k.upper() not in SECRETS)
        for k in env))
    venv=Path(env["LOCALAPPDATA"])/"GENERAL"/"operador-venv"
    py=venv/"Scripts/python.exe"
    need(Path(sys.executable)==py and py.resolve(strict=True)==py)
    sys.path.append(str(venv/"Lib/site-packages"))
    here=Path(__file__).resolve().parent
    winbridge=here.parent
    root=winbridge.parents[1]
    for item in (str(root),str(winbridge),str(winbridge/"p2_diag_integration_candidate")):
        if item not in sys.path: sys.path.insert(0,item)
    from scripts import general26_handoff_lab as h
    h.context(env);h.host("producer",env)
    need(re.fullmatch("[0-9a-f]{40}",env["GITHUB_SHA"]) is not None)
    return py

def child_environment(env):
    result={k:env[k] for k in env if k.upper() in CONTEXT|SECRETS}
    result["PATH"]=str(Path(result["SYSTEMROOT"])/"System32")
    return result

def credentials(env):
    host=env.pop("GENERAL_LAB_PGHOST")
    secret=env.pop("GENERAL_LAB_P2_ONCE_PASSWORD")
    need(type(host) is str and re.fullmatch("[a-z0-9.-]+\\.neon\\.tech",host) is not None
         and hashlib.sha256(host.encode("ascii")).hexdigest()==HOST_PIN
         and type(secret) is str and bool(secret))
    return host,secret

def driver(env,mark):
    from ctypes import wintypes
    from experimentos.general35.g4_signed_tls_candidate import tls_probe as tls
    need("psycopg" not in sys.modules)
    root=Path(env["LOCALAPPDATA"])/tls.AREA
    client,site=root/"client",root/"site"
    sys.path.insert(0,str(site))
    os.environ.update(PSYCOPG_IMPL="python",PATH=str(client)+os.pathsep+
                      str(Path(env["SYSTEMROOT"])/"System32"))
    with os.add_dll_directory(str(client)):
        import certifi,psycopg
        from psycopg.pq import _pq_ctypes
        fn=ctypes.windll.kernel32.GetModuleFileNameW
        fn.argtypes=(wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD)
        fn.restype=wintypes.DWORD
        buf=ctypes.create_unicode_buffer(32768);n=fn(_pq_ctypes.pq._handle,buf,len(buf))
        ca=Path(certifi.where()).resolve(strict=True)
        need(0<n<len(buf) and Path(buf.value).resolve(strict=True)==client/"libpq.dll"
             and ca==site/"certifi"/"cacert.pem" and psycopg.pq.version()==180007
             and psycopg.pq.__impl__=="python" and site in Path(psycopg.__file__).resolve().parents)
        mark("CA")
        tls_context=ssl.create_default_context(cafile=str(ca))
        need(tls_context.verify_mode==ssl.CERT_REQUIRED and tls_context.check_hostname
             and tls_context.keylog_filename is None)
        os.environ["SSL_CERT_FILE"]=str(ca)
        # Preserve active DLL search directory for the actual connection.
        yield psycopg

from contextlib import contextmanager
driver=contextmanager(driver)

def connect_and_close(psycopg,host,secret,mark):
    from psycopg.pq import TransactionStatus
    mark("CONNECT_BEGIN")
    conn=psycopg.connect(host=host,port=5432,dbname="general_lab",user=ROLE,
        password=secret,sslmode="verify-full",sslrootcert="system",channel_binding="require",
        gssencmode="disable",prepare_threshold=None,connect_timeout=15,autocommit=True,
        options="-c default_transaction_read_only=on",
        application_name="GENERAL26-P2-temp-role-auth-only")
    try:
        mark("CONNECT_RETURNED")
        need(conn.pgconn.ssl_in_use is True and conn.info.host==host
             and type(conn.info.port) is int and conn.info.port==5432
             and conn.info.dbname=="general_lab" and conn.info.user==ROLE
             and conn.autocommit is True and conn.info.transaction_status==TransactionStatus.IDLE)
        mark("CONTEXT_VERIFIED")
    finally:
        conn.close()
    need(conn.closed is True)
    mark("CLOSED")

def child(env):
    phase="CONTEXT"; host=secret=""
    def mark(value):
        nonlocal phase
        need(value in STAGES);phase=value
    try:
        context(env)
        mark("DESTINATION")
        host,secret=credentials(env)
        mark("DRIVER")
        with driver(env,mark) as pg:
            connect_and_close(pg,host,secret,mark)
        return 0,MATCH
    except BaseException as exc:
        state,category=error_fields(exc,host,secret) if phase=="CONNECT_BEGIN" else ("UNKNOWN","UNKNOWN")
        return 1,stop(phase,state,category)
    finally:
        host=secret=""

def parent(env):
    phase="CONTEXT"; clean=None
    def mark(value):
        nonlocal phase
        need(value in STAGES);phase=value
    try:
        py=context(env)
        clean=child_environment(env)
        # Secret remains only in the protected parent's narrow child env.
        for key in SECRETS:
            env.pop(key,None)
        import producer_lease_v2 as first
        with first.signed_client(mark):
            mark("PARENT_SPAWN")
            result=subprocess.run([str(py),"-I","-B","-S",str(Path(__file__).resolve()),"child"],
                                  env=clean,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE,timeout=30,check=False)
            marker=parse_child(result.returncode,result.stdout,result.stderr)
            if marker is None: marker=stop("PARENT_CHILD_UNPROVEN")
        return (0 if marker==MATCH else 1),marker
    except BaseException:
        return 1,stop(phase)
    finally:
        if clean is not None:
            for key in SECRETS: clean.pop(key,None)

def main(argv):
    if argv==["parent"]:
        code,marker=parent(os.environ)
    elif argv==["child"]:
        code,marker=child(os.environ)
    else:
        return 2
    print(marker,flush=True)
    return code

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
