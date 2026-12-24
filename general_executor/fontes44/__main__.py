"""Personal local CLI, separated from the authenticated broker entry point."""

import asyncio
import sys

from general_executor.public_get44 import Capability
from general_executor.tools_registry44 import SafeParser

from .lote import canon
from .servidor import GROUPS, LIMIT, NAMES, catalog, load_json, safe_call, serve


def main():
    parser = SafeParser(allow_abbrev=False)
    parser.add_argument(
        "--enable-public-get",
        action="append",
        choices=[c.value for c in Capability],
        default=[],
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("listar").add_argument("--grupo", choices=GROUPS)
    call = commands.add_parser("consultar")
    call.add_argument("tool", choices=NAMES)
    call.add_argument("args", nargs="?")
    commands.add_parser("mcp", allow_abbrev=False).add_argument(
        "--grupo", choices=GROUPS, required=True
    )
    a = parser.parse_args()
    approved = frozenset(Capability(c) for c in a.enable_public_get)
    if a.command == "mcp":
        if approved and a.grupo != "territorio":
            parser.error("invalid_policy")
        asyncio.run(serve(a.grupo, approved))
        return 0
    if a.command == "listar":
        result = {"ok": True, "tools": catalog(a.grupo)}
    else:
        try:
            args = load_json(
                a.args
                if a.args is not None
                else sys.stdin.buffer.read(LIMIT + 1).decode("utf-8")
            )
            result = safe_call(a.tool, args, approved=approved)
        except (ValueError, TypeError, RecursionError, OverflowError):
            result = {"ok": False, "error": "invalid_arguments"}
    sys.stdout.buffer.write(canon(result) + b"\n")
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
