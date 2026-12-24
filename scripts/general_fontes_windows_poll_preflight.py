"""Credential-free Windows preflight: no tunnel connection, no network, no dispatch.

Run with py.exe -3.12 -I -S on the dedicated LAB host, without secret injection.
No credential variables are read. Outputs only stage labels and bounded flags.
"""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

PIN = "80568c8befef9fc163370fdf628d97e0694faff2"
ZIP_SHA = "9a6916c05318ec1eca4caeb2b1706e6f888560476633784aa93b887519bc5e36"
STAGE = "platform"


def gate(label, ok):
    global STAGE
    STAGE = label
    if not ok:
        raise RuntimeError("gate")
    print(json.dumps({"stage":label,"pass":True}),flush=True)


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


def clean_env():
    names=("SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATHEXT","TEMP","TMP",
           "USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA","HOMEDRIVE","HOMEPATH",
           "USERNAME","NUMBER_OF_PROCESSORS")
    env={k:os.environ[k] for k in names if k in os.environ}
    env["PATH"]=str(Path(env["SYSTEMROOT"])/"System32")
    return env


def api():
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
        f=getattr(k,name); f.restype=result; f.argtypes=args
    return k


def check_job(cwd,env):
    global STAGE
    import _winapi
    import msvcrt
    k=api()
    STAGE="job_create"
    job=k.CreateJobObjectW(None,None)
    gate(STAGE,bool(job))
    ph=th=None; assigned=False
    try:
        lim=ExtendedLimit(); lim.BasicLimitInformation.LimitFlags=0x2000|0x8
        lim.BasicLimitInformation.ActiveProcessLimit=1
        STAGE="job_limit"
        gate(STAGE,bool(k.SetInformationJobObject(job,9,c.byref(lim),c.sizeof(lim))))
        STAGE="nul_handle"
        with open(os.devnull,"r+b",buffering=0) as null:
            handle=msvcrt.get_osfhandle(null.fileno())
            os.set_handle_inheritable(handle,True)
            try:
                STAGE="startupinfo"
                si=subprocess.STARTUPINFO(dwFlags=0x100,hStdInput=handle,hStdOutput=handle,
                        hStdError=handle,lpAttributeList={"handle_list":[handle]})
                gate(STAGE,True)
                STAGE="process_create_suspended"
                exe=str(Path(sys.executable).resolve())
                argv=[exe,"-I","-S","-c","import time; time.sleep(15)"]
                ph,th,_,_=_winapi.CreateProcess(exe,subprocess.list2cmdline(argv),None,None,True,
                    0x4|0x08000000,env,str(cwd),si)
                gate(STAGE,bool(ph and th))
            finally:
                os.set_handle_inheritable(handle,False)
        STAGE="job_assign_suspended"
        assigned=bool(k.AssignProcessToJobObject(job,ph)); gate(STAGE,assigned)
        STAGE="job_resume"
        gate(STAGE,k.ResumeThread(th)==1)
        time.sleep(.2)
        gate("job_child_running",k.WaitForSingleObject(ph,0)==258)
    finally:
        try:
            if ph:
                # Do not overwrite the original failure stage while cleaning up.
                if assigned:
                    stopped=bool(k.TerminateJobObject(job,1)) and k.WaitForSingleObject(ph,5000)==0
                    acc=Accounting(); queried=bool(k.QueryInformationJobObject(job,1,c.byref(acc),c.sizeof(acc),None))
                    if stopped and queried and acc.ActiveProcesses==0 and acc.TotalProcesses==1:
                        print('{"stage":"job_tree_terminated","pass":true}',flush=True)
                    else:
                        raise RuntimeError("job_cleanup")
                else:
                    k.TerminateProcess(ph,1); k.WaitForSingleObject(ph,5000)
        finally:
            k.CloseHandle(job)
            if th:k.CloseHandle(th)
            if ph:k.CloseHandle(ph)


def main():
    global STAGE
    gate("platform",sys.platform=="win32" and sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.no_site)
    gate("runner",os.environ.get("RUNNER_NAME")=="GENERAL-LAB-WINDOWS")
    base=Path(os.environ["LOCALAPPDATA"]).resolve()/"GENERAL"/"fontes44-lab-0.2.1-80568c8"
    gate("install_directory",base.is_dir())
    gate("install_resolved_path",base.resolve()==base)
    STAGE="receipt_read"
    with (base/"receipt.json").open("rb") as f: raw=f.read(4097)
    gate("receipt_size",len(raw)<=4096)
    STAGE="receipt_json"; receipt=json.loads(raw)
    gate("receipt_json",type(receipt) is dict)
    gate("receipt_installed",receipt.get("installed") is True)
    gate("receipt_pin",receipt.get("code_pin")==PIN)
    gate("receipt_no_credential",receipt.get("credential_installed") is False)
    gate("receipt_no_daemon",receipt.get("daemon_started") is False)
    archive,exe=base/"client.zip",base/"tunnel-client.exe"
    gate("archive_exists",archive.is_file() and exe.is_file())
    gate("archive_resolved_paths",archive.resolve()==archive and exe.resolve()==exe)
    gate("archive_size",archive.stat().st_size<=100_000_000)
    gate("archive_digest",hashlib.sha256(archive.read_bytes()).hexdigest()==ZIP_SHA)
    STAGE="archive_exe_member"
    with zipfile.ZipFile(archive) as z:
        gate("archive_exe_size",z.getinfo("tunnel-client.exe").file_size<=80_000_000)
        gate("archive_exe_bytes",exe.read_bytes()==z.read("tunnel-client.exe"))
    env=clean_env(); cwd=Path(env["SYSTEMROOT"])/"System32"
    STAGE="official_version"
    p=subprocess.run([str(exe),"--version"],cwd=str(cwd),env=env,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,timeout=15,check=False)
    gate("official_version",p.returncode==0 and bool(re.search(rb"\b0\.0\.23\b",p.stdout)))
    STAGE="official_help"
    p=subprocess.run([str(exe),"run","--help"],cwd=str(cwd),env=env,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,timeout=15,check=False)
    flags=(b"--control-plane.base-url",b"--control-plane.poll-channel",b"--control-plane.poll-timeout",
           b"--control-plane.initial-poll-timeout",b"--control-plane.max-inflight",b"--mcp.server-url",
           b"--mcp.oauth-discovery",b"--admin-ui.enabled",b"--cloudflared.managed",
           b"--health.listen-addr",b"--health.url-file",b"--log.http-raw-unsafe")
    gate("official_help",p.returncode==0)
    for index,flag in enumerate(flags): gate("flag_"+str(index),flag in p.stdout)
    STAGE="temporary_folder"
    with tempfile.TemporaryDirectory(prefix="fontes-preflight-",dir=base) as tmp:
        gate("temporary_folder",Path(tmp).is_dir())
        check_job(Path(tmp),env)
    print('{"preflight_pass":true,"secret_reads":0,"network_calls":0,"paid_calls":0}',flush=True)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        error=getattr(exc,"winerror",None)
        print(json.dumps({"stage":STAGE,"pass":False,"winerror":error if type(error) is int else None,
              "secret_reads":0,"network_calls":0,"paid_calls":0}),flush=True)
        raise SystemExit(1)
