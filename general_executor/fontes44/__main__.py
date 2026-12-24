"""python -m general_executor.fontes44 listar"""

import argparse
import inspect
import json
import sys

from .base import Failure
from .deepseek import strict
from .servidor import GROUPS, TOOLS, catalogue, checkpoint, make_server


def main():
    parser = argparse.ArgumentParser(
        description="Conectores GENERAL 44. Use somente argumentos públicos."
    )
    cmds = parser.add_subparsers(dest="acao", required=True)
    cmds.add_parser("listar")
    call = cmds.add_parser("consultar")
    call.add_argument("operacao", choices=TOOLS)
    call.add_argument(
        "argumentos", nargs="?", default="-", help="Objeto JSON ou - para stdin"
    )
    call.add_argument("--registro", help="Arquivo SQLite privado por projeto")
    call.add_argument("--tarefa", help="ID único para não repetir a consulta")
    server = cmds.add_parser("mcp")
    server.add_argument("--grupo", action="append", choices=GROUPS)
    server.add_argument(
        "--incluir-inep",
        action="store_true",
        help="Permitir leitura de 141 MB por chamada",
    )
    options = parser.parse_args()
    try:
        if options.acao == "mcp":
            make_server(options.grupo, options.incluir_inep).run(transport="stdio")
            return 0
        if options.acao == "listar":
            result = catalogue()
        else:
            args = strict(
                sys.stdin.buffer.read(128001)
                if options.argumentos == "-"
                else options.argumentos
            )
            if not isinstance(args, dict):
                raise ValueError
            fn = TOOLS[options.operacao]
            inspect.signature(fn).bind(**args)
            if bool(options.registro) != bool(options.tarefa):
                parser.error("Use --registro e --tarefa juntos.")
            result = (
                checkpoint(options.registro, options.tarefa, options.operacao, args)
                if options.registro
                else fn(**args)
            )
    except ModuleNotFoundError:
        parser.error("Para MCP instale requirements-fontes44.txt.")
    except Failure as exc:
        result = {"status": "INCONCLUSIVO", "motivo": str(exc)}
    except (ValueError, TypeError, RecursionError):
        result = {
            "status": "INCONCLUSIVO",
            "motivo": "argumentos_ou_registro_invalidos",
        }
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result.get("status", "OK") == "OK" else 2


if __name__ == "__main__":
    raise SystemExit(main())
