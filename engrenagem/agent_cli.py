"""CLI local e supervisionada do motor de agentes."""
from .engines.agent_adapters import ADAPTERS
from .engines.agent_schema import migrate
from .engines.agents import AgentEngine, LEVELS, MODES
from .engines.connector_gate import manifest
from .engines.provider_contracts import prepare
from .knowledge_cli import read_text


def add_commands(commands):
    agent = commands.add_parser('agentes', help='registra agentes e supervisiona tarefas locais')
    actions = agent.add_subparsers(dest='action', required=True)
    actions.add_parser('migrar')
    actions.add_parser('reconciliar', help='reconcilia saídas locais sem iniciar workers')
    preview = actions.add_parser('plano-provedor', help='mostra dados de teste; não invoca provedores')
    preview.add_argument('provedor', choices=('hermes', 'codex', 'claude-code', 'openai-api', 'modelo-local'))
    preview.add_argument('--modelo')
    preview.add_argument('--tokens-saida', type=int, default=16)
    preview.add_argument('--tokens-entrada-limite', type=int)
    preview.add_argument('--tarifa-entrada-microusd-por-milhao', type=int)
    preview.add_argument('--tarifa-saida-microusd-por-milhao', type=int)
    preview.add_argument('--teto-microusd', type=int)
    live = actions.add_parser('plano-conector', help='renderiza contrato do laboratório sem executar CLIs')
    live.add_argument('provedor', choices=('hermes', 'codex', 'claude-code'))
    live.add_argument('--profundidade', type=int, default=0)
    live.add_argument('--concorrencia', type=int, default=1)
    live.add_argument('--tokens', type=int, default=0)
    live.add_argument('--teto-microusd', type=int, default=0)
    register = actions.add_parser('registrar')
    register.add_argument('id')
    register.add_argument('adaptador', choices=sorted(ADAPTERS))
    register.add_argument('especialidades', nargs='+')
    register.add_argument('--provedor')
    register.add_argument('--modelo')
    register.add_argument('--custo-estimado-microusd', type=int)
    listing = actions.add_parser('listar')
    listing.add_argument('--projeto')
    listing.add_argument('--apos', default='')
    listing.add_argument('--limite', type=int, default=100)
    diagnosis = actions.add_parser('diagnosticar')
    diagnosis.add_argument('id')
    diagnosis.add_argument('--projeto')
    for action in ('habilitar', 'desabilitar'):
        actions.add_parser(action).add_argument('id')
    policy = actions.add_parser('politica')
    policy.add_argument('projeto')
    policy.add_argument('nivel', choices=LEVELS)
    policy.add_argument('modo', choices=MODES)
    enqueue = actions.add_parser('enfileirar', help='lê texto UTF-8 do stdin; não executa comandos')
    enqueue.add_argument('projeto')
    enqueue.add_argument('tipo')
    enqueue.add_argument('--depende', action='append', default=[])
    enqueue.add_argument('--prazo-ms', type=int, default=2000)
    enqueue.add_argument('--tentativas', type=int, default=2)
    enqueue.add_argument('--especialidade')
    enqueue.add_argument('--complexidade', type=int, default=1)
    for action in ('aprovar', 'cancelar', 'inspecionar'):
        checkpoint = actions.add_parser(action)
        checkpoint.add_argument('projeto')
        checkpoint.add_argument('id')
    for action in ('revisar', 'revisoes'):
        review = actions.add_parser(action)
        review.add_argument('projeto')
        review.add_argument('id')
        if action == 'revisar':
            review.add_argument('revisor')
            review.add_argument('veredito', choices=('aceito', 'rejeitado'))
        else:
            review.add_argument('--apos', type=int, default=0)
            review.add_argument('--limite', type=int, default=50)
    tasks = actions.add_parser('tarefas')
    tasks.add_argument('projeto')
    tasks.add_argument('--apos', type=int, default=0)
    tasks.add_argument('--limite', type=int, default=50)
    execute = actions.add_parser('executar')
    execute.add_argument('projeto')
    execute.add_argument('--paralelo', type=int, default=1)
    context = actions.add_parser('contexto', help='prévia local, não envia nem executa texto')
    context.add_argument('projeto')
    context.add_argument('consulta')
    context.add_argument('--tokens', type=int, default=1024)


def run(args, storage):
    task = args.action
    if task == 'migrar':
        return migrate(storage)
    if task == 'plano-conector':
        return manifest(args.provedor, depth=args.profundidade, concurrency=args.concorrencia,
                        tokens=args.tokens, microusd=args.teto_microusd)
    if task == 'plano-provedor':
        budget = dict(entrada=args.tokens_entrada_limite, tarifa_entrada=args.tarifa_entrada_microusd_por_milhao,
                      tarifa_saida=args.tarifa_saida_microusd_por_milhao, teto=args.teto_microusd)
        return prepare(args.provedor, args.modelo, args.tokens_saida,
                       budget=budget if any(x is not None for x in budget.values()) else None)
    engine = AgentEngine(storage)
    if task == 'reconciliar':
        return engine.reconcile()
    if task == 'registrar':
        return engine.register(args.id, args.adaptador, args.especialidades, provider=args.provedor,
                               model=args.modelo, cost=args.custo_estimado_microusd)
    if task in ('listar', 'diagnosticar'):
        return engine.diagnose(getattr(args, 'id', None), project=args.projeto,
                               after=getattr(args, 'apos', ''), limit=getattr(args, 'limite', 100))
    if task in ('habilitar', 'desabilitar'):
        return engine.enable(args.id, task == 'habilitar')
    if task == 'politica':
        return engine.policy(args.projeto, args.nivel, args.modo)
    if task == 'enfileirar':
        return engine.enqueue(args.projeto, args.tipo, read_text(8192), deps=args.depende, timeout=args.prazo_ms,
                              attempts=args.tentativas, specialty=args.especialidade, complexity=args.complexidade)
    if task == 'tarefas':
        return engine.tasks(args.projeto, args.apos, args.limite)
    if task in ('aprovar', 'cancelar'):
        return engine.checkpoint(args.projeto, args.id, task)
    if task == 'revisar':
        return engine.review(args.projeto, args.id, args.revisor, args.veredito, read_text(2048))
    if task == 'revisoes':
        return engine.reviews(args.projeto, args.id, args.apos, args.limite)
    if task == 'inspecionar':
        return engine.inspect_task(args.projeto, args.id)
    if task == 'contexto':
        return engine.prepare_context(args.projeto, args.consulta, args.tokens)
    return engine.execute(args.projeto, args.paralelo)
