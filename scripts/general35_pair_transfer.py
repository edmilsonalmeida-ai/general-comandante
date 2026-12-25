"""Sealed public evidence for the authorized GENERAL LAB operator, never private keys.

The trusted host loads the already pinned review module in isolation. The operator
must separately check source, GitHub run, time, local challenge and original pin.
"""

import json
import re
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT = "GENERAL35-operator-record-v1"
ROLES = ("general", "micelio")
LENGTH = 384 + 12 + 1024 + 16


def _require(ok):
    if not ok:
        raise PermissionError("transfer_refused")


def _padding():
    return padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=FORMAT.encode("ascii"),
    )


def _context(gate, config):
    _require(set(config) == {"commitment", "receiver", "challenge", "run", "commit"})
    for field in ("commitment", "challenge"):
        _require(re.fullmatch("[a-f0-9]{64}", config[field]))
    _require(
        re.fullmatch("[1-9][0-9]{0,18}", config["run"])
        and re.fullmatch("[a-f0-9]{40}", config["commit"])
    )
    raw = bytes.fromhex(config["receiver"])
    receiver = serialization.load_der_public_key(raw)
    _require(
        isinstance(receiver, rsa.RSAPublicKey)
        and receiver.key_size == 3072
        and receiver.public_numbers().e == 65537
        and raw
        == receiver.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    return receiver, gate.canonical([FORMAT, config])


def _frame(gate, role, pins, users, config, stamp):
    # "possession" is confined to the existing worker's review domain.
    # The operator nonce also binds the recipient, official run and exact version.
    uid, gid = users[role]
    return gate.canonical(
        {
            "domain": gate.DOMAIN,
            "audience": gate.AUDIENCE,
            "epoch": gate.EPOCH,
            "generation": gate.GENERATION,
            "role": role,
            "uid": uid,
            "gid": gid,
            **pins[role],
            "commitment": config["commitment"],
            "purpose": "possession",
            "nonce": gate.digest([FORMAT, config, stamp, role]),
            "run": config["run"],
            "expected": None,
        }
    )


def _check(gate, config, record):
    _require(
        type(record) is dict and set(record) == {"pins", "accounts", "signed", "stamp"}
    )
    pins, users, stamp = record["pins"], record["accounts"], record["stamp"]
    _require(type(stamp) is int and -15 <= int(time.time()) - stamp <= 600)
    _require(all(len(ids) == 2 for ids in users.values()))
    projection = gate.plan(pins, users)
    _require(gate.digest([gate.DOMAIN, projection]) == config["commitment"])
    _require(set(record["signed"]) == set(ROLES))
    keys = {
        r: ed25519.Ed25519PublicKey.from_public_bytes(bytes.fromhex(pins[r]["public"]))
        for r in ROLES
    }
    for r, other in (ROLES, ROLES[::-1]):
        frame = _frame(gate, r, pins, users, config, stamp)
        signature = bytes.fromhex(record["signed"][r])
        keys[r].verify(signature, frame)
        try:
            keys[other].verify(signature, frame)
        except InvalidSignature:
            continue
        raise PermissionError("unexpected_signer")
    return projection


def seal(gate, config):
    receiver, context = _context(gate, config)
    pins, users = gate.read_host()
    _require(gate.digest([gate.DOMAIN, gate.plan(pins, users)]) == config["commitment"])
    stamp = int(time.time())
    sigs = {
        r: gate.invoke(r, users[r], _frame(gate, r, pins, users, config, stamp)).hex()
        for r in ROLES
    }
    record = {"pins": pins, "accounts": users, "stamp": stamp, "signed": sigs}
    _check(gate, config, record)
    _require(gate.read_host() == (pins, users))
    clear = gate.canonical(record)
    _require(len(clear) <= 1024)
    key = AESGCM.generate_key(bit_length=256)
    nonce = secrets.token_bytes(12)
    data = (
        receiver.encrypt(key, _padding())
        + nonce
        + AESGCM(key).encrypt(nonce, clear.ljust(1024), context)
    )
    _require(len(data) == LENGTH)
    return data


def open_for_owner(gate, config, private, data):
    """Private operator process only. Caller must never print or persist the result."""
    public, context = _context(gate, config)
    _require(
        type(data) is bytes
        and len(data) == LENGTH
        and private.public_key().public_numbers() == public.public_numbers()
    )
    key = private.decrypt(data[:384], _padding())
    raw = AESGCM(key).decrypt(data[384:396], data[396:], context)
    record = json.loads(raw, object_pairs_hook=gate.unique)
    _require(raw == gate.canonical(record).ljust(1024))
    return _check(gate, config, record)
