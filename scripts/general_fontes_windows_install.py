"""Install reviewed GENERAL Fontes LAB runtime in a fresh Windows user directory.

No control-plane key, tunnel registration, daemon, paid call, or task scheduler.
"""
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile

REPO = "edmilsonalmeida-ai/general-comandante"
PIN = "80568c8befef9fc163370fdf628d97e0694faff2"
ASSET = "tunnel-client-v0.0.23-windows-amd64.zip"
BINARY_SHA = "9a6916c05318ec1eca4caeb2b1706e6f888560476633784aa93b887519bc5e36"
KEYS = {"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","PATHEXT",
        "TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA","PROGRAMDATA",
        "HOMEDRIVE","HOMEPATH","USERNAME","NUMBER_OF_PROCESSORS"}

SMOKE = "import asyncio,json,sys,pathlib\nfrom mcp import ClientSession, StdioServerParameters\nfrom mcp.client.stdio import stdio_client\nfrom general_executor.fontes44.deepseek import EXPECTED\np=pathlib.Path(sys.argv[1]).resolve()\nasync def run():\n    samples={'ibge_municipality_get':{'municipality':5107040},'sidra_population_2022_get':{'municipality':5107040},'inep_tdi_2025':{},'fnde_catalogo':{},'capes_catalogo':{},'scielo_identificadores':{},'crossref_doi':{'doi':'10.1000/abc'},'openalex_doi':{'doi':'10.1000/abc'},'comparar_doi':{'doi':'10.1000/abc'},'mapbiomas_catalogo':{},'inpe_prodes':{},'inpe_deter':{},'iomat_diarios':{},'iomat_edicoes':{'diario':1,'dia':'2026-12-14'},'deepseek_preparar':{},'deepseek_conferir':{'resposta':json.dumps({'itens':{k:[v,'Justificativa sintetica'] for k,v in EXPECTED.items()}})}}\n    params=StdioServerParameters(command=sys._base_executable,args=['-I','-S',str(p/'launcher.py'),sys.executable],cwd=str(p),env={'CONTROL_PLANE_API_KEY':'SYNTHETIC_ONLY','OPENAI_API_KEY':'SYNTHETIC_ONLY','DATABASE_URL':'SYNTHETIC_ONLY'})\n    async with stdio_client(params) as (rd,wr), ClientSession(rd,wr) as session:\n        await session.initialize()\n        tools=(await session.list_tools()).tools\n        assert set(samples)=={t.name for t in tools} and len(tools)==16\n        for name,args in samples.items():\n            result=await session.call_tool(name,args)\n            if name in ('ibge_municipality_get','sidra_population_2022_get'):\n                assert result.isError and result.structuredContent['error']=='live_disabled'\n            else: assert not result.isError and result.structuredContent['result']['rede'] is False\n        for name in ('datajud_tjmt','deepseek_live'):\n            assert (await session.call_tool(name,{})).isError\n    print('MCP_BUNDLE_WIN_16_PASS')\nasyncio.run(run())\n"


def clean():
    env = {k:v for k,v in os.environ.items() if k.upper() in KEYS}
    env["PATH"] = str(Path(env.get("SYSTEMROOT", r"C:\Windows")) / "System32")
    return env


def system32():
    p = Path(os.environ["SYSTEMROOT"]) / "System32"
    if not p.is_absolute() or not p.is_dir():
        raise RuntimeError("system32_unverified")
    return p.resolve()


def run(args, timeout=180, cwd=None):
    proc = subprocess.run(args, env=clean(), cwd=str(cwd or system32()), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=False)
    if proc.returncode:
        raise RuntimeError("subprocess_failed")
    return proc.stdout


def fetch(url, max_bytes, exact=True):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url,timeout=45) as response:
        if exact and response.geturl()!=url:
            raise RuntimeError("unexpected_redirect")
        result=response.read(max_bytes+1)
        if len(result)>max_bytes:
            raise RuntimeError("size_limit")
        return result


def checked(url,size,sha):
    data=fetch(url,size)
    if len(data)!=size or hashlib.sha256(data).hexdigest()!=sha:
        raise RuntimeError("hash_mismatch")
    return data


def init_folder():
    if sys.platform!="win32" or sys.version_info[:2]!=(3,12) or platform.machine().upper()!="AMD64":
        raise RuntimeError("wrong_python_or_platform")
    if os.environ.get("RUNNER_NAME")!="GENERAL-LAB-WINDOWS":
        raise RuntimeError("wrong_runner")
    if os.environ.get("CONTROL_PLANE_API_KEY"):
        raise RuntimeError("credential_present_in_install")
    home=Path(os.environ["LOCALAPPDATA"]).resolve()
    parent=home/"GENERAL"
    if not parent.is_dir() or parent.resolve().parent!=home:
        raise RuntimeError("general_parent_unverified")
    base=parent/"fontes44-lab-0.2.1-80568c8"
    base.mkdir(exist_ok=False)
    raw=run([str(system32()/"whoami.exe"),"/user","/fo","csv","/nh"],timeout=20).decode(errors="replace")
    sid=next((value for row in csv.reader(raw.splitlines()) for value in row
              if re.fullmatch(r"S-1-5-(?:[0-9]+-)*[0-9]+",value)),None)
    if not sid:
        raise RuntimeError("sid_unknown")
    run([str(system32()/"icacls.exe"),str(base),"/inheritance:r","/grant:r",
         f"*{sid}:(OI)(CI)F","*S-1-5-18:(OI)(CI)F"],timeout=30)
    run([str(system32()/"icacls.exe"),str(base),"/verify"],timeout=30)
    return base


def install(manifest_path):
    doc=json.loads(manifest_path.read_text(encoding="utf-8"))
    if doc["source_commit"]!=PIN or len(doc["files"])!=15 or len(doc["wheels"])!=30:
        raise RuntimeError("manifest_shape")
    print("STAGE_FOLDER_ACL",flush=True)
    base=init_folder()
    print("STAGE_OFFICIAL_BINARY",flush=True)
    binary=base/"tunnel-client.exe"
    release=fetch("https://github.com/openai/tunnel-client/releases/download/v0.0.23/"+ASSET,100_000_000,exact=False)
    if hashlib.sha256(release).hexdigest()!=BINARY_SHA:
        raise RuntimeError("release_digest")
    archive=base/"client.zip"; archive.write_bytes(release)
    with zipfile.ZipFile(archive) as z:
        i=z.getinfo("tunnel-client.exe")
        if i.file_size>80_000_000: raise RuntimeError("binary_size")
        binary.write_bytes(z.read(i))
    run([str(binary),"--version"],timeout=20)
    print("STAGE_LOCKED_WHEELS",flush=True)
    wheelhouse=base/"wheels"; wheelhouse.mkdir()
    req=[]
    for wheel in doc["wheels"]:
        name,version,filename=wheel["name"],wheel["version"],wheel["filename"]
        if not all(re.fullmatch(r"[A-Za-z0-9_.-]+",v) for v in (name,version,filename)) or not filename.endswith(".whl"):
            raise RuntimeError("wheel_identity")
        data=json.loads(fetch(f"https://pypi.org/pypi/{name}/{version}/json",4_000_000))
        matches=[x for x in data["urls"] if x["filename"]==filename and x["digests"]["sha256"]==wheel["sha256"]]
        if len(matches)!=1 or urllib.parse.urlsplit(matches[0]["url"]).netloc!="files.pythonhosted.org" or not matches[0]["url"].startswith("https://"):
            raise RuntimeError("wheel_not_published")
        destination=wheelhouse/filename
        destination.write_bytes(checked(matches[0]["url"],wheel["size"],wheel["sha256"]))
        req.append(f"{name}=={version} --hash=sha256:{wheel['sha256']}")
    requirements=base/"windows-lock.txt"; requirements.write_text("\n".join(req)+"\n")
    print("STAGE_OFFLINE_VENV",flush=True)
    run([sys.executable,"-I","-m","venv",str(base/"venv")])
    python=base/"venv"/"Scripts"/"python.exe"
    packages=base/"venv"/"Lib"/"site-packages"
    run([str(python),"-I","-m","pip","--isolated","--disable-pip-version-check","install",
         "--no-index","--find-links",str(wheelhouse),"--require-hashes","--no-deps","--only-binary=:all:","-r",str(requirements)])
    run([str(python),"-I","-m","pip","--isolated","check"])
    print("STAGE_REVIEWED_SOURCE",flush=True)
    for item in doc["files"]:
        path=PurePosixPath(item["path"])
        if path.is_absolute() or ".." in path.parts or path.parts[0] not in ("core","general_executor","scripts"):
            raise RuntimeError("source_path")
        target=base/"launcher.py" if str(path)=="scripts/general_fontes_tunnel_mcp_launcher.py" else packages.joinpath(*path.parts)
        target.parent.mkdir(parents=True,exist_ok=True)
        data=checked(f"https://raw.githubusercontent.com/{REPO}/{PIN}/{path}",item["size"],item["sha256"])
        with target.open("xb") as f: f.write(data)
    print("STAGE_MCP_SMOKE",flush=True)
    smoke=base/"smoke.py"; smoke.write_text(SMOKE,encoding="utf-8")
    output=run([str(python),"-I",str(smoke),str(base)],timeout=60,cwd=base)
    if b"MCP_BUNDLE_WIN_16_PASS" not in output:
        raise RuntimeError("smoke_contract")
    receipt={"installed":True,"runner":"GENERAL-LAB-WINDOWS","code_pin":PIN,
             "binary_digest_verified":True,"locked_wheels":len(req),
             "mcp_calls_checked":16,"unregistered_refused":2,
             "folder_acl_command_pass":True,"credential_installed":False,
             "daemon_started":False,"paid_calls":0}
    (base/"receipt.json").write_text(json.dumps(receipt),encoding="utf-8")
    print(json.dumps(receipt))


if __name__=="__main__":
    try:
        install(Path(sys.argv[1]))
    except Exception:
        print(json.dumps({"installed":False,"category":"preparation_refused_or_failed","paid_calls":0}))
        raise SystemExit(1)
