"""Read-only verifier of the four pinned GENERAL LAB observation receipts.
No enrollment, grants, learning stage writes, provider requests, or host identity claims.
The digest pins are independent of any mutable index supplied by the caller.
"""
from hashlib import sha256
from pathlib import Path
import json

PINS = {
    2: ("ba3b6e190c4716b8f1950792451959f9f37f37db08000835ff8a793cb5ede174", 5),
    3: ("4454a59124da6fd2369c4a986fec70636c640995062fc3032eac6e03b56bfec9", 5),
    4: ("28a8f176eb91402825869dcd12f838c16afd191d7e15a89ac61ca8aa38720236", 6),
    5: ("10b7f99dce58151e896f2d98ccf5b2827553d19b7e77994054b8e363d2070d2a", 3),
}
PREFIX = "GENERAL-FONTES-MICELIO-20261224-C"

def verify_receipt(cycle, raw):
    if type(cycle) is not int or cycle not in PINS or type(raw) is not bytes or not 0 < len(raw) <= 65536:
        raise ValueError("Invalid receipt input")
    digest, count = PINS[cycle]
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Pinned digest mismatch")
    row = json.loads(raw)
    if (row["mission"] != PREFIX + str(cycle) or row["scope"] != "GENERAL_LAB_ONLY"
            or row["classification"] != "OBSERVATION_UNVERIFIED_BY_HOST"
            or row["bound"] is not False or row["independent_review"] is not False
            or type(row["paid_model_calls"]) is not int or row["paid_model_calls"] != 0
            or len(row["observations"]) != count):
        raise ValueError("Receipt scope or claims mismatch")
    return {"mission_id": row["mission"], "sha256": digest, "observations": count,
            "content_integrity": True, "historical_identity_bound": False,
            "delivery_verified": False, "learning_verified": False,
            "independent_review": False}

def verify_all(root):
    root = Path(root)
    return [verify_receipt(cycle, (root / (PREFIX + str(cycle) + ".json")).read_bytes())
            for cycle in sorted(PINS)]

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "docs" / "missoes" / "receipts"
    print(json.dumps(verify_all(root), indent=2))
