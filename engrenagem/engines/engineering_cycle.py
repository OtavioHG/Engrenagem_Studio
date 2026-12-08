"""Encadeamento de versões e pontos de decisão do ciclo de engenharia."""
from ..core.config import CoreError
from .engineering import STAGES, append, current, latest, session, shape
from .knowledge_schema import schema_sql
from .text_policy import checked


def review_plan(storage, project, fingerprint, decision):
    with session(storage, project, write=True) as (conn, _):
        plan = plan_current(conn, project)
        if plan['sha256'] != fingerprint or decision not in ('aceito', 'rejeitado'):
            raise CoreError('revisão exige o SHA-256 do plano atual')
        return append(conn, project, 'revisao-plano', 'atual', dict(plano=fingerprint, decisao=decision))


def plan_current(conn, project):
    plan = latest(conn, project, 'plano')
    idea = latest(conn, project, 'ideia')
    classification = latest(conn, project, 'classificacao')
    if not all((plan, idea, classification)) or plan is None or idea is None or classification is None:
        raise CoreError('concepção, classificação e plano exigidos')
    reqs = {k: r['sha256'] for k, r in current(conn, project, 'requisito').items()}
    bindings = {k: h for t in plan['dados']['tarefas'].values() for k, h in t['requisitos'].items()}
    if (reqs != bindings or plan['dados']['classificacao'] != classification['sha256'] or
            plan['dados']['ideia'] != idea['sha256']):
        raise CoreError('plano desatualizado; reprojete e revise')
    return plan


def approved_plan(conn, project):
    plan = plan_current(conn, project)
    review = latest(conn, project, 'revisao-plano')
    if not review or review['dados'] != {'plano': plan['sha256'], 'decisao': 'aceito'}:
        raise CoreError('plano atual exige revisão humana favorável')
    return plan, review


def contextualize(storage, project, value):
    shape(value, ('consulta',))
    query = checked(value['consulta'], 160, 'consulta')
    from .context import Context
    from .memory import Memory

    with session(storage, project) as (conn, _):
        plan, review = approved_plan(conn, project)
        available = schema_sql(conn, 'conhecimento_schema') is not None
    notes, matches = [], None
    if available:
        notes = Memory(storage, project).search(query, state='confirmado', limit=4)['resultados']
        matches = Context(storage, project).search(query, limit=4, budget=512)
    with session(storage, project, write=True) as (conn, _):
        now_plan, now_review = approved_plan(conn, project)
        if (now_plan['sha256'], now_review['sha256']) != (plan['sha256'], review['sha256']):
            raise CoreError('plano ou revisão alterados durante a consulta')
        return append(conn, project, 'contextualizacao', 'atual', dict(plano=plan['sha256'], revisao=review['sha256'],
                      consulta=query, memoria=[{'id': n['id'], 'versao': n['versao']} for n in notes],
                      referencias_contexto=[{'caminho': r['caminho'], 'linha': r['linha']}
                                            for r in matches['trechos']] if matches is not None else [],
                      geracao=matches['geracao'] if matches is not None else None,
                      indice_disponivel=available, rede=False))


def build_gate(conn, project):
    plan, review = approved_plan(conn, project)
    context = latest(conn, project, 'contextualizacao')
    if (not context or context['dados']['plano'] != plan['sha256'] or context['dados']['revisao'] != review['sha256']):
        raise CoreError('contextualização vinculada à revisão atual é obrigatória')
    return plan, context


def state(storage, project):
    from .engineering_quality import aggregate
    from .engineering import hash_of

    with session(storage, project) as (conn, status):
        idea = latest(conn, project, 'ideia')
        requirements = current(conn, project, 'requisito')
        classification = latest(conn, project, 'classificacao')
        records = {k: latest(conn, project, k) for k in ('arvore', 'evolucao')}
        refs = [idea, None, None, None, None, None, None]
        states = [bool(idea), bool(requirements and idea and classification), False, False, False, False, False]
        try:
            plan, review = approved_plan(conn, project)
            states[2], refs[2] = True, review
            _, context = build_gate(conn, project)
            states[3], refs[3] = True, context
            tree, evolution = (records[k] for k in ('arvore', 'evolucao'))
            if tree and tree['dados']['plano'] == plan['sha256'] and tree['dados']['contexto'] == context['sha256']:
                states[4], refs[4] = set(tree['dados']['tarefas']) == plan['dados']['tarefas'].keys(), tree
                validation = aggregate(conn, project) if states[4] else None
                if validation:
                    validation_hash = hash_of(validation)
                    states[5], refs[5] = True, {'sha256': validation_hash}
                    if evolution and evolution['dados']['validacao'] == validation_hash:
                        states[6], refs[6] = True, evolution
        except CoreError:
            pass  # Revisão ou contextualização ainda pendente ou desatualizada.
    return {'projeto': project, 'estado_projeto': status, 'etapas': [dict(etapa=name,
            estado='concluida' if states[i] else 'pendente', depende=[STAGES[i - 1]] if i else [],
            evidencia=refs[i]['sha256'] if refs[i] else None) for i, name in enumerate(STAGES)]}
