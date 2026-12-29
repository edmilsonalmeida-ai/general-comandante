"""Disposable Windows DPAPI proof of concept. Never use a real host key.

Creates a new synthetic key inside a temporary directory, protects it with
CurrentUser DPAPI and verifies possession in distinct processes. No ACL change,
existing credentials, key export, or deployment. No claims about reboot or
cross-user isolation, durable host ACLs, or real adapter enrollment.
"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def dpapi(value, *, decrypt=False):
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr = ctypes.POINTER(Blob)
    protect = crypt.CryptProtectData
    protect.argtypes = [ptr, wintypes.LPCWSTR, ptr, ctypes.c_void_p,
                        ctypes.c_void_p, wintypes.DWORD, ptr]
    protect.restype = wintypes.BOOL
    unprotect = crypt.CryptUnprotectData
    unprotect.argtypes = [ptr, ctypes.c_void_p, ptr, ctypes.c_void_p,
                          ctypes.c_void_p, wintypes.DWORD, ptr]
    unprotect.restype = wintypes.BOOL
    free = kernel.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    buf = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    source, out = Blob(len(value), buf), Blob()
    try:
        fn = unprotect if decrypt else protect
        # UI forbidden, never CRYPTPROTECT_LOCAL_MACHINE.
        if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):
            raise OSError("FIXTURE_DPAPI_DENIED")
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.memset(buf, 0, len(value))
        if out.pbData:
            ctypes.memset(out.pbData, 0, out.cbData)
            free(out.pbData)


def child(mode, file, challenge):
    if mode == "create":
        key = Ed25519PrivateKey.generate()
        encrypted = dpapi(key.private_bytes_raw())
        with file.open("xb") as stream:
            stream.write(encrypted)
            stream.flush()
            os.fsync(stream.fileno())
    elif mode == "reload":
        key = Ed25519PrivateKey.from_private_bytes(dpapi(file.read_bytes(), decrypt=True))
    else:
        raise ValueError("FIXTURE_MODE")
    message = b"winbridge-dpapi-fixture-v1:" + bytes.fromhex(challenge)
    print(json.dumps({"public": key.public_key().public_bytes_raw().hex(),
                      "signature": key.sign(message).hex(), "pid": os.getpid()}))


def main():
    if os.name != "nt":
        raise RuntimeError("WINDOWS_FIXTURE_REQUIRED")
    if len(sys.argv) == 5 and sys.argv[1] == "--child":
        try:
            child(sys.argv[2], Path(sys.argv[3]), sys.argv[4])
        except (OSError, ValueError):
            print("FIXTURE_DENIED")
            sys.exit(2)
        return
    if len(sys.argv) != 1:
        raise RuntimeError("FIXTURE_ARGS")
    with tempfile.TemporaryDirectory(prefix="winbridge-dpapi-fixture-") as tmp:
        file = Path(tmp) / "synthetic.dpapi"
        def run(mode, path, challenge):
            return subprocess.run([sys.executable, __file__, "--child", mode, str(path), challenge],
                                  capture_output=True, text=True, timeout=30, check=False)
        a, b = secrets.token_hex(32), secrets.token_hex(32)
        first = run("create", file, a)
        assert first.returncode == 0
        one = json.loads(first.stdout)
        pin = Ed25519PublicKey.from_public_bytes(bytes.fromhex(one["public"]))
        pin.verify(bytes.fromhex(one["signature"]), b"winbridge-dpapi-fixture-v1:" + bytes.fromhex(a))
        second = run("reload", file, b)
        assert second.returncode == 0
        two = json.loads(second.stdout)
        assert one["public"] == two["public"] and one["pid"] != two["pid"]
        pin.verify(bytes.fromhex(two["signature"]), b"winbridge-dpapi-fixture-v1:" + bytes.fromhex(b))
        try:
            pin.verify(bytes.fromhex(one["signature"]), b"winbridge-dpapi-fixture-v1:" + bytes.fromhex(b))
        except InvalidSignature:
            pass
        else:
            raise AssertionError("STALE_CHALLENGE_ACCEPTED")
        bad = Path(tmp) / "truncated.dpapi"
        bad.write_bytes(file.read_bytes()[:8])
        denied = run("reload", bad, secrets.token_hex(32))
        assert denied.returncode == 2 and denied.stdout.strip() == "FIXTURE_DENIED"
        duplicate = run("create", file, secrets.token_hex(32))
        assert duplicate.returncode == 2
    print("WINBRIDGE_DPAPI_FIXTURE_PASS processes=2 negatives=3 current_user=true live_host=false acl_verified=false reboot=false")


if __name__ == "__main__":
    main()
