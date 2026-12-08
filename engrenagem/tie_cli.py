"""Interface local do Tool Intelligence Engine."""
import json
import sys

from .core.config import CoreError
from .engines import tie_catalog as catalog
from .engines import tie_evaluation as evaluation, tie_lab as lab
from .engines import tie_discovery as discovery, tie_workflow as workflow


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CoreError('chave JSON duplicada')
        result[key] = value
    return result


def payload():
    raw = sys.stdin.buffer.read(262145)
    if len(raw) > 262144:
        raise CoreError('entrada JSON excede 256 KiB')
    try:
        return json.loads(raw.decode(), object_pairs_hook=unique, parse_constant=invalid_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CoreError('JSON inválido ou acima da profundidade suportada') from exc


def invalid_constant(value):
    raise CoreError('constante JSON inválida')


def add_commands(commands):
    actions = commands.add_parser('tecnologia', help='inteligência tecnológica local').add_subparsers(dest='action', required=True)
    actions.add_parser('migrar')
    actions.add_parser('adaptadores')
    for action in ('importar', 'descobrir'):
        importer = actions.add_parser(action, help='lê página JSON do stdin; nunca consulta a fonte')
        importer.add_argument('projeto')
        importer.add_argument('origem', choices=catalog.SOURCES)
        importer.add_argument('canal')
    listing = actions.add_parser('listar')
    listing.add_argument('--consulta')
    listing.add_argument('--tipo', choices=catalog.KINDS)
    history = actions.add_parser('historico')
    for command in (listing, history):
        command.add_argument('projeto')
        command.add_argument('--apos', type=int, default=0)
        command.add_argument('--limite', type=int, default=50)
    history.add_argument('id')
    report = actions.add_parser('sinais')
    report.add_argument('projeto')
    report.add_argument('--apos', type=int, default=0)
    report.add_argument('--limite', type=int, default=50)
    sources = actions.add_parser('fontes')
    sources.add_argument('projeto')
    sources.add_argument('--apos', default='')
    sources.add_argument('--limite', type=int, default=50)
    monitor = actions.add_parser('monitor')
    monitor.add_argument('projeto')
    monitor.add_argument('origem', choices=catalog.SOURCES)
    monitor.add_argument('canal')
    monitor.add_argument('--intervalo', type=int, default=0)
    monitor.add_argument('--max-itens', type=int, default=100)
    monitor.add_argument('--pausar', action='store_true')
    score = actions.add_parser('avaliar')
    score.add_argument('projeto')
    score.add_argument('revisao', type=int)
    recommend = actions.add_parser('recomendar')
    recommend.add_argument('projeto')
    recommend.add_argument('avaliacao', type=int)
    recommend.add_argument('--alternativa', type=int, action='append', default=[])
    plan = actions.add_parser('planejar')
    plan.add_argument('projeto')
    plan.add_argument('receita', choices=('ordenacao',))
    plan.add_argument('--amostras', type=int, default=5)
    plan.add_argument('--itens', type=int, default=4096)
    plan.add_argument('--semente', type=int, default=42)
    for action in ('aprovar', 'ensaiar', 'ensaio', 'resolver-indeterminado'):
        job = actions.add_parser(action)
        job.add_argument('projeto')
        job.add_argument('id')
        if action == 'aprovar':
            job.add_argument('sha256')
    actions.add_parser('reconciliar')
    proposal = actions.add_parser('propor')
    proposal.add_argument('projeto')
    proposal.add_argument('revisao', type=int)
    proposal_status = actions.add_parser('proposta')
    proposal_status.add_argument('projeto')
    proposal_status.add_argument('id')
    advance = actions.add_parser('avancar')
    advance.add_argument('projeto')
    advance.add_argument('id')
    advance.add_argument('etapa', choices=workflow.STEPS[1:])
    context = actions.add_parser('contexto')
    context.add_argument('projeto')
    context.add_argument('consulta')
    handoff = actions.add_parser('encaminhar', help='enfileira somente metadados para agente local, sem aprovar')
    handoff.add_argument('projeto')
    handoff.add_argument('avaliacao', type=int)


def run(args, storage):
    if args.action == 'migrar':
        return catalog.migrate(storage)
    if args.action == 'adaptadores':
        return discovery.adapters()
    if args.action == 'descobrir':
        return discovery.discover(storage, args.projeto, args.origem, args.canal, payload())
    if args.action == 'importar':
        return catalog.ingest(storage, args.projeto, args.origem, args.canal, payload())
    if args.action == 'listar':
        return catalog.listing(storage, args.projeto, args.consulta, args.tipo, args.apos, args.limite)
    if args.action == 'monitor':
        return catalog.configure_source(storage, args.projeto, args.origem, args.canal, args.intervalo,
                                        args.max_itens, args.pausar)
    if args.action == 'fontes':
        return catalog.sources(storage, args.projeto, args.apos, args.limite)
    if args.action == 'sinais':
        return catalog.signals(storage, args.projeto, args.apos, args.limite)
    if args.action == 'avaliar':
        return evaluation.evaluate(storage, args.projeto, args.revisao, payload())
    if args.action == 'recomendar':
        return evaluation.recommend(storage, args.projeto, args.avaliacao, args.alternativa)
    if args.action == 'planejar':
        return lab.plan(storage, args.projeto, args.receita, args.amostras, args.itens, args.semente)
    if args.action == 'aprovar':
        return lab.approve(storage, args.projeto, args.id, args.sha256)
    if args.action == 'ensaiar':
        return lab.execute(storage, args.projeto, args.id)
    if args.action == 'ensaio':
        return lab.status(storage, args.projeto, args.id)
    if args.action == 'resolver-indeterminado':
        return lab.resolve_unknown(storage, args.projeto, args.id)
    if args.action == 'reconciliar':
        return lab.reconcile(storage)
    if args.action == 'propor':
        return workflow.propose(storage, args.projeto, args.revisao, payload())
    if args.action == 'proposta':
        return workflow.status(storage, args.projeto, args.id)
    if args.action == 'avancar':
        return workflow.advance(storage, args.projeto, args.id, args.etapa, payload())
    if args.action == 'contexto':
        return workflow.context(storage, args.projeto, args.consulta)
    if args.action == 'encaminhar':
        return workflow.handoff(storage, args.projeto, args.avaliacao)
    return catalog.history(storage, args.projeto, args.id, args.apos, args.limite)
