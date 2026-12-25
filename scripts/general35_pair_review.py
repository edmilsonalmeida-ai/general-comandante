"""Independent, no-DB review of the existing GENERAL35 LAB pair. No enrollment.

Read the root-owned pins first. Authenticate by an OS-bound fresh challenge
under each dedicated uid. Only the aggregate commitment may leave the host.
"""

import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

BASE = Path("/var/lib/general35-pair")
ACCOUNTS = {"general": "general35g", "micelio": "general35m"}
BUNDLE = "346746b1216e63ba629cc68dba0e987bf4bcea961587aa678ca33d579a28c637"
AUDIENCE = "GENERAL-LAB-WINDOWS/general_lab/general_colony35"
EPOCH = "31bbd833acb6cf1e273e92fa40f4472cb087d9319c3e6c15409f72d687f4c685"
GENERATION = 1
CAPS = (
    "broker35",
    "fontes44.deepseek_preparar",
    "fontes44.ibge_municipality_get",
    "fontes44.sidra_population_2022_get",
)
DOMAIN = "general35-lab-review-v1"
PREPARED = "5106d279a08ad0e4b4d31e425f5c88fe9d13ccc6a8eb5a7588ecb17eaecfbe3d"


def require(value):
    if not value:
        raise PermissionError("review_denied")


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs))
    return d


def check(path, mode, uid=0, gid=0, *, folder=False):
    s = path.lstat()
    require(
        stat.S_ISDIR(s.st_mode)
        if folder
        else stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    )
    require((stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid) == (mode, uid, gid))
    return s


def read_host():
    import grp
    import pwd

    require(
        sys.platform == "linux"
        and os.geteuid() == 0
        and "microsoft" in os.uname().release.lower()
    )
    for parent in (Path("/"), Path("/var"), BASE.parent):
        s = parent.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022)
    check(BASE, 0o711, folder=True)
    private, app = BASE / "operator", BASE / "source"
    check(private, 0o700, folder=True)
    reg = private / "candidates.json"
    require(0 < check(reg, 0o600).st_size < 2048)
    data = json.loads(reg.read_bytes(), object_pairs_hook=unique)
    require(
        data.keys() == {"status", "bundle", "candidates"}
        and data["status"] == "PENDING_HOST_REVIEW"
        and data["bundle"] == BUNDLE
    )
    check(app, 0o755, folder=True)
    files = {}
    for path in app.rglob("*"):
        if stat.S_ISDIR(path.lstat().st_mode):
            check(path, 0o755, folder=True)
        else:
            require(check(path, 0o444).st_size < 65536 and len(files) < 26)
            files[path.relative_to(app).as_posix()] = path.read_bytes().decode("utf-8")
    require(len(files) == 26 and digest(files) == BUNDLE)
    users = {}
    for role, name in ACCOUNTS.items():
        p = pwd.getpwnam(name)
        uid, gid = p.pw_uid, p.pw_gid
        home = BASE / role
        group = grp.getgrgid(gid)
        require(
            p.pw_name == pwd.getpwuid(uid).pw_name == name == group.gr_name
            and not (set(group.gr_mem) - {name})
            and os.getgrouplist(name, gid) == [gid]
            and p.pw_shell == "/usr/sbin/nologin"
            and p.pw_dir == str(home)
        )
        check(home, 0o700, uid, gid, folder=True)
        check(home / "worker35.key", 0o600, uid, gid)
        users[role] = (uid, gid)
    return data["candidates"], users


def plan(pins, users):
    """A deterministic proposed binding, never a credential or database grant."""
    require(type(pins) is dict and pins.keys() == users.keys() == ACCOUNTS.keys())
    for i in (0, 1):
        ids = [pair[i] for pair in users.values()]
        require(all(type(n) is int and n > 0 for n in ids) and len(set(ids)) == 2)
    members, principals = [], {}
    for role, account in ACCOUNTS.items():
        row = pins[role]
        require(
            row.keys() == {"actor", "public"}
            and re.fullmatch(r"new35-[0-9a-f]{32}", row["actor"])
            and re.fullmatch(r"[0-9a-f]{64}", row["public"])
        )
        actor, public = row["actor"], row["public"]
        require(UUID(hex=actor[6:]).version == 4 and public != "0" * 64)
        uid, gid = users[role]
        binding = digest([AUDIENCE, BUNDLE, account, uid, gid, role, actor, public])
        memory = digest(["new-space", AUDIENCE, EPOCH, role, actor])
        members.append(
            {
                "agent_id": actor,
                "role": role,
                "status": "BOUND",
                "runtime_binding": binding,
                "memory_ref": memory,
                "capabilities": sorted(CAPS),
            }
        )
        principals[actor] = ["general35_" + role, public]
    require(len(principals) == len({p[1] for p in principals.values()}) == 2)
    # Compute the *proposed* seal exactly like Broker.seal. No active registry is
    # created by review. Only the owner may adopt it after independent comparison.
    manifest = {
        "version": "wsl-lab-pair-v1",
        "agents": sorted(members, key=lambda m: m["agent_id"]),
    }
    seal = digest(
        {
            "domain": "general-35-postgres-v1",
            "audience": AUDIENCE,
            "epoch": EPOCH,
            "generation": GENERATION,
            "manifest": digest(manifest),
            "principals": principals,
        }
    )
    return {
        "manifest": manifest,
        "principals": principals,
        "seal": seal,
        "audience": AUDIENCE,
        "generation": GENERATION,
        "epoch": EPOCH,
        "bundle": BUNDLE,
    }


CHILD = r"""
import os, sys, json, hashlib
from pathlib import Path
app, role, peer = sys.argv[1:]
if os.geteuid()==0 or os.getgroups() or os.access(peer, os.X_OK):
    raise PermissionError
sys.path.insert(0,app)
from general_executor.worker35 import _directory, _key, ROOT
from core.colony_postgres_broker import canonical
from core.micelio_fontes_receipt_verify import verify_all
from general_executor.fontes44.servidor import safe_call
from general_executor.fontes44.lote import CASOS
from core.colony_pair35 import EXPECTED
fd = _directory(".")
try:
    actor, signer = _key(fd,role,create=False)
finally:
    os.close(fd)
frame=json.loads(sys.stdin.buffer.read(2049))
if (len(canonical(frame))>2048 or frame["domain"]!="general35-lab-review-v1"
    or frame["actor"]!=actor or frame["role"]!=role
    or frame["audience"]!="GENERAL-LAB-WINDOWS/general_lab/general_colony35"
    or frame["generation"]!=1 or frame["public"]!=signer.public_key().public_bytes_raw().hex()
    or frame["uid"]!=os.getuid() or frame["gid"]!=os.getgid()
    or frame["purpose"] not in ("possession","local-check")):
    raise PermissionError
if frame["purpose"]=="local-check":
    verified=verify_all(ROOT)
    if len(verified)!=4 or sum(x["observations"] for x in verified)!=19 or len(CASOS)!=14:
        raise ValueError
    result=safe_call("deepseek_preparar", {"desafio":"ciencia"}, approved=frozenset())
    if (result["ok"] is not True or result["result"]["dados"]["enviado"] is not False
        or hashlib.sha256(canonical(result)).hexdigest()!=EXPECTED or frame["expected"]!=EXPECTED):
        raise ValueError
print(signer.sign(canonical(frame)).hex())
"""


def invoke(role, account, frame):
    uid, gid = account
    require(role in ACCOUNTS and uid > 0 and gid > 0 and len(frame) <= 2048)
    other = next(name for name in ACCOUNTS if name != role)
    out = subprocess.run(
        [
            "/usr/bin/python3",
            "-I",
            "-B",
            "-c",
            CHILD,
            str(BASE / "source"),
            role,
            str(BASE / other),
        ],
        cwd=BASE / role,
        user=uid,
        group=gid,
        extra_groups=[],
        umask=0o077,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        input=frame,
        capture_output=True,
        check=True,
        timeout=15,
    )
    require(not out.stderr and re.fullmatch(rb"[0-9a-f]{128}\n", out.stdout))
    return bytes.fromhex(out.stdout.decode("ascii"))


def review(pins, users, run_id, execute):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    require(type(run_id) is str and re.fullmatch("[1-9][0-9]{0,19}", run_id))
    p = plan(pins, users)
    commitment = digest([DOMAIN, p])
    keys = {
        r: Ed25519PublicKey.from_public_bytes(bytes.fromhex(v["public"]))
        for r, v in pins.items()
    }
    deadline = time.monotonic() + 95
    proofs = []
    for purpose in ("possession", "local-check"):
        for role in ACCOUNTS:
            uid, gid = users[role]
            frame = canonical(
                dict(
                    domain=DOMAIN,
                    audience=AUDIENCE,
                    epoch=EPOCH,
                    generation=GENERATION,
                    role=role,
                    uid=uid,
                    gid=gid,
                    **pins[role],
                    commitment=commitment,
                    purpose=purpose,
                    nonce=secrets.token_hex(32),
                    run=run_id,
                    expected=PREPARED if purpose == "local-check" else None,
                )
            )
            signature = execute(role, (uid, gid), frame)
            require(time.monotonic() < deadline)
            keys[role].verify(signature, frame)
            other = next(r for r in ACCOUNTS if r != role)
            try:
                keys[other].verify(signature, frame)
            except InvalidSignature:
                proofs.append(digest([frame.decode("ascii"), signature.hex()]))
            else:
                raise PermissionError("cross_accepted")
    require(len(set(proofs)) == 4)
    return commitment, digest(proofs)


def main(run_id):
    pins, users = read_host()
    commitment, proof = review(pins, users, run_id, invoke)
    require((pins, users) == read_host())
    print("REVIEW35_OK", commitment, proof)
