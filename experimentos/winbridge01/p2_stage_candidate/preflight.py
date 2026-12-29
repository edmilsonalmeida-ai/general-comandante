"""Inactive connectionless proof. Run only under separately ratified workflow."""
import argparse
import base64
from contextlib import ExitStack, contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys

# Public-only approved input and fixed inherited Windows/GitHub context.
KEEP = frozenset(("SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA",
    "TEMP","TMP","USERNAME","COMPUTERNAME","RUNNER_NAME","RUNNER_ENVIRONMENT",
    "GITHUB_REPOSITORY","GITHUB_REF","GITHUB_EVENT_NAME","GITHUB_RUN_ATTEMPT",
    "GITHUB_ACTOR","GITHUB_RUN_ID","GITHUB_SHA","GITHUB_WORKFLOW_SHA","GITHUB_WORKFLOW_REF",
    "GITHUB_REPOSITORY_ID","GITHUB_ACTOR_ID","GITHUB_TRIGGERING_ACTOR","GITHUB_ACTIONS",
    "RUNNER_OS","RUNNER_ARCH","P2_PREFLIGHT_SCOPE","P2_PRODUCER_PUBLIC"))
CHILD_STAGES = frozenset(("CONTEXT","KEY_SCOPE","KEY_READ_SIGN","DRIVER","CA","KEY_FENCE"))
PARENT_STAGES = frozenset(("CONTEXT","PARENT_POLICY","PARENT_CLIENT_ROOT","PARENT_MANIFEST",
    "PARENT_SIGNATURES","PARENT_DLL_FENCE","PARENT_POST_FENCE","PARENT_SPAWN",
    "PARENT_CHILD_TIMEOUT","PARENT_CHILD_UNPROVEN"))
MATCH = b"P2_PREFLIGHT_CHILD_MATCH"
DOMAIN = "general26-p2-connectionless-possession-v1"

class Refusal(Exception):
    pass

def need(ok):
    if not ok:
        raise Refusal()

def clean_env(env):
    # Do not read or forward arbitrary values, especially database credentials.
    # Caller supplies a narrow environment, no user-controlled PATH or TLS overrides.
    need(not any(k.upper().startswith(("PG","GENERAL_LAB_","OPENSSL_","SSL_CERT_","PSYCOPG_"))
                 or k.upper()=="SSLKEYLOGFILE" for k in env))
    clean={k:env[k] for k in env if k.upper() in KEEP}
    clean["PATH"]=str(Path(clean["SYSTEMROOT"])/"System32")
    return clean

def child_status(returncode, raw, err):
    if type(raw) is not bytes or type(err) is not bytes or len(raw)>256 or err:
        return "PARENT_CHILD_UNPROVEN"
    if returncode==0 and raw in (MATCH+b"\n",MATCH+b"\r\n"):
        return "MATCH"
    for stage in CHILD_STAGES:
        msg=("P2_PREFLIGHT_CHILD_STOP "+stage).encode("ascii")
        if returncode==1 and raw in (msg+b"\n",msg+b"\r\n"):
            return "CHILD_"+stage
    return "PARENT_CHILD_UNPROVEN"

def bootstrap(env):
    exact={"P2_PREFLIGHT_SCOPE":"CONNECTIONLESS_ONLY","GITHUB_ACTIONS":"true",
           "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_ACTOR_ID":"334182461",
           "GITHUB_TRIGGERING_ACTOR":"edmilsonalmeida-ai","RUNNER_OS":"Windows","RUNNER_ARCH":"X64",
           "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/.github/workflows/general26-p2-connectionless-preflight-lab.yml@refs/heads/main"}
    need(all(env.get(k)==v for k,v in exact.items()) and env.get("GITHUB_WORKFLOW_SHA")==env.get("GITHUB_SHA"))
    need(sys.platform=="win32" and sys.flags.isolated==1 and sys.flags.no_site==1
         and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0)
    venv=Path(env["LOCALAPPDATA"])/"GENERAL"/"operador-venv"
    interpreter=venv/"Scripts"/"python.exe"
    need(Path(sys.executable)==interpreter and interpreter.resolve(strict=True)==interpreter)
    # Match the producer's isolated venv site without invoking startup hooks.
    sys.path.append(str(venv/"Lib"/"site-packages"))
    here=Path(__file__).resolve().parent
    winbridge=here.parent if here.name=="p2_stage_candidate" else here
    root=winbridge.parents[1]
    for item in (str(root), str(winbridge), str(here)):
        if item not in sys.path:
            sys.path.insert(0,item)
    from scripts import general26_handoff_lab as h
    ctx=h.context(env); boot=h.host("producer", env)
    public=env["P2_PRODUCER_PUBLIC"]
    need(re.fullmatch("[a-f0-9]{64}",public) is not None and public!="0"*64)
    return ctx,boot,bytes.fromhex(public)

@contextmanager
def readonly_private_target():
    """Same fixed custody path, OPEN_EXISTING only; never create even if absent."""
    from core import p2_windows_store35 as s
    from core import p2_windows_filesystem35 as fs
    from experimentos.winbridge01 import provision_keys_v2 as keys
    api=s.Native(); token=api.token(); sid=s.owner(token); integrity=api.process_integrity()
    local=api.local(); parent=local/"GENERAL"; folder=parent/"p2-v2-producer"
    target=folder/"producer.ed25519.key"
    need(keys.default_producer_key_path()==target)
    with ExitStack() as locks:
        volume=None; refs=[]
        for path in [*reversed(parent.parents),parent,folder]:
            options={"private":path==folder} if path==folder else {
                "root":path==Path(local.anchor),"local":path in (local,parent)}
            handle=locks.enter_context(api.hold(path,"PATH"))
            row=s._directory(api,handle,sid,volume,**options)
            volume=row[0][0];refs.append((handle,row,options))
        need(len({x[1][0] for x in refs})==len(refs))
        # Strict read-sharing fence, no delete or write, opens the reparse point.
        handle=api.open(str(target),0x80000000|0x20080,1,None,3,0x00200080,None)
        need(handle not in (None,api.invalid))
        def close():
            need(api.close(handle))
        locks.callback(close)
        meta=api.metadata(handle);fs.metadata(meta,directory=False,volume=volume)
        need(meta["size"] in (44,45,46)); api.object_integrity(handle)
        acl=api.read_acl(handle);s.verify_acl(acl,sid,"rollback")
        def fence():
            need(api.token()==token and api.process_integrity()==integrity)
            for h,row,opts in refs:
                need(s._directory(api,h,sid,volume,**opts)==row)
            need(api.metadata(handle)==meta and api.read_acl(handle)==acl)
            api.object_integrity(handle)
        fence()
        yield target,meta["size"],fence
        fence()

def sign_probe(target, size, ctx, boot, public):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    # Memory only. Separate domain: this cannot be accepted as a lease proof.
    with target.open("rb") as inp:
        raw=inp.read(47)
    need(len(raw)==size and size in (44,45,46))
    priv=base64.b64decode(raw.strip(),validate=True)
    need(len(priv)==32 and priv!=bytes(32))
    key=Ed25519PrivateKey.from_private_bytes(priv)
    del raw,priv
    need(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)==public)
    body=json.dumps({"domain":DOMAIN,"context":ctx,"boot":boot,
                     "challenge":os.urandom(32).hex()},sort_keys=True,
                     separators=(",",":"),ensure_ascii=True).encode("ascii")
    sig=key.sign(body)
    Ed25519PublicKey.from_public_bytes(public).verify(sig,body)
    need(len(hashlib.sha256(sig).digest())==32)
    # No key, signature, challenge or checkpoint emitted or persisted.

def driver_probe(env, mark):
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
        need(0<n<len(buf) and Path(buf.value).resolve(strict=True)==client/"libpq.dll"
             and psycopg.pq.version()==180007 and psycopg.pq.__impl__=="python"
             and site in Path(psycopg.__file__).resolve(strict=True).parents)
        mark("CA")
        ca=Path(certifi.where()).resolve(strict=True)
        need(ca==site/"certifi"/"cacert.pem")
        context=ssl.create_default_context(cafile=str(ca))
        need(context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname
             and context.keylog_filename is None)
        # Deliberately no connect call, no network or SQL.

def child(env):
    phase="CONTEXT"
    def mark(value):
        nonlocal phase
        need(value in CHILD_STAGES)
        phase=value
    try:
        clean_env(env)
        ctx,boot,pub=bootstrap(env)
        mark("KEY_SCOPE")
        with readonly_private_target() as (target,size,fence):
            mark("KEY_READ_SIGN");sign_probe(target,size,ctx,boot,pub)
            mark("DRIVER");driver_probe(env,mark)
            mark("KEY_FENCE");fence()
        return 0, MATCH.decode("ascii")
    except BaseException:
        return 1,"P2_PREFLIGHT_CHILD_STOP "+phase

def parent(env):
    phase="CONTEXT"
    def mark(value):
        nonlocal phase
        need(value in PARENT_STAGES)
        phase=value
    try:
        clean=clean_env(env)
        bootstrap(env)
        import producer_lease_v2 as first
        with first.signed_client(mark):
            mark("PARENT_SPAWN")
            try:
                result=subprocess.run([sys.executable,"-I","-B","-S",str(Path(__file__).resolve()),"child"],
                                      stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                      env=clean,timeout=30,check=False)
            except subprocess.TimeoutExpired:
                return 1,"P2_PREFLIGHT_STOP PARENT_CHILD_TIMEOUT"
            code=child_status(result.returncode,result.stdout,result.stderr)
            if code!="MATCH":
                # Still leave through the held signed-client post-check.
                result_code=code
            else:
                result_code=None
        if result_code is not None:
            return 1,"P2_PREFLIGHT_STOP "+result_code
        return 0,"P2_PREFLIGHT_MATCH"
    except BaseException:
        return 1,"P2_PREFLIGHT_STOP "+phase

def main(argv):
    if argv==["child"]:
        code,marker=child(os.environ)
    elif argv==["parent"]:
        code,marker=parent(os.environ)
    else:
        return 2
    print(marker,flush=True)
    return code

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
