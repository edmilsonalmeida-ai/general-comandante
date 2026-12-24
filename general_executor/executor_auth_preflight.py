"""Unified executor authentication preflight for GENERAL.

Reuses existing planes without opening paid transports or printing secrets:
- Runner identity (GENERAL-LAB-WINDOWS when required)
- OpenAI private tunnel credential *shape* (PR #60, merged)
- Restricted PostgreSQL host role flags (PR #61 LAB)
- LabAuthority offline fixture (#26)
- Neon read-only probe flags (#35)
- DeepSeek / OpenAI API key *shape* only

Never starts daemons, never echoes secrets, never dispatches models.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Optional


TUNNEL_ID_RE = re.compile(r"tunnel_[0-9a-f]{32}\Z")
NEON_HOST_RE = re.compile(
    r"(?:ep-[a-z0-9-]+\.[a-z0-9.-]+\.(?:neon\.tech|neon\.build)|"
    r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.neon\.tech)\Z"
)


@dataclass(frozen=True)
class PlaneStatus:
    plane: str
    status: str  # READY | MISSING | BLOCKED | N_A
    detail: str


def _shape_api_key(value: Optional[str], prefix: str = "sk-") -> str:
    if not value:
        return "MISSING"
    if any(c.isspace() for c in value) or len(value) < 25:
        return "BLOCKED"
    if prefix and not value.startswith(prefix):
        return "BLOCKED"
    return "READY"


def _shape_tunnel_id(value: Optional[str]) -> str:
    if not value:
        return "MISSING"
    return "READY" if TUNNEL_ID_RE.fullmatch(value) else "BLOCKED"


def _shape_neon_host(value: Optional[str]) -> str:
    if not value:
        return "MISSING"
    return "READY" if NEON_HOST_RE.fullmatch(value) else "BLOCKED"


def check_runner(env: Mapping[str, str], *, require_windows_lab: bool = False) -> PlaneStatus:
    name = env.get("RUNNER_NAME", "")
    platform = sys.platform
    if require_windows_lab:
        if platform != "win32" or name != "GENERAL-LAB-WINDOWS":
            return PlaneStatus("runner", "BLOCKED", "require GENERAL-LAB-WINDOWS on win32")
        return PlaneStatus("runner", "READY", "GENERAL-LAB-WINDOWS")
    if name:
        return PlaneStatus("runner", "READY", f"runner_name={name}")
    return PlaneStatus("runner", "N_A", f"platform={platform}; no RUNNER_NAME")


def check_tunnel_plane(env: Mapping[str, str]) -> PlaneStatus:
    key_st = _shape_api_key(env.get("CONTROL_PLANE_API_KEY"))
    id_st = _shape_tunnel_id(env.get("CONTROL_PLANE_TUNNEL_ID"))
    if key_st == "READY" and id_st == "READY":
        return PlaneStatus(
            "tunnel_control_plane",
            "READY",
            "shape ok — live probe: workflow general-fontes-tunnel-lab-check on main (#60)",
        )
    if key_st == "MISSING" and id_st == "MISSING":
        return PlaneStatus("tunnel_control_plane", "MISSING", "no tunnel env vars")
    return PlaneStatus(
        "tunnel_control_plane",
        "BLOCKED",
        f"key={key_st} tunnel_id={id_st}",
    )


def check_provider_keys(env: Mapping[str, str]) -> list[PlaneStatus]:
    planes = []
    oa = env.get("GENERAL_OPENAI_API_KEY") or env.get("OPENAI_API_KEY")
    planes.append(
        PlaneStatus("openai_api_key", _shape_api_key(oa), "shape only; no network call")
    )
    ds = env.get("GENERAL_DEEPSEEK_API_KEY") or env.get("DEEPSEEK_API_KEY")
    if not ds:
        st = "MISSING"
    elif any(c.isspace() for c in ds) or len(ds) < 20:
        st = "BLOCKED"
    else:
        st = "READY"
    planes.append(PlaneStatus("deepseek_api_key", st, "shape only; no network call"))
    return planes


def check_neon_plane(env: Mapping[str, str]) -> PlaneStatus:
    """Legacy probe role general_ci_probe (postgres_actions_preflight)."""
    allowed = env.get("GENERAL_NEON_PREFLIGHT_ALLOWED")
    host = env.get("GENERAL_PGHOST") or env.get("GENERAL_LAB_PGHOST")
    host_st = _shape_neon_host(host)
    pwd = env.get("GENERAL_PGPASSWORD") or env.get("GENERAL_LAB_HOST_PASSWORD")
    pwd_st = (
        "READY"
        if pwd and not any(c in pwd for c in "\r\n\x00") and len(pwd) <= 1024
        else ("MISSING" if not pwd else "BLOCKED")
    )
    if allowed != "yes":
        return PlaneStatus(
            "neon_readonly",
            "BLOCKED" if (host_st != "MISSING" or pwd_st != "MISSING") else "MISSING",
            "GENERAL_NEON_PREFLIGHT_ALLOWED must be yes for general_ci_probe path",
        )
    if host_st == "READY" and pwd_st == "READY":
        return PlaneStatus(
            "neon_readonly",
            "READY",
            "flags ready for postgres_actions_preflight (not executed here)",
        )
    return PlaneStatus("neon_readonly", "BLOCKED", f"host={host_st} password={pwd_st}")


def check_host_pg_plane(env: Mapping[str, str]) -> PlaneStatus:
    """Restricted host role general35_host (PR #61 LAB workflow). Shape only."""
    host = env.get("GENERAL_LAB_PGHOST") or env.get("PGHOST")
    pwd = env.get("GENERAL_LAB_HOST_PASSWORD") or env.get("PGPASSWORD")
    host_st = _shape_neon_host(host)
    if not host and not pwd:
        return PlaneStatus(
            "postgres_host_auth",
            "MISSING",
            "GENERAL_LAB_PGHOST / GENERAL_LAB_HOST_PASSWORD unset (PR #61)",
        )
    if host_st != "READY":
        return PlaneStatus("postgres_host_auth", "BLOCKED", f"host_shape={host_st}")
    if not pwd or any(c in pwd for c in "\r\n\x00") or len(pwd) > 1024:
        return PlaneStatus("postgres_host_auth", "BLOCKED", "password_shape_invalid")
    return PlaneStatus(
        "postgres_host_auth",
        "READY",
        "shape ok — live: workflow general35-host-auth-lab on main after merge #61",
    )


def check_ledger_flags(env: Mapping[str, str]) -> PlaneStatus:
    path = env.get("GENERAL_SHARED_LEDGER")
    reconciled = env.get("GENERAL_LEDGER_RECONCILED")
    if not path:
        return PlaneStatus("shared_ledger", "MISSING", "GENERAL_SHARED_LEDGER unset")
    if reconciled != "1":
        return PlaneStatus(
            "shared_ledger",
            "BLOCKED",
            "path set but GENERAL_LEDGER_RECONCILED!=1",
        )
    return PlaneStatus("shared_ledger", "READY", "path+reconciled flag present (file not opened)")


def check_lab_authority_offline() -> PlaneStatus:
    """Exercise LabAuthority fixture in memory; no real ledger."""
    try:
        from general_executor.lab_dispatch_authority import Intent, LabAuthority, QUOTA
        import hashlib
        from time import time

        auth = LabAuthority(
            settled_micro_usd=0,
            legacy_held_micro_usd=0,
            quota_turns=3,
            fixture_tariff="fixture-tariff-v1",
        )
        try:
            payload = b"auth-preflight-fixture"
            intent = Intent(
                request_id="auth-preflight-1",
                owner="lab-principal",
                mode=QUOTA,
                payload_sha256=hashlib.sha256(payload).hexdigest(),
                max_micro_usd=0,
                tariff_revision="quota-only",
            )
            digest = intent.digest()
            auth.approve_fixture(intent, digest, int(time()) + 600)
            permit = auth.reserve_before_transport_fixture(intent, "lab-principal", payload)
            if not isinstance(permit, str) or len(permit) < 16:
                return PlaneStatus("lab_authority", "BLOCKED", "invalid permit")
            auth.settle_fixture(
                "auth-preflight-1", "lab-principal", permit, 0, "fixture-receipt-1"
            )
            return PlaneStatus(
                "lab_authority",
                "READY",
                "offline approve/reserve/settle fixture OK",
            )
        finally:
            auth.close()
    except Exception as exc:  # noqa: BLE001
        return PlaneStatus(
            "lab_authority",
            "BLOCKED",
            f"fixture_failed:{type(exc).__name__}",
        )


def run_preflight(
    env: Optional[Mapping[str, str]] = None,
    *,
    require_windows_lab: bool = False,
    include_lab_authority: bool = True,
) -> dict[str, Any]:
    env = env if env is not None else os.environ
    planes: list[PlaneStatus] = [
        check_runner(env, require_windows_lab=require_windows_lab),
        check_tunnel_plane(env),
        *check_provider_keys(env),
        check_host_pg_plane(env),
        check_neon_plane(env),
        check_ledger_flags(env),
    ]
    if include_lab_authority:
        planes.append(check_lab_authority_offline())

    ready = [p.plane for p in planes if p.status == "READY"]
    missing = [p.plane for p in planes if p.status == "MISSING"]
    blocked = [p.plane for p in planes if p.status == "BLOCKED"]

    bootstrap_ok = (
        ("runner" in ready or not require_windows_lab)
        and "lab_authority" in ready
        and (
            "tunnel_control_plane" in ready
            or "openai_api_key" in ready
            or "deepseek_api_key" in ready
        )
    )

    return {
        "event": "GENERAL_EXECUTOR_AUTH_PREFLIGHT",
        "paid_calls": 0,
        "secrets_echoed": False,
        "bootstrap_ok": bootstrap_ok,
        "matrix": {
            "tunnel_workflow": "general-fontes-tunnel-lab-check (#60 merged)",
            "host_pg_workflow": "general35-host-auth-lab (PR #61)",
            "dispatch_authority": "lab_dispatch_authority LabAuthority fixture",
            "broker_permanent_identities": "NO-GO until #35 gate",
        },
        "ready": ready,
        "missing": missing,
        "blocked": blocked,
        "planes": [asdict(p) for p in planes],
        "next_actions": _next_actions(ready, missing, blocked),
    }


def _next_actions(ready: list[str], missing: list[str], blocked: list[str]) -> list[str]:
    actions = []
    if "tunnel_control_plane" in missing:
        actions.append(
            "Actions → general-fontes-tunnel-lab-check on main (env general-fontes-tunnel-lab, #60)"
        )
    if "tunnel_control_plane" in blocked:
        actions.append("Fix tunnel key/id shape; do not log secret values")
    if "postgres_host_auth" in missing:
        actions.append(
            "After merge #61: set GENERAL_LAB_PGHOST + GENERAL_LAB_HOST_PASSWORD in env lab; dispatch host-auth workflow"
        )
    if "postgres_host_auth" in blocked:
        actions.append("Fix Neon host/password shape for general35_host")
    if "deepseek_api_key" in missing and "openai_api_key" in missing:
        actions.append(
            "Set GENERAL_DEEPSEEK_API_KEY and/or GENERAL_OPENAI_API_KEY on trusted host only"
        )
    if "shared_ledger" in missing or "shared_ledger" in blocked:
        actions.append(
            "Bootstrap SQLite ledger once; set GENERAL_SHARED_LEDGER and GENERAL_LEDGER_RECONCILED=1"
        )
    if "lab_authority" in ready and len(actions) == 0:
        actions.append("Planes ready offline — run live probes on host then cotado/pago sob LabAuthority")
    if not actions:
        actions.append("Re-run: python -m general_executor auth --require-windows-lab")
    return actions


def main(argv: Optional[list[str]] = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    require_win = "--require-windows-lab" in argv
    report = run_preflight(require_windows_lab=require_win)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if "lab_authority" in report["blocked"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
