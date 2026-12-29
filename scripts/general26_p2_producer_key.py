"""Provision only the fixed Windows P2 producer, with no credential output."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    # The isolated launcher verifies these files before running this script.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import p2_windows_store35 as store
from core import p2_windows_filesystem35 as fs
from experimentos.winbridge01 import provision_keys_v2 as keys


def require(ok):
    if not ok:
        raise ValueError("P2_PRODUCER_STOP")


@contextmanager
def private_target():
    """Hold the real profile chain. Never modify an existing ACL or key."""
    require(sys.platform == "win32" and sys.flags.isolated and sys.flags.dont_write_bytecode)
    api = store.Native()
    sid = store.owner(api.token())
    api.process_integrity()
    local = api.local()
    parent = local / "GENERAL"
    folder = parent / "p2-v2-producer"
    target = folder / "producer.ed25519.key"
    require(keys.default_producer_key_path() == target)
    with ExitStack() as locks:
        volume = None
        for path in [*reversed(parent.parents), parent]:
            handle = locks.enter_context(api.hold(path, "PATH"))
            identity, _ = store._directory(api, handle, sid, volume,
                                           root=path == Path(local.anchor),
                                           local=path in (local, parent))
            volume = identity[0]
        with api.handle(folder, absent_ok=True) as h:
            missing = h is None
        if missing:
            api.create_directory(folder, sid)
        h = locks.enter_context(api.hold(folder, "DIRECTORY_ACL"))
        store._directory(api, h, sid, volume, private=True)

        def hold_key():
            k = locks.enter_context(api.hold(target, "FILE_ACL"))
            meta = api.metadata(k)
            fs.metadata(meta, directory=False, volume=volume)
            require(meta["size"] in (44, 45, 46))
            api.object_integrity(k)
            # Same inherited child policy as a new file in the private store.
            store.verify_acl(api.read_acl(k), sid, "rollback")

        with api.handle(target, absent_ok=True) as h:
            exists = h is not None
        yield target, exists, hold_key


def public_record(target, exists, hold_key):
    # Uses the same exclusive creator and public reader as producer-init/show-pub.
    created = None if exists else keys.generate_keypair_to_file(target)
    hold_key()
    result = keys.load_public_from_key_file(target)
    require(exists or created == result)
    public = result["public_key_hex"]
    digest = result["public_key_sha256"]
    require(re.fullmatch("[0-9a-f]{64}", public) and public != "0" * 64)
    require(hashlib.sha256(bytes.fromhex(public)).hexdigest() == digest)
    return {"status": "REUSED" if exists else "CREATED",
            "public_key_hex": public, "public_key_sha256": digest}


def main():
    try:
        with private_target() as args:
            record = public_record(*args)
        print(json.dumps(record, sort_keys=True))
    except Exception as exc:
        # No raw exception, path, file, or key material in the logs.
        print("P2_PRODUCER_STOP " + store.reason(exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
