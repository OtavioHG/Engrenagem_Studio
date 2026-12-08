"""CLI da extensão local de engenharia."""
import json
import sys

from .core.config import CoreError
from .engines import engineering as eng
from .engines import engineering_build as build, engineering_cycle as cycle
from .engines import engineering_quality as quality
from .engines import engineering_experience as experience

FORMATS = ('json', 'markdown', 'yaml', 'mermaid')


def payload():
    def unique(pairs):
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError('chaves duplicadas')
        return value

    def invalid(_):
        raise ValueError('constante inválida')

    data = sys.stdin.buffer.read(262145)
    if len(data) > 262144:
        raise CoreError('entrada excede 256 KiB')
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid)
    except (ValueError, RecursionError) as exc:
        raise CoreError('JSON inválido') from exc


def add_commands(commands):
    actions = commands.add_parser('engenharia', help='ciclo de engenharia e qualidade local').add_subparsers(dest='action', required=True)
    actions.add_parser('migrar')
    actions.add_parser('reconciliar')
    for name in ('ideia', 'requisito', 'plano'):
        command = actions.add_parser(name)
        command.add_argument('projeto')
        command.add_argument('versao', type=int, help='versão esperada, 0 para novo registro')
    actions.add_parser('classificar').add_argument('projeto')
    history = actions.add_parser('historico')
    history.add_argument('projeto')
    history.add_argument('tipo')
    history.add_argument('id')
    history.add_argument('--apos', type=int, default=0)
    export = actions.add_parser('exportar-plano')
    export.add_argument('projeto')
    export.add_argument('formato', choices=FORMATS)
    for name in ('estado', 'contextualizar', 'revisar-plano', 'patch', 'estrutura', 'diff',
                 'revisar-patch', 'aplicar', 'rollback', 'materializar'):
        command = actions.add_parser(name)
        command.add_argument('projeto')
        if name in ('diff', 'revisar-patch', 'aplicar'):
            command.add_argument('id')
        if name in ('revisar-plano', 'revisar-patch', 'rollback', 'materializar'):
            command.add_argument('sha256')
        if name.startswith('revisar-'):
            command.add_argument('decisao', choices=('aceito', 'rejeitado'))
        if name == 'estrutura':
            command.add_argument('tarefa')
            command.add_argument('receita', choices=('python', 'documentacao'))
    for name in ('verificar', 'atestar', 'validar', 'evoluir', 'relatorio-qualidade', 'ferramentas'):
        command = actions.add_parser(name)
        command.add_argument('projeto')
        if name in ('verificar', 'atestar', 'validar'):
            command.add_argument('tarefa')
        if name in ('verificar', 'atestar'):
            command.add_argument('requisito')
            command.add_argument('criterio')
        if name == 'ferramentas':
            command.add_argument('consulta')
            command.add_argument('--avaliacao', type=int)
    for name in ('modo', 'explicar', 'importar', 'encaminhar'):
        command = actions.add_parser(name)
        command.add_argument('projeto')
        if name == 'encaminhar':
            command.add_argument('tarefa')


def run(args, storage):
    if args.action == 'migrar':
        return eng.migrate(storage)
    if args.action == 'reconciliar':
        return quality.reconcile(storage)
    if args.action == 'historico':
        return eng.history(storage, args.projeto, args.tipo, args.id, args.apos)
    if args.action == 'exportar-plano':
        return eng.export_plan(storage, args.projeto, args.formato)
    if args.action == 'classificar':
        return eng.classify(storage, args.projeto, payload())
    simple = {'estado': cycle.state, 'diff': build.preview, 'aplicar': build.apply,
              'rollback': build.proposed_rollback, 'materializar': build.materialize,
              'revisar-plano': cycle.review_plan, 'revisar-patch': build.review, 'estrutura': build.scaffold}
    if args.action in simple:
        values = vars(args)
        return simple[args.action](storage, args.projeto, *(values[k] for k in ('id', 'sha256', 'decisao', 'tarefa', 'receita') if k in values))
    if args.action in ('contextualizar', 'patch'):
        return (cycle.contextualize if args.action == 'contextualizar' else build.propose)(storage, args.projeto, payload())
    if args.action in ('verificar', 'atestar'):
        query = (storage, args.projeto, args.tarefa, args.requisito, args.criterio)
        return quality.verify(*query) if args.action == 'verificar' else quality.attest(*query, payload())
    if args.action == 'validar':
        return quality.validate(storage, args.projeto, args.tarefa)
    if args.action in ('evoluir', 'relatorio-qualidade'):
        return (quality.evolve if args.action == 'evoluir' else quality.report)(storage, args.projeto, payload())
    if args.action == 'ferramentas':
        return quality.tools(storage, args.projeto, args.consulta, args.avaliacao)
    if args.action == 'explicar':
        return experience.explain(storage, args.projeto)
    if args.action == 'encaminhar':
        return experience.handoff(storage, args.projeto, args.tarefa)
    if args.action in ('modo', 'importar'):
        return (experience.mode if args.action == 'modo' else experience.import_record)(storage, args.projeto, payload())
    action = {'ideia': eng.idea, 'requisito': eng.requirement, 'plano': eng.plan}[args.action]
    return action(storage, args.projeto, args.versao, payload())
