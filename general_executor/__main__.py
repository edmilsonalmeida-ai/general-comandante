"""CLI entry for general_executor package.

  python -m general_executor auth
  python -m general_executor auth --require-windows-lab
"""
from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in {"-h", "--help", "help"}:
        sys.stdout.write(
            "usage: python -m general_executor auth [--require-windows-lab]\n"
            "  auth  unified authentication preflight (no paid calls, no secret echo)\n"
        )
        return 0
    cmd = argv[0]
    if cmd == "auth":
        from general_executor.executor_auth_preflight import main as auth_main

        return auth_main(argv[1:])
    sys.stderr.write(f"unknown command: {cmd}\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
