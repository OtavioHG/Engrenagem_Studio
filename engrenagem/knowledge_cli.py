"""Adaptador CLI da Fase 02; transporte local via JSON e stdin UTF-8."""
import sys

from .core.config import CoreError
from .engines.knowledge_schema import migrate
from .engines.memory import BODY_LIMIT, MARKDOWN_LIMIT, Memory
from .engines.context import Context


def _scope(parser):
    parser.add_argument("--agente")
    parser.add_argument("--tarefa")


def add_commands(commands):
    migration = commands.add_parser("migrar-conhecimento", help="aplica a extensão de memória e contexto")
    migration.add_argument("--sem-fts", action="store_true", help="usa busca textual num banco ainda não migrado")
    memory = commands.add_parser("memoria", help="memória local por projeto")
    memory.add_argument("projeto")
    actions = memory.add_subparsers(dest="action", required=True)
    save = actions.add_parser("registrar", help="lê o corpo em UTF-8 do stdin")
    for field in ("tipo", "titulo", "fonte"):
        save.add_argument(field)
    _scope(save)
    save.add_argument("--estado", default="hipotese")
    save.add_argument("--confianca", type=int)
    save.add_argument("--id")
    save.add_argument("--esperada", type=int)
    search = actions.add_parser("buscar")
    search.add_argument("consulta")
    _scope(search)
    search.add_argument("--tipo")
    search.add_argument("--estado")
    search.add_argument("--limite", type=int, default=20)
    history = actions.add_parser("historico")
    history.add_argument("id")
    history.add_argument("--apos", type=int, default=0)
    history.add_argument("--limite", type=int, default=50)
    export = actions.add_parser("exportar")
    export.add_argument("id")
    export.add_argument("--versao", type=int)
    export.add_argument("--markdown", action="store_true", help="imprime Markdown puro em vez de JSON")
    load = actions.add_parser("importar", help="lê Markdown UTF-8 do stdin")
    load.add_argument("origem")
    _scope(load)
    context = commands.add_parser("contexto", help="índice local e recuperação seletiva")
    context.add_argument("projeto")
    context_actions = context.add_subparsers(dest="action", required=True)
    index = context_actions.add_parser("indexar")
    index.add_argument("--max-arquivos", type=int, default=3000)
    map_parser = context_actions.add_parser("mapa")
    map_parser.add_argument("--pasta")
    map_parser.add_argument("--apos", default="")
    map_parser.add_argument("--limite", type=int, default=50)
    retrieve = context_actions.add_parser("buscar")
    retrieve.add_argument("consulta")
    retrieve.add_argument("--pasta")
    retrieve.add_argument("--tokens", type=int, default=1024)
    retrieve.add_argument("--limite", type=int, default=8)


def read_text(maximum):
    data = sys.stdin.buffer.read(maximum + 1)
    if len(data) > maximum:
        raise CoreError(f"entrada excede {maximum} bytes")
    try:
        return data.decode("utf-8")
    except UnicodeError as exc:
        raise CoreError("entrada deve ser UTF-8") from exc


def run(args, storage):
    if args.command == "migrar-conhecimento":
        return migrate(storage, without_fts=args.sem_fts)
    if args.command == "contexto":
        engine = Context(storage, args.projeto)
        if args.action == "indexar":
            return engine.index(maximum=args.max_arquivos)
        if args.action == "mapa":
            return engine.map(folder=args.pasta, after=args.apos, limit=args.limite)
        return engine.search(args.consulta, folder=args.pasta, budget=args.tokens, limit=args.limite)
    engine = Memory(storage, args.projeto)
    if args.action == "registrar":
        return engine.save(args.tipo, args.titulo, args.fonte, read_text(BODY_LIMIT), agent=args.agente,
                           task=args.tarefa, state=args.estado, confidence=args.confianca,
                           identifier=args.id, expected=args.esperada)
    if args.action == "buscar":
        return engine.search(args.consulta, agent=args.agente, task=args.tarefa, kind=args.tipo,
                             state=args.estado, limit=args.limite)
    if args.action == "historico":
        return engine.history(args.id, after=args.apos, limit=args.limite)
    if args.action == "exportar":
        result = engine.export(args.id, args.versao)
        return result if args.markdown else {"markdown": result}
    return engine.import_markdown(read_text(MARKDOWN_LIMIT), args.origem, agent=args.agente, task=args.tarefa)
