"""Stage the minimal runtime for pip. Never include broker, SQL, credentials or tests."""

import argparse
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "core/br_science_catalog44.py",
    "general_executor/connectors_ambiental44.py",
    "general_executor/connectors_biblio44.py",
    "general_executor/connectors_educacao44.py",
    "general_executor/connectors_ibge44.py",
    "general_executor/connectors_legal44.py",
    "general_executor/public_get44.py",
    "general_executor/tools_registry44.py",
    "general_executor/fontes44/__init__.py",
    "general_executor/fontes44/__main__.py",
    "general_executor/fontes44/deepseek.py",
    "general_executor/fontes44/lote.py",
    "general_executor/fontes44/servidor.py",
    "general_executor/fontes44/bundle.py",
)
CONFIG = """[build-system]
requires = ["setuptools>=70"]
build-backend = "setuptools.build_meta"

[project]
name = "general-fontes44"
version = "0.2.1"
requires-python = ">=3.12"
dependencies = ["mcp==1.29.0"]

[project.scripts]
general-fontes44 = "general_executor.fontes44.__main__:main"

[tool.setuptools]
packages = ["general_executor", "core", "general_executor.fontes44"]
"""


def stage(target):
    target.mkdir(parents=True, exist_ok=False)
    for rel in FILES:
        file = target / rel
        file.parent.mkdir(exist_ok=True, parents=True)
        copyfile(ROOT / rel, file)
    (target / "pyproject.toml").write_text(CONFIG, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    stage(parser.parse_args().output)
