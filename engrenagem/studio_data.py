"""Contratos do Visual Workspace; nenhuma ação genérica ou executor HTTP."""
from uuid import UUID

from .core.config import CoreError
from .core.projects import Projects
from .core.modules import Modules
from .engines import engineering as eng, engineering_cycle as cycle, engineering_quality as quality
from .engines import tie_catalog as tie, tie_evaluation, tie_lab
from .engines.agents import AgentEngine
from .engines import agent_schema, knowledge_schema
from .engines.context import Context
from .engines.engineering_experience import explain
from .engines.knowledge_schema import schema_sql
from .engines.memory import Memory
from .engines.text_policy import checked


class Conflict(CoreError):
    pass


MODULES = dict(engenharia='eng_schema', conhecimento='conhecimento_schema', agentes='agentes_esquema', tie='tie_schema')
PROVIDERS = ['Hermes Agent', 'Codex', 'Claude Code']


def module_status(conn, name, marker):
    if schema_sql(conn, marker) is None:
        return 'ausente'
    try:
        dict(engenharia=eng.inspect, conhecimento=knowledge_schema.inspect, agentes=agent_schema.inspect,
             tie=tie.inspect)[name](conn)
        if name == 'agentes' and (schema_sql(conn, 'agentes_processos') != agent_schema.PROCESS_DDL or
                                  schema_sql(conn, 'agentes_recuperacao') != agent_schema.RECOVERY_DDL):
            return 'incompativel'
    except CoreError:
        return 'incompativel'
    return 'pronto'


def project_id(value):
    if not isinstance(value, str) or len(value) != 36 or str(UUID(value)) != value:
        raise CoreError('identificador de projeto inválido')
    return value


def projects(storage):
    return [{k: row[k] for k in ('id', 'nome', 'estado')} for row in Projects(storage).list()]


def save_diagram(storage, request):
    eng.shape(request, ('projeto', 'versao', 'sha256', 'diagrama'))
    project = project_id(request['projeto'])
    version = eng.integer(request['versao'], 1)
    diagram = eng.diagram(request['diagrama'])
    with eng.session(storage, project, write=True) as (conn, _):
        plan = eng.latest(conn, project, 'plano')
        if not plan or (plan['versao'], plan['sha256']) != (version, request['sha256']):
            raise Conflict('O plano mudou. Exporte o rascunho, recarregue e revise antes de salvar.')
        try:
            cycle.plan_current(conn, project)
        except CoreError as exc:
            raise Conflict('A base do plano mudou. Exporte o rascunho e reprojete antes de salvar.') from exc
        # Só a arquitetura muda; reaproveita as referências originais e não aprova a revisão nova.
        if plan['dados']['arquitetura'] == diagram:
            return plan
        return eng.append(conn, project, 'plano', 'atual', dict(plan['dados'], arquitetura=diagram), version)


def recommendation(storage, project, request):
    eng.shape(request, ('projeto', 'avaliacao'), ('alternativas',))
    entry = eng.integer(request['avaliacao'], 1)
    alternatives = [eng.integer(v, 1) for v in eng.sequence(request.get('alternativas', []), 10)]
    return tie_evaluation.recommend(storage, project, entry, alternatives)


def catalog(storage, project, request):
    eng.shape(request, ('projeto',), ('consulta', 'tipo', 'apos'))
    query = request.get('consulta')
    if query is not None:
        query = checked(query, 160, 'consulta')
    kind = request.get('tipo')
    if kind is not None and kind not in tie.KINDS:
        raise CoreError('tipo tecnológico inválido')
    rows = tie.listing(storage, project, query, kind, eng.integer(request.get('apos', 0)), 31)
    return dict(itens=rows[:30], proximo=rows[29]['ordem'] if len(rows) > 30 else None,
                fontes=tie.sources(storage, project, limit=15), sinais=tie.signals(storage, project, limit=15))


def engineering_view(storage, project, op):
    if op == 'ciclo':
        return cycle.state(storage, project)
    if op == 'aprender':
        return explain(storage, project, visual=True)
    with eng.session(storage, project) as (conn, _):
        plan = eng.latest(conn, project, 'plano')
        if op == 'arquitetura':
            imports = [eng.decode(row) for row in conn.execute('''SELECT * FROM eng_registros
                WHERE projeto=? AND tipo='importacao' ORDER BY rowid DESC LIMIT 10''', (project,))]
            return dict(plano=plan, importados=imports)
        if op == 'planejamento':
            return dict(ideia=eng.latest(conn, project, 'ideia'), requisitos=list(eng.current(conn, project, 'requisito').values()),
                        plano=plan, revisao=eng.latest(conn, project, 'revisao-plano'), classificacao=eng.latest(conn, project, 'classificacao'))
        if op == 'codigo':
            tree = eng.latest(conn, project, 'arvore')
            return dict(arvore=tree, fonte='snapshot_virtual')
        if op == 'qualidade':
            rows = conn.execute('''SELECT tipo, dados, id, hash, versao FROM eng_registros WHERE projeto=?
                AND tipo IN ('validacao-tarefa','evidencia','atestacao','relatorio-qualidade') ORDER BY rowid DESC LIMIT 30''', (project,))
            return [dict(eng.decode(row), tipo=row['tipo']) for row in rows]
    raise CoreError('visualização indisponível')


def dispatch(storage, op, request, writable, *, recovery=False):
    if op in ('salvar-diagrama', 'cancelar-tarefa') and not writable:
        raise PermissionError('A sessão é somente leitura. Use edição local explicitamente autorizada.')
    if op == 'reconciliar' and not recovery:
        raise PermissionError('A sessão não autoriza reconciliação neste banco.')
    if op == 'salvar-diagrama':
        return save_diagram(storage, request)
    if op == 'reconciliar':
        eng.shape(request, ('motor',))
        if request['motor'] == 'agentes':
            return AgentEngine(storage).reconcile()
        if request['motor'] == 'qualidade':
            return quality.reconcile(storage)
        if request['motor'] == 'tie':
            return tie_lab.reconcile(storage)
        raise CoreError('motor não suportado')
    if op in ('projetos', 'sessao', 'extensoes', 'atividade'):
        eng.shape(request, ())
        if op == 'projetos':
            return projects(storage)
        if op == 'sessao':
            with storage.transaction() as conn:
                states = {key: module_status(conn, key, table) for key, table in MODULES.items()}
            return dict(edicao=writable, recuperacao=recovery, modulos={k: v == 'pronto' for k, v in states.items()}, estado_modulos=states,
                        terminal='DISABLED', rede_externa=False,
                        provedores=[dict(nome=p, inferencia='BLOCKED', fila='DISABLED') for p in PROVIDERS])
        if op == 'extensoes':
            return Modules(storage).list()
        with storage.transaction() as conn:
            return [dict(r) for r in conn.execute('''SELECT sequencia,tipo,registrado_em FROM eventos
                ORDER BY sequencia DESC LIMIT 30''')]
    project = project_id(request.get('projeto'))
    if op in ('ciclo', 'arquitetura', 'planejamento', 'codigo', 'qualidade', 'aprender'):
        eng.shape(request, ('projeto',))
        return engineering_view(storage, project, op)
    if op == 'catalogo':
        return catalog(storage, project, request)
    if op == 'recomendacao':
        return recommendation(storage, project, request)
    if op == 'benchmark':
        eng.shape(request, ('projeto', 'id'))
        return tie_lab.status(storage, project, project_id(request['id']))
    if op in ('memoria', 'contexto'):
        eng.shape(request, ('projeto',), ('consulta', 'apos') if op == 'contexto' else ('consulta',))
        query = request.get('consulta')
        if op == 'contexto':
            if 'apos' in request and (query or not isinstance(request['apos'], str) or len(request['apos']) > 4096):
                raise CoreError('cursor de contexto inválido')
            return (Context(storage, project).search(checked(query,160,'consulta'), limit=12) if query else
                    Context(storage, project).map(limit=40, after=request.get('apos', '')))
        return Memory(storage, project).search(checked(query,160,'consulta'), limit=16) if query else {'resultados': []}
    if op == 'agentes':
        eng.shape(request, ('projeto',), ('apos',))
        engine = AgentEngine(storage)
        tasks = engine.tasks(project, after=eng.integer(request.get('apos', 0)), limit=31)
        return dict(agentes=engine.diagnose(project=project,limit=30), tarefas=tasks[:30],
                    proximo=tasks[29]['cursor'] if len(tasks) > 30 else None)
    if op == 'tarefa':
        eng.shape(request, ('projeto', 'id'))
        engine = AgentEngine(storage)
        task = project_id(request['id'])
        result = engine.inspect_task(project, task)
        result.pop('texto', None)
        return dict(tarefa=result, revisoes=engine.reviews(project, task, limit=20))
    if op == 'cancelar-tarefa':
        eng.shape(request, ('projeto', 'id'))
        return AgentEngine(storage).checkpoint(project, project_id(request['id']), 'cancelar', idempotent=True)
    raise CoreError('operação não disponível')


OPERATIONS = frozenset('salvar-diagrama reconciliar cancelar-tarefa projetos sessao extensoes atividade ciclo arquitetura planejamento codigo qualidade aprender catalogo recomendacao benchmark memoria contexto agentes tarefa'.split())
