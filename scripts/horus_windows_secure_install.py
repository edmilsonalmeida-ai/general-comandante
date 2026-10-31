#!/usr/bin/env python3
"""HÓRUS GENERAL Windows offline installer. Never sends records or keys to GitHub."""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, zipfile

EXPECTED_ZIP_SHA256 = "260ff0277832123012c2922b6b470c2cfe8a7029ab85df6f6c3d0d58f1499b80"
ARCHIVE_NAME = "HORUS_ANUBS_WINDOWS_COMPLETO_20261031.zip"

class InstallAbort(Exception): pass

def digest(stream):
    h=hashlib.sha256()
    while True:
        chunk=stream.read(1024*1024)
        if not chunk: return h.hexdigest()
        h.update(chunk)

def safe_name(name):
    from pathlib import PurePosixPath
    p=PurePosixPath(name)
    if not name or "\\" in name or name.startswith("/") or ":" in name or p.is_absolute() or ".." in p.parts:
        raise InstallAbort("NO_GO_ARCHIVE_PATH")
    return p

def lock_acl(folder):
    # Grant only the current Windows identity and LocalSystem, do not change OS security policy.
    domain=os.environ.get("USERDOMAIN","")
    username=os.environ.get("USERNAME","")
    who=(domain+"\\"+username) if domain else username
    if not username or not who or username.upper() in ("SYSTEM","NETWORK SERVICE","LOCAL SERVICE"):
        raise InstallAbort("NO_GO_SERVICE_ACCOUNT")
    folder.mkdir(parents=True,exist_ok=True)
    result=subprocess.run(["icacls.exe",str(folder),"/inheritance:r","/grant:r",
                           who+":(OI)(CI)F","*S-1-5-18:(OI)(CI)F"],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
    if result.returncode!=0:
        raise InstallAbort("NO_GO_PRIVATE_ACL")

def run_check(args,workdir=None):
    env=os.environ.copy()
    env.pop("GENERAL_DEEPSEEK_API_KEY",None)
    env.pop("HORUS_OPENAI_API_KEY",None)
    env["PYTHONDONTWRITEBYTECODE"]="1"
    p=subprocess.run(args,cwd=workdir,env=env,stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,timeout=240,check=False)
    if p.returncode!=0: raise InstallAbort("NO_GO_OFFLINE_TESTS")

def main():
    if os.environ.get("RUNNER_NAME")!="GENERAL-LAB-WINDOWS" or os.environ.get("GITHUB_REPOSITORY")!="edmilsonalmeida-ai/general-comandante":
        raise InstallAbort("NO_GO_FOREIGN_RUNNER")
    profile=pathlib.Path(os.environ["USERPROFILE"]).resolve()
    if "systemprofile" in str(profile).lower() or "serviceprofiles" in str(profile).lower():
        raise InstallAbort("NO_GO_SERVICE_PROFILE")
    local=pathlib.Path(os.environ["LOCALAPPDATA"]).resolve()
    if any(x in str(local).lower() for x in ("coordia","onedrive","_work")):
        raise InstallAbort("NO_GO_FOREIGN_STORAGE")
    archive=profile/"Downloads"/ARCHIVE_NAME
    if not archive.is_file():raise InstallAbort("NO_GO_ZIP_NOT_IN_RUNNER_DOWNLOADS")
    with archive.open("rb") as f:
        if digest(f)!=EXPECTED_ZIP_SHA256:raise InstallAbort("NO_GO_ZIP_HASH")
    root=local/"HORUS_ANUBS_GENERAL_PRIVADO"
    stage=pathlib.Path(tempfile.mkdtemp(prefix="HORUS_GENERAL_stage_",dir=local))
    try:
        lock_acl(stage)
        with zipfile.ZipFile(archive) as z:
            items=[i for i in z.infolist() if not i.is_dir()]
            if len(items)>80 or sum(i.file_size for i in items)>95000000:
                raise InstallAbort("NO_GO_ARCHIVE_LIMIT")
            names={str(safe_name(i.filename)) for i in items}
            if len(names)!=len(items) or "MANIFESTO_INTEGRIDADE.json" not in names:
                raise InstallAbort("NO_GO_ARCHIVE_NAMES")
            manifest=json.loads(z.read("MANIFESTO_INTEGRIDADE.json"))
            if manifest.get("project")!="HORUS_ANUBS_GENERAL":
                raise InstallAbort("NO_GO_MANIFEST")
            expected={row["path"]:row["sha256"] for row in manifest["files"]}
            if len(expected)!=len(manifest["files"]) or set(expected)|{"MANIFESTO_INTEGRIDADE.json"}!=names:
                raise InstallAbort("NO_GO_MANIFEST_FILE_SET")
            for i in items:
                rel=safe_name(i.filename)
                target=stage.joinpath(*rel.parts)
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as source, target.open("wb") as dest:
                    shutil.copyfileobj(source,dest,length=1024*1024)
                if i.filename in expected:
                    with target.open("rb") as source:
                        if digest(source)!=expected[i.filename]:raise InstallAbort("NO_GO_MANIFEST_HASH")
        # Reject changes to original clinical/DNA files or existing confidential files.
        for rel in names:
            existing=root.joinpath(*safe_name(rel).parts)
            incoming=stage.joinpath(*safe_name(rel).parts)
            if existing.exists():
                with existing.open("rb") as f: old_hash=digest(f)
                with incoming.open("rb") as f: new_hash=digest(f)
                if old_hash!=new_hash:raise InstallAbort("NO_GO_EXISTING_FILE_CONFLICT")
        lock_acl(root)
        for rel in sorted(names):
            src=stage.joinpath(*safe_name(rel).parts)
            dst=root.joinpath(*safe_name(rel).parts)
            dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists():shutil.copy2(src,dst)
        for name in ("originais","privado","segredos","resultados_confidenciais"):
            lock_acl(root/name)
        run_check([sys.executable,str(root/"runtime"/"verificar_manifesto.py"),"--root",str(root)])
        run_check([sys.executable,"-m","unittest","-q","test_horus_deepseek_real.py","test_horus_gpt_real.py"],workdir=root/"runtime")
        run_check([sys.executable,str(root/"runtime"/"horus_deepseek_real.py"),
                   "--input",str(root/"privado"/"ENTRADA_CLINICA_REAL_PSEUDONIMIZADA.json"),
                   "--out",str(root/"resultados_confidenciais")])
        print("HORUS_WINDOWS_PRIVATE_INSTALL PASS manifest_and_tests=true api_calls=0 original_records_uploaded=false")
        return 0
    finally:shutil.rmtree(stage,ignore_errors=True)

if __name__=="__main__":
    try:sys.exit(main())
    except InstallAbort as e:print("HORUS_WINDOWS_PRIVATE_INSTALL "+str(e));sys.exit(2)
    except Exception as e:
        print("HORUS_WINDOWS_PRIVATE_INSTALL NO_GO_INTERNAL_"+type(e).__name__)
        sys.exit(3)
