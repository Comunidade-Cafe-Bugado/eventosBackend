"""Quem confirma a gravacao e o servico: um commit no repositorio pode deixar dados pela metade."""

import re
from pathlib import Path

REPOSITORIOS = Path(__file__).parents[2] / "app" / "repositories"


def test_repositorios_nao_fazem_commit():
    arquivos = list(REPOSITORIOS.rglob("*.py"))
    assert arquivos

    com_commit = [a.name for a in arquivos if re.search(r"\.commit\(", a.read_text(encoding="utf-8"))]
    assert com_commit == [], "Use flush() no repositorio e commit() no servico (ver CONTRIBUTING.md)."
