"""Candidate: one bounded, credential-bearing Windows tunnel POLL probe.

No main channel, stdio child, plugin call, inference or service installation.
Requires dedicated unassociated LAB tunnel and trusted host/protected runner.
The random channel is intentionally inert; its loopback port is bound but not
listening. Readiness here is runtime readiness, not MCP connectivity.
"""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import http.client
import zipfile

PIN = "80568c8befef9fc163370fdf628d97e0694faff2"
ZIP_SHA = "9a6916c05318ec1eca4caeb2b1706e6f888560476633784aa93b887519bc5e36"
KEY = "CONTROL_PLANE_API_KEY"
IDENT = "CONTROL_PLANE_TUNNEL_ID"


def require(ok):
    if not ok:
        raise RuntimeError("refused")


class BasicLimit(c.Structure):
    _fields_ = [("PerProcessUserTimeLimit", c.c_int64), ("PerJobUserTimeLimit", c.c_int64),
                ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", c.c_size_t),
                ("MaximumWorkingSetSize", c.c_size_t), ("ActiveProcessLimit", w.DWORD),
                ("Affinity", c.c_size_t), ("PriorityClass", w.DWORD),
                ("SchedulingClass", w.DWORD)]


class IoCounters(c.Structure):
    _fields_ = [(name, c.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount",
                "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class ExtendedLimit(c.Structure):
    _fields_ = [("BasicLimitInformation", BasicLimit), ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", c.c_size_t), ("JobMemoryLimit", c.c_size_t),
                ("PeakProcessMemoryUsed", c.c_size_t), ("PeakJobMemoryUsed", c.c_size_t)]


class Accounting(c.Structure):
    _fields_ = [(name, c.c_int64) for name in ("TotalUserTime", "TotalKernelTime",
                 "ThisPeriodTotalUserTime", "ThisPeriodTotalKernelTime")] + [
                (name, w.DWORD) for name in ("TotalPageFaultCount", "TotalProcesses",
                 "ActiveProcesses", "TotalTerminatedProcesses")]


def verify_install():
    base = Path(os.environ["LOCALAPPDATA"]).resolve()/"GENERAL"/"fontes44-lab-0.2.1-80568c8"
    require(base.resolve() == base and base.is_dir())
    receipt = json.loads((base/"receipt.json").read_text(encoding="utf-8"))
    require(receipt["installed"] is True and receipt["code_pin"] == PIN and
            receipt["credential_installed"] is False and receipt["daemon_started"] is False)
    archive, exe = base/"client.zip", base/"tunnel-client.exe"
    require(archive.resolve() == archive and exe.resolve() == exe and archive.stat().st_size <= 100_000_000)
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == ZIP_SHA)
    with zipfile.ZipFile(archive) as z:
        require(z.getinfo("tunnel-client.exe").file_size <= 80_000_000)
        require(exe.read_bytes() == z.read("tunnel-client.exe"))
    return exe


def http_get(port, path, maximum=262144):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", path, headers={"Connection":"close"})
        resp = conn.getresponse()
        raw = resp.read(maximum+1)
        require(len(raw) <= maximum)
        return resp.status, raw
    finally:
        conn.close()


def winapi():
    k = c.WinDLL("kernel32.dll", use_last_error=True)
    H, D, P, B = w.HANDLE, w.DWORD, c.c_void_p, w.BOOL
    for name, result, args in [
        ("CreateJobObjectW", H, [P,w.LPCWSTR]),
        ("SetInformationJobObject", B, [H,c.c_int,P,D]),
        ("AssignProcessToJobObject", B, [H,H]),
        ("QueryInformationJobObject", B, [H,c.c_int,P,D,P]),
        ("ResumeThread", D, [H]), ("TerminateJobObject", B, [H,c.c_uint]),
        ("TerminateProcess", B, [H,c.c_uint]), ("WaitForSingleObject", D, [H,D]),
        ("CloseHandle", B, [H])]:
        f = getattr(k,name); f.restype = result; f.argtypes = args
    return k


def scoped_run(exe, args, env, work, url_file):
    import _winapi
    import msvcrt
    k = winapi()
    job = k.CreateJobObjectW(None,None)  # unnamed, non-inheritable
    require(job)
    ph = th = None
    assigned = False
    receipt = {"ready":False,"poll_success":False,"zero_commands_observed":False,
               "job_tree_terminated":False,"paid_calls":0,"mcp_dispatch":False}
    try:
        lim = ExtendedLimit()
        # KILL_ON_JOB_CLOSE and ACTIVE_PROCESS(1): official process cannot spawn children.
        lim.BasicLimitInformation.LimitFlags = 0x2000 | 0x8
        lim.BasicLimitInformation.ActiveProcessLimit = 1
        require(k.SetInformationJobObject(job,9,c.byref(lim),c.sizeof(lim)))
        start = int(time.time())
        with open(os.devnull,"r+b",buffering=0) as null:
            handle = msvcrt.get_osfhandle(null.fileno())
            os.set_handle_inheritable(handle,True)
            si = subprocess.STARTUPINFO(dwFlags=0x100, hStdInput=handle,
                    hStdOutput=handle,hStdError=handle,lpAttributeList={"handle_list":[handle]})
            try:
                ph,th,_,_ = _winapi.CreateProcess(str(exe),subprocess.list2cmdline([str(exe),*args]),
                    None,None,True,0x4|0x08000000,env,str(work),si)
            finally:
                os.set_handle_inheritable(handle,False)
        require(k.AssignProcessToJobObject(job,ph)); assigned=True
        require(k.ResumeThread(th)==1)
        end = time.monotonic()+50
        while time.monotonic()<end:
            require(k.WaitForSingleObject(ph,0)==258)
            if not url_file.exists():
                time.sleep(.25); continue
            with url_file.open("rb") as f:
                url=f.read(128)
            match=re.fullmatch(rb"http://127\.0\.0\.1:(\d{1,5})(?:\n)?",url)
            require(match)
            port=int(match.group(1)); require(0<port<65536)
            try:
                status, body = http_get(port,"/readyz",64)
                receipt["ready"] = status==200 and body==b"ready"
                status, body = http_get(port,"/metrics")
                require(status==200)
                hits = re.findall(rb"(?m)^commands_poll_last_successful_timestamp_seconds(?:\{[^\n]*\})?\s+(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$",body)
                receipt["poll_success"] = len(hits)==1 and start<=float(hits[0])<=time.time()+2
                status, body = http_get(port,"/health/queue")
                require(status==200)
                q=json.loads(body); d=q["details"]
                require(q["schema_version"]==1 and q["component"]=="queue")
                require(type(d["enqueued"]) is int and type(d["dequeued"]) is int)
                require(d["enqueued"]==d["dequeued"]==0)
                receipt["zero_commands_observed"] = True
            except (OSError,http.client.HTTPException):
                time.sleep(.25); continue
            if receipt["ready"] and receipt["poll_success"] and receipt["zero_commands_observed"]:
                break
            time.sleep(.25)
    finally:
        try:
            if ph:
                if assigned:
                    require(k.TerminateJobObject(job,1))
                    require(k.WaitForSingleObject(ph,5000)==0)
                    acc=Accounting()
                    require(k.QueryInformationJobObject(job,1,c.byref(acc),c.sizeof(acc),None))
                    require(acc.ActiveProcesses==0 and acc.TotalProcesses==1)
                    receipt["job_tree_terminated"]=True
                else:
                    require(k.TerminateProcess(ph,1)); require(k.WaitForSingleObject(ph,5000)==0)
        finally:
            # Close job first: kernel KILL_ON_JOB_CLOSE fallback also on unexpected exception.
            k.CloseHandle(job)
            if th: k.CloseHandle(th)
            if ph: k.CloseHandle(ph)
    return receipt


def main():
    require(sys.platform=="win32" and sys.flags.isolated and sys.flags.no_site)
    require(os.environ.get("RUNNER_NAME")=="GENERAL-LAB-WINDOWS")
    exe=verify_install()
    key=os.environ.pop(KEY,""); tunnel=os.environ.pop(IDENT,"")
    require(key.startswith("sk-") and len(key)>25 and not any(x.isspace() for x in key))
    require(re.fullmatch(r"tunnel_[0-9a-f]{32}",tunnel))
    allow={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATHEXT","TEMP","TMP",
           "USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA","HOMEDRIVE","HOMEPATH",
           "USERNAME","NUMBER_OF_PROCESSORS"}
    env={k:v for k,v in os.environ.items() if k.upper() in allow}
    env["PATH"]=str(Path(env["SYSTEMROOT"])/"System32")
    env[KEY]=key; env[IDENT]=tunnel
    with tempfile.TemporaryDirectory(prefix="fontes-runtime-proof-",dir=exe.parent) as dirname:
        work=Path(dirname); urlfile=work/"health.url"; config=work/"config.yaml"
        config.write_text("{}\n",encoding="utf-8")
        # A random, non-main channel drains no existing production queue; TCP port is
        # held without listen: no local MCP handler can execute or receive payload.
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as inert:
            inert.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            inert.bind(("127.0.0.1",0)); port=inert.getsockname()[1]
            channel="labproof_"+secrets.token_hex(16)
            args=["run","--config",str(config),"--profile-dir",str(work),
                  "--control-plane.base-url","https://api.openai.com",
                  "--control-plane.api-key","env:"+KEY,
                  "--control-plane.poll-channel",channel,
                  "--control-plane.poll-timeout","5s","--control-plane.initial-poll-timeout","2s",
                  "--control-plane.max-inflight","1",
                  "--mcp.server-url",f"channel={channel},url=http://127.0.0.1:{port}/mcp",
                  "--mcp.oauth-discovery","disabled","--admin-ui.enabled=false",
                  "--cloudflared.managed=false","--health.listen-addr","127.0.0.1:0",
                  "--health.url-file",str(urlfile),"--log.level","warn","--log.http-raw-unsafe=false"]
            result=scoped_run(exe,args,env,work,urlfile)
    print(json.dumps(result)); return 0 if all(result[x] for x in
           ("ready","poll_success","zero_commands_observed","job_tree_terminated")) else 1


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print(json.dumps({"pass":False,"category":"probe_refused_or_failed","paid_calls":0}))
        raise SystemExit(1)
