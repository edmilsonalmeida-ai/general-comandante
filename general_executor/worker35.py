"""POSIX worker for one new GENERAL LAB principal. Private stdio only.

Use a dedicated OS identity and a private, durable directory on each executor.
Run provision explicitly once there. Send its PUBLIC record to an independent
operator to verify and pin on the host. No key travels in the exchange.
"""

import json
import os
import stat
import sys
from pathlib import Path
from uuid import UUID, uuid4

from core.colony_pair35 import Task
from core.colony_postgres_broker import canonical
from general_executor.agent_pair35 import advance

ROLES = ("general", "micelio")
ROOT = Path(__file__).resolve().parents[1] / "docs" / "missoes" / "receipts"
LIMIT = 16384


def _directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    meta = os.fstat(fd)
    if meta.st_uid != os.getuid() or stat.S_IMODE(meta.st_mode) != 0o700:
        os.close(fd)
        raise PermissionError("private_directory_required")
    return fd


def _key(fd, role, *, create):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if role not in ROLES:
        raise ValueError("invalid_worker")
    filename = "worker35.key"
    prefix = b"new-worker35-v1/" + role.encode("ascii") + b"\n"
    if create:
        key = Ed25519PrivateKey.generate()
        data = prefix + uuid4().bytes + key.private_bytes_raw()
        mode = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(filename, mode, 0o600, dir_fd=fd), "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.fsync(fd)
    mode = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(filename, mode, dir_fd=fd), "rb") as source:
        meta = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_nlink != 1
            or meta.st_uid != os.getuid()
            or stat.S_IMODE(meta.st_mode) != 0o600
        ):
            raise PermissionError("unsafe_key")
        raw = source.read(128)
    if not raw.startswith(prefix) or len(raw) != len(prefix) + 48:
        raise PermissionError("wrong_worker")
    actor = "new35-" + UUID(bytes=raw[-48:-32]).hex
    return actor, Ed25519PrivateKey.from_private_bytes(raw[-32:])


def _read():
    line = sys.stdin.buffer.readline(LIMIT + 1)
    if len(line) > LIMIT or not line.endswith(b"\n"):
        raise ValueError("bad_transport")
    return json.loads(line)


def _write(obj):
    frame = canonical(obj)
    if len(frame) >= LIMIT:
        raise ValueError("oversize")
    sys.stdout.buffer.write(frame + b"\n")
    sys.stdout.buffer.flush()


def main(command, role, home):
    if command not in ("provision", "step") or os.name != "posix" or os.geteuid() == 0:
        raise PermissionError("dedicated_worker_required")
    fd = _directory(home)
    try:
        actor, key = _key(fd, role, create=command == "provision")
    finally:
        os.close(fd)
    if command == "provision":
        _write(
            {
                "candidate": actor,
                "role": role,
                "public": key.public_key().public_bytes_raw().hex(),
            }
        )
        return

    # The launcher provides a private channel with an authenticated peer.
    # It fixes the task, seal and IDs out of band. Never expose this as a URL.
    job = _read()
    if (
        job.keys() != {"general", "micelio", "mission", "seal", "challenge"}
        or job[role] != actor
    ):
        raise PermissionError("wrong_task")
    task = Task.load(job["general"], job["micelio"], job["mission"], job["seal"], ROOT)

    def request(packet):
        _write({"request": packet})
        return _read()

    state = advance(
        task, actor=actor, signer=key, challenge=job["challenge"], exchange=request
    )
    _write({"state": state})


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception:  # noqa: BLE001 - never log material from the private channel
        sys.exit("worker35_denied")
