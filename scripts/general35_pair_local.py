"""One-time GENERAL LAB provisioning. No automatic enrollment or service.
The protected launcher supplies only the reviewed #78 public file bundle.
"""

import hashlib
import json
import os
import secrets
import stat
import subprocess
import sys
from pathlib import Path

BASE = Path("/var/lib/general35-pair")
ACCOUNTS = {"general": "general35g", "micelio": "general35m"}
PIN = "346746b1216e63ba629cc68dba0e987bf4bcea961587aa678ca33d579a28c637"
PYTHON = "/usr/bin/python3"
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}


def require(ok):
    if not ok:
        raise RuntimeError("precondition_failed")


def validated(package):
    require(type(package) is bytes and len(package) < 300000)
    require(hashlib.sha256(package).hexdigest() == PIN)
    files = json.loads(package)
    require(len(files) == 26)
    for name, contents in files.items():
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts)
        require(path.parts[0] in ("core", "general_executor", "docs"))
        require(type(contents) is str and path.suffix in (".py", ".json"))
    return files


def preflight(base, lookup_user, lookup_group):
    require(not os.path.lexists(base))
    for name in ACCOUNTS.values():
        for lookup in (lookup_user, lookup_group):
            try:
                lookup(name)
            except KeyError:
                continue
            raise RuntimeError("existing_principal")


# Only this fixed command runs as a worker. No filesystem arguments come from jobs.
CHILD = """
import json, os, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from general_executor.worker35 import _directory, _key, ROOT
from core.micelio_fontes_receipt_verify import verify_all
from core.colony_postgres_broker import canonical
role, peer, mode = sys.argv[2:]
if os.geteuid()==0 or os.getgroups() or os.access(peer,os.X_OK):
    raise PermissionError
if sum(v['observations'] for v in verify_all(ROOT)) != 19:
    raise ValueError
fd=_directory('.')
try:
    actor,key=_key(fd,role,create=mode=='create')
finally:
    os.close(fd)
if mode=='create':
    print(json.dumps({'actor':actor,'public':key.public_key().public_bytes_raw().hex()}))
elif mode=='prove':
    nonce=sys.stdin.buffer.read(33)
    if len(nonce)!=32: raise ValueError
    print(key.sign(canonical(['GENERAL35-local-possession-v1',role,actor,nonce.hex()])).hex())
else:
    raise ValueError
"""


def command(app, home, peer, role, uid, gid, mode, data=b""):
    require(uid > 0 and gid > 0 and role in ACCOUNTS and mode in ("create", "prove"))
    result = subprocess.run(
        [PYTHON, "-I", "-B", "-c", CHILD, str(app), role, str(peer), mode],
        input=data,
        capture_output=True,
        check=True,
        timeout=15,
        cwd=home,
        user=uid,
        group=gid,
        extra_groups=[],
        env=ENV,
        umask=0o077,
    )
    require(len(result.stdout) <= 256 and not result.stderr)
    return result.stdout.strip()


def prove(candidates, invoke):
    import re

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    require(set(candidates) == set(ACCOUNTS))
    for row in candidates.values():
        require(
            set(row) == {"actor", "public"}
            and re.fullmatch("new35-[a-f0-9]{32}", row["actor"])
        )
        require(re.fullmatch("[a-f0-9]{64}", row["public"]))
    for field in ("actor", "public"):
        require(len({r[field] for r in candidates.values()}) == 2)
    keys = {
        role: Ed25519PublicKey.from_public_bytes(bytes.fromhex(r["public"]))
        for role, r in candidates.items()
    }
    for _ in range(2):
        for role, row in candidates.items():
            other = "micelio" if role == "general" else "general"
            nonce = secrets.token_bytes(32)
            message = json.dumps(
                ["GENERAL35-local-possession-v1", role, row["actor"], nonce.hex()],
                separators=(",", ":"),
            ).encode("ascii")
            signature = bytes.fromhex(invoke(role, "prove", nonce).decode("ascii"))
            keys[role].verify(signature, message)
            try:
                keys[other].verify(signature, message)
            except InvalidSignature:
                continue
            raise RuntimeError("shared_signer")


def install(package):
    import grp
    import pwd

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    require(
        sys.platform == "linux" and os.geteuid() == 0 and sys.version_info >= (3, 10)
    )
    require("microsoft" in os.uname().release.lower())
    require(hasattr(Ed25519PrivateKey, "private_bytes_raw"))
    files = validated(package)
    for parent in (Path("/"), Path("/var"), BASE.parent):
        s = parent.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022)
    preflight(BASE, pwd.getpwnam, grp.getgrnam)
    os.umask(0o022)
    BASE.mkdir(mode=0o711)
    app = BASE / "source"
    app.mkdir(mode=0o755)
    for path, text in files.items():
        target = app / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as f:
            f.write(text)
        target.chmod(0o444)
    private = BASE / "operator"
    private.mkdir(mode=0o700)
    accounts = {}
    for role, name in ACCOUNTS.items():
        home = BASE / role
        subprocess.run(
            [
                "/usr/sbin/useradd",
                "--system",
                "--no-create-home",
                "--no-log-init",
                "--user-group",
                "--home-dir",
                str(home),
                "--shell",
                "/usr/sbin/nologin",
                name,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            env=ENV,
            timeout=20,
        )
        u = pwd.getpwnam(name)
        require(
            u.pw_uid > 0
            and u.pw_gid > 0
            and u.pw_dir == str(home)
            and u.pw_shell == "/usr/sbin/nologin"
            and os.getgrouplist(name, u.pw_gid) == [u.pw_gid]
        )
        home.mkdir(mode=0o700)
        os.chown(home, u.pw_uid, u.pw_gid)
        accounts[role] = (u.pw_uid, u.pw_gid)
    require(
        len({v[0] for v in accounts.values()}) == 2
        and len({v[1] for v in accounts.values()}) == 2
    )

    def invoke(role, mode, data=b""):
        peer = "micelio" if role == "general" else "general"
        return command(app, BASE / role, BASE / peer, role, *accounts[role], mode, data)

    candidates = {role: json.loads(invoke(role, "create")) for role in ACCOUNTS}
    for role, (uid, gid) in accounts.items():
        home = BASE / role
        folder = home.lstat()
        key = (home / "worker35.key").lstat()
        require(stat.S_ISDIR(folder.st_mode) and stat.S_IMODE(folder.st_mode) == 0o700)
        require(
            stat.S_ISREG(key.st_mode)
            and stat.S_IMODE(key.st_mode) == 0o600
            and key.st_nlink == 1
        )
        require(
            key.st_uid == folder.st_uid == uid and key.st_gid == folder.st_gid == gid
        )
    prove(candidates, invoke)
    os.umask(0o077)
    with (private / "candidates.json").open("x", encoding="ascii") as out:
        json.dump(
            {"status": "PENDING_HOST_REVIEW", "bundle": PIN, "candidates": candidates},
            out,
        )
        out.flush()
        os.fsync(out.fileno())
    print("PAIR35_LOCAL_PROOF_OK")
