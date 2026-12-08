"""Ensaio reproduzível de ponta a ponta em workspaces descartáveis."""
from contextlib import closing
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(workspace: Path, *args: str):
    print("$ python3 -B -m engrenagem --workspace <temporário>", *args, flush=True)
    result = subprocess.run(
        [sys.executable, "-B", "-m", "engrenagem", "--workspace", str(workspace), *args],
        cwd=ROOT, capture_output=True, check=True, text=True, encoding="utf-8", timeout=15,
    )
    if result.stderr:
        print(result.stderr.rstrip())
    return json.loads(result.stdout)


def require(check: bool, description: str) -> None:
    if not check:
        raise RuntimeError(description)
    print(f"PASS: {description}")


def smoke(workspace: Path) -> None:
    original = workspace / "original"
    restored = workspace / "restaurado"
    original.mkdir()
    restored.mkdir()
    report = run(original, "diagnostico")
    require(report["banco"]["estado"] == "nao_inicializado" and not (original / "data").exists(),
            "diagnóstico sem criar dados")
    status = run(original, "init")
    require(status["esquema"] == 1, "esquema 1")
    project = run(original, "projetos", "adicionar", "Projeto sintético", ".")
    module = run(original, "modulos", "registrar", "contexto-local", "1.0.0", "contexto.leitura")
    require(run(original, "projetos", "listar") == [project], "projeto persistido")
    require(run(original, "modulos", "listar") == [module], "módulo persistido")
    project = run(original, "projetos", "arquivar", project["id"])
    events = run(original, "eventos", "listar")
    require([e["tipo"] for e in events] == ["projeto.criado", "modulo.registrado", "projeto.arquivado"],
            "três eventos na ordem de gravação")
    source_file = Path(status["caminho"])
    copy_file = workspace / "backup.sqlite3"
    with (closing(sqlite3.connect(source_file.as_uri() + "?mode=ro", uri=True)) as source,
          closing(sqlite3.connect(copy_file)) as backup):
        source.backup(backup)
        require(backup.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "integrity_check do backup")
    (restored / "data").mkdir()
    shutil.copyfile(copy_file, restored / "data/studio.sqlite3")
    require(run(restored, "diagnostico")["banco"]["estado"] == "pronto", "banco restaurado reconhecido")
    require(run(restored, "projetos", "listar") == [project], "projeto arquivado restaurado")
    require(run(restored, "modulos", "listar") == [module], "módulo restaurado")
    require(run(restored, "eventos", "listar") == events, "eventos restaurados integralmente")


if __name__ == "__main__":
    print(f"Python {platform.python_version()} / SQLite {sqlite3.sqlite_version}")
    with tempfile.TemporaryDirectory(prefix="engrenagem-smoke-") as temp:
        smoke(Path(temp))
