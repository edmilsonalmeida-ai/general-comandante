"""Municipal public LAB assignment. The same bounded plan runs on each side of the private pipe."""

import re
from contextvars import ContextVar
from hashlib import sha256
from uuid import UUID, uuid5

from core.colony_fontes44 import reservation
from core.colony_postgres_broker import canonical
from general_executor.public_get44 import UF, GetSpec, municipality_code
from general_executor.tools_registry44 import TOOLS

_CITY = ContextVar("authorized_municipality", default=5107040)
OPS = ("ibge_municipality_get", "sidra_population_2022_get")
ROLES = ("general", "micelio")
ORDER = (0, 1, 0, 1, 0, 0, 1)
MISSION = "b91545ad-cee8-4bee-aed4-dd2b21bccc2d"


def validated(raw):
    if type(raw) is not str or not re.fullmatch("[1-9][0-9]{6}", raw):
        raise ValueError("municipality")
    return municipality_code(int(raw))


def city():
    return _CITY.get()


def scope():
    return (
        MISSION
        if city() == 5107040
        else str(uuid5(UUID(MISSION), "municipality:" + str(city())))
    )


def ids():
    return tuple(str(uuid5(UUID(scope()), op)) for op in OPS)


def keys_for_city():
    return tuple(
        "public35." + s + "." + scope() for s in ("source", "comparison", "retained")
    )


def ensure(ok):
    if not ok:
        raise ValueError("public_assignment")


def reference(value):
    return "sha256:" + sha256(canonical(value)).hexdigest()


def request(which):
    task = "territory35." + scope() + "." + ROLES[which]
    return task, OPS[which], {"municipality": city()}


def verified(which, record):
    ensure(record["ok"] is True)
    result = record["result"]
    e = result["evidence"]
    cap = TOOLS[OPS[which]][0]
    ensure(
        e["transport"] == "live_http"
        and e["status_code"] == 200
        and e["source_url"] == GetSpec(cap, city()).url
        and e["operation"] == cap.value
        and e["cost_mode"] == "unmetered_public_get"
        and 0 < e["raw_bytes"] <= 65536
        and re.fullmatch("[0-9a-f]{64}", e["raw_sha256"])
    )
    value = result["value"]
    ensure(reference(value) == "sha256:" + e["normalized_sha256"])
    if which == 0:
        ensure(
            set(value) == {"code", "name", "uf_code", "uf"}
            and value["code"] == city()
            and value["uf_code"] == city() // 100000
            and value["uf"] == UF[city() // 100000]
            and isinstance(value["name"], str)
            and value["name"].isprintable()
            and 0 < len(value["name"]) <= 200
            and (city() != 5107040 or value["name"] == "Primavera do Leste")
        )
    else:
        ensure(
            value["municipality_code"] == city()
            and value["source_table"] == 4714
            and value["year"] == 2022
            and value["source_variable"] == 93
            and value["status"] == "observed"
            and value["unit"] == "Pessoas"
            and type(value["count"]) is int
            and 0 < value["count"] <= 203080756
        )
    return value


def lesson(local, series):
    city = verified(0, local)
    row = verified(1, series)
    ensure(
        city["code"] == row["municipality_code"]
        and row["municipality_name"] == city["name"] + " (" + city["uf"] + ")"
    )
    return {
        "municipality": city["code"],
        "name": city["name"],
        "uf": city["uf"],
        "census": row["year"],
        "residents": row["count"],
        "unit": row["unit"],
        "evidence": [reference(local), reference(series)],
    }


def save(key, value):
    return {"key": key, "version": 1, "value": reference(value)}


def plan(index, actors):
    """Receive no arbitrary command, URL, tool, prompt, SQL or policy from the caller."""
    me = ORDER[index]
    peer = 1 - me
    ensure(len(actors) == 2 and actors[0] != actors[1])
    yield "open", {}
    memory = yield "read_memory", {}
    messages = yield "read_messages", {}
    keys = set() if index < 2 else {keys_for_city()[0]}
    if index > 2:
        keys.add(keys_for_city()[1])
    if index >= 5:
        keys.add(keys_for_city()[2])
    ensure(set(memory) == keys and len(messages) == min(index, 2))
    records = [None, None]
    for k in range(min(index, 2)):
        msg = messages[ids()[k]]
        ensure(
            msg["sender"] == actors[k]
            and msg["recipient"] == actors[1 - k]
            and msg["reply_to"] == (ids()[0] if k else None)
            and msg["acknowledged"] == (index >= k + 2)
        )
        records[k] = msg["record"]
        ensure(msg["payload"] == {"ref": reference(records[k])})
        verified(k, records[k])
    if index < 2:
        # Only Micélio can reach the second tool, after accepting the matching city.
        if index == 1:
            ensure(verified(0, records[0])["code"] == city())
        records[me] = yield "put_memory", reservation(*request(me))
        if records[me].get("ok") is False:
            yield "close", {}
            return
        verified(me, records[me])
        yield "put_memory", save(keys_for_city()[0], records[me])
    else:
        ensure(memory[keys_for_city()[0]] == reference(records[me]))
    if index > 0:
        summary = lesson(*records)
        if index >= 5:
            ensure(memory[keys_for_city()[1]] == reference(summary))
            ensure(
                memory[keys_for_city()[2]]
                == reference(
                    {
                        "from": reference(summary),
                        "benchmark": 100000,
                        "difference": 100000 - summary["residents"],
                    }
                )
            )
        elif index < 3:
            yield "put_memory", save(keys_for_city()[1], summary)
        else:
            ensure(memory[keys_for_city()[1]] == reference(summary))
            # Both sides independently use the verified prior comparison to
            # calculate the same distance from a synthetic 100k benchmark.
            yield (
                "put_memory",
                save(
                    keys_for_city()[2],
                    {
                        "from": memory[keys_for_city()[1]],
                        "benchmark": 100000,
                        "difference": 100000 - summary["residents"],
                    },
                ),
            )
    if index < 2:
        msg = {
            "message_id": ids()[me],
            "peer": actors[peer],
            "value": reference(records[me]),
        }
        if me == 1:
            msg["reply_to"] = ids()[0]
        yield ("reply" if me else "send"), msg
    if index in (1, 2):
        yield "ack", {"message_id": ids()[peer]}
    yield "close", {}


def work(role):
    import os

    from core.colony_postgres_broker import sign
    from general_executor.worker35 import _directory, _key, _read, _write

    fd = _directory(".")
    try:
        actor, key = _key(fd, role, create=False)
    finally:
        os.close(fd)
    job = _read()
    ensure(
        job.keys() == {"actors", "index", "session", "seal", "municipality"}
        and type(job["index"]) is int
        and 0 <= job["index"] < len(ORDER)
    )
    _CITY.set(validated(job["municipality"]))
    me = ORDER[job["index"]]
    ensure(role == ROLES[me] and actor == job["actors"][me])
    steps = plan(job["index"], job["actors"])
    data = None
    for _ in range(12):
        try:
            op, args = steps.send(data)
        except StopIteration:
            _write({"state": "COMPLETE"})
            return
        packet = sign(key, job["seal"], actor, job["session"], op, args)
        _write({"request": packet})
        result = _read()
        receipt = result["receipt"]
        ensure(
            receipt["agent_id"] == actor
            and receipt["session_id"] == job["session"]
            and receipt["action"] == op
            and receipt["generation"] == 1
            and not receipt["repeated"]
            and receipt["request_sha256"] == reference(packet["frame"])[7:]
        )
        data = result["data"]
        if op in ("open", "close"):
            ensure(data == job["session"])
    raise ValueError("plan_too_long")
