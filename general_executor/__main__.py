"""No default network calls. Explicit live operation is synthetic only."""
import argparse
import json
import os
import sqlite3
import sys

from general_executor.executor import Blocked, OUTPUT_LIMIT, STAGES, run
from general_executor.providers import ChatAdapter
from general_executor.status import status

KEYS = {"openai": "OPENAI_API_KEY", "deepseek": "DEEPSEEK_API_KEY"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight", action="store_true")
    group.add_argument("--live-synthetic", action="store_true")
    parser.add_argument("--ledger", default=os.environ.get("GENERAL_SHARED_LEDGER"))
    args = parser.parse_args()
    missing = [var for var in KEYS.values() if not os.environ.get(var)]
    if not args.ledger:
        missing.append("GENERAL_SHARED_LEDGER")
    if os.environ.get("GENERAL_LEDGER_RECONCILED") != "1":
        missing.append("confirmação da conciliação do ledger global")
    if missing:
        print(json.dumps({"network_calls": 0, "missing": missing}, ensure_ascii=False))
        return 2
    try:
        adapters = {provider: ChatAdapter(provider, os.environ[var]) for provider, var in KEYS.items()}
        ledger_status = status(args.ledger)
        if ledger_status["cap_micro_usd"] != 2_000_000 or ledger_status["reserved_micro_usd"]:
            raise Blocked("Saldo global indisponível ou chamadas sem conciliação.")
        if args.preflight:
            ceiling = sum(adapters[provider].reserve_ceiling(OUTPUT_LIMIT) for _, provider, _ in STAGES)
            print(json.dumps({"network_calls": 0, "ledger": ledger_status,
                              "worst_case_for_fresh_run_micro_usd": ceiling,
                              "fresh_run_ceiling_fits": ceiling <= ledger_status["available_micro_usd"],
                              "credentials_present_not_validated": True}))
            if ceiling > ledger_status["available_micro_usd"]:
                return 2
        else:
            print(json.dumps(run(args.ledger, adapters, mode="live"), ensure_ascii=False))
    except (Blocked, sqlite3.Error) as exc:
        print(str(exc) if isinstance(exc, Blocked) else "Ledger indisponível ou incompatível.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
