"""CLI e serialização dos resultados, sem lógica de domínio."""
import argparse
import json
import logging
import platform
from pathlib import Path
import shutil
import sqlite3
import sys

from . import __version__
from .core.config import CoreError, Settings
from .core.events import EventStream
from .core.modules import Modules
from .core.projects import Projects
from .core.storage import Storage
from . import agent_cli, engineering_cli, knowledge_cli, tie_cli

LOG = logging.getLogger("engrenagem")


def parser() -> argparse.ArgumentParser:
    app = argparse.ArgumentParser(prog="engrenagem", description="Core local do Engrenagem Studio")
    app.add_argument("--version", action="version", version=__version__)
    app.add_argument("--workspace", type=Path, default=Path.cwd(), help="diretório de estado local")
    commands = app.add_subparsers(dest="command", required=True)
    commands.add_parser("diagnostico", help="inspeciona o ambiente sem criar estado")
    commands.add_parser("init", help="inicializa o esquema local")
    projects = commands.add_parser("projetos", help="administra projetos locais")
    actions = projects.add_subparsers(dest="action", required=True)
    add = actions.add_parser("adicionar", help="cadastra um diretório existente")
    add.add_argument("nome")
    add.add_argument("caminho", type=Path)
    actions.add_parser("listar", help="lista projetos cadastrados")
    archive = actions.add_parser("arquivar", help="arquiva sem excluir arquivos")
    archive.add_argument("id")
    events = commands.add_parser("eventos", help="consulta a trilha de eventos")
    feed = events.add_subparsers(dest="action", required=True).add_parser("listar")
    feed.add_argument("--apos", type=int, default=0)
    feed.add_argument("--limite", type=int, default=50)
    modules = commands.add_parser("modulos", help="catálogo declarativo de módulos")
    module_actions = modules.add_subparsers(dest="action", required=True)
    register = module_actions.add_parser("registrar", help="registra metadados sem executar código")
    register.add_argument("id")
    register.add_argument("versao")
    register.add_argument("capacidades", nargs="*")
    module_actions.add_parser("listar")
    knowledge_cli.add_commands(commands)
    agent_cli.add_commands(commands)
    tie_cli.add_commands(commands)
    engineering_cli.add_commands(commands)
    return app


def diagnostic(settings: Settings, storage: Storage) -> dict:
    return {
        "versao": __version__,
        "workspace": str(settings.workspace),
        "configuracao": str(settings.config_file) if settings.config_file else None,
        "ambiente": {
            "sistema": platform.system(), "arquitetura": platform.machine(),
            "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "executaveis": {name: bool(shutil.which(name)) for name in ("git", "hermes", "codex", "claude")},
        },
        "banco": storage.status(),
    }


def execute(args: argparse.Namespace, settings: Settings, storage: Storage):
    if args.command == "init":
        return storage.init()
    if args.command == "diagnostico":
        return diagnostic(settings, storage)
    if args.command in {"memoria", "migrar-conhecimento", "contexto"}:
        return knowledge_cli.run(args, storage)
    if args.command == 'agentes':
        return agent_cli.run(args, storage)
    if args.command == 'tecnologia':
        return tie_cli.run(args, storage)
    if args.command == 'engenharia':
        return engineering_cli.run(args, storage)
    if args.command == "eventos":
        return EventStream(storage).read(after=args.apos, limit=args.limite)
    if args.command == "modulos":
        modules = Modules(storage)
        if args.action == "registrar":
            record = modules.register(args.id, args.versao, args.capacidades)
            LOG.info("modulo.registrado")
            return record
        return modules.list()
    projects = Projects(storage)
    if args.action == "adicionar":
        project = projects.add(args.nome, args.caminho)
        LOG.info("projeto.criado")
        return project
    if args.action == "arquivar":
        project = projects.archive(args.id)
        LOG.info("projeto.arquivar concluído")
        return project
    return projects.list()


def main() -> int:
    args = parser().parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.load(args.workspace)
        result = execute(args, settings, Storage(settings))
    except CoreError as exc:
        LOG.error("%s", exc)
        return 2
    except sqlite3.Error as exc:
        LOG.error("falha SQLite (%s)", getattr(exc, "sqlite_errorname", "sem código"))
        return 2
    except (OSError, RuntimeError, ValueError) as exc:
        LOG.error("falha local (%s)", type(exc).__name__)
        return 2
    if isinstance(result, str):
        sys.stdout.buffer.write(result.encode("utf-8"))
    else:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
