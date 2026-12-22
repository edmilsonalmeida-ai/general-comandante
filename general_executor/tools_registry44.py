"""Local LAB tool registry and CLI; off by default. Not a hosted MCP server."""
import argparse
from dataclasses import asdict
import json
import sys
from typing import Callable
from .connectors_ibge44 import IbgeLab
from .public_get44 import Capability, ConnectorError, municipality_code

MAX_ARGS_CHARS = 1024

TOOLS = {
    "ibge_municipality_get": (Capability.MUNICIPALITY, "Localidade municipal IBGE por código oficial."),
    "sidra_population_2022_get": (Capability.POPULATION, "População residente municipal Censo 2022 SIDRA 4714/v93."),
}

def manifest():
    return {"version": "general-tools44-v1", "state": "LAB_DISABLED_DEFAULT",
            "mcp_status": "tool_schema_candidate_not_server",
            "tools": [{
                "name": name,
                "description": description + " Consulta pública, sem credencial; requer autorização do runtime.",
                "inputSchema": {"type": "object", "properties": {"municipality": {
                    "type": "integer", "minimum": 1000000, "maximum": 9999999}},
                    "required": ["municipality"], "additionalProperties": False},
                "annotations": {"readOnlyHint": True, "destructiveHint": False,
                                "idempotentHint": False, "openWorldHint": True}
            } for name, (_, description) in TOOLS.items()]}

class ToolRegistry:
    def __init__(self, *, approved=frozenset(), fixture_transport: Callable | None = None):
        if type(approved) is not frozenset or any(type(c) is not Capability for c in approved):
            raise ConnectorError("invalid_transport_policy")
        if fixture_transport is not None and (not callable(fixture_transport) or approved):
            raise ConnectorError("invalid_transport_policy")
        self._approved, self._fixture = approved, fixture_transport

    def call(self, name, args):
        if type(name) is not str or name not in TOOLS:
            raise ConnectorError("tool_not_registered")
        if type(args) is not dict or set(args) != {"municipality"}:
            raise ConnectorError("invalid_tool_arguments")
        code = municipality_code(args["municipality"])
        cap, _ = TOOLS[name]
        if self._fixture is None and cap not in self._approved:
            raise ConnectorError("live_disabled")
        adapter = IbgeLab(live=cap in self._approved, fixture_transport=self._fixture)
        value = adapter.municipality(code) if cap is Capability.MUNICIPALITY else adapter.population_2022(code)
        return asdict(value)

def _unique(items):
    result = {}
    for key, val in items:
        if key in result:
            raise ValueError("duplicate")
        result[key] = val
    return result

def parse_args_json(raw):
    if type(raw) is not str or len(raw) > MAX_ARGS_CHARS:
        raise ConnectorError("invalid_tool_arguments")
    try:
        return json.loads(raw, object_pairs_hook=_unique)
    except (UnicodeError, ValueError, RecursionError):
        raise ConnectorError("invalid_tool_arguments") from None

class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "invalid_cli_arguments\n")


def main(argv=None):
    parser = SafeParser(description="GENERAL LAB public tool registry (OFF default)")
    parser.add_argument("--enable-public-get", action="append", choices=[c.value for c in Capability], default=[])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("manifest")
    call = sub.add_parser("call")
    call.add_argument("name", choices=list(TOOLS))
    call.add_argument("args_json")
    parsed = parser.parse_args(argv)
    try:
        if parsed.command == "manifest":
            result = manifest()
        else:
            approved = frozenset(Capability(name) for name in parsed.enable_public_get)
            result = ToolRegistry(approved=approved).call(parsed.name, parse_args_json(parsed.args_json))
        print(json.dumps({"ok": True, "result": result}, ensure_ascii=False, allow_nan=False))
        return 0
    except ConnectorError as exc:
        # Only our own parser/transport exceptions; no upstream raw body printed.
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2

if __name__ == "__main__":
    sys.exit(main())
