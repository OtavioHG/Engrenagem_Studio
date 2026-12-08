"""Propostas versionadas de melhoria; nunca aplicam patches, instalações ou rollback."""
import json
from uuid import uuid4

from ..core.config import CoreError
from ..core.events import publish
from .text_policy import checked
from .tie_catalog import as_object, cursor, dump, reference, session, token
from .tie_evaluation import get, recommend

STEPS = ('descoberta', 'pesquisa', 'avaliacao', 'experimento', 'comparacao', 'recomendacao',
         'aprovacao', 'implementacao', 'validacao', 'rollback')


def propose(storage, project, revision, request):
    as_object(request, ('titulo', 'rollback'), ('titulo', 'rollback'))
    original = dict(titulo=checked(request['titulo'], 256, 'título'), revisao=cursor(revision),
                    plano_rollback=checked(request['rollback'], 1024, 'plano de rollback'))
    identifier = str(uuid4())
    with session(storage, project, write=True) as conn:
        if not conn.execute('SELECT 1 FROM tie_revisoes WHERE projeto=? AND ordem=?', (project, revision)).fetchone():
            raise CoreError('descoberta não pertence ao projeto')
        conn.execute('INSERT INTO tie_mudancas VALUES (?,?,0,?,?)', (identifier, project, dump(original), '[]'))
        publish(conn, 'tie.mudanca', identifier, {'projeto': project, 'etapa': STEPS[0]})
    return dict(id=identifier, etapa=STEPS[0], proposta=original, executou_mudanca=False)


def status(storage, project, identifier):
    with session(storage, project) as conn:
        row = conn.execute('SELECT * FROM tie_mudancas WHERE projeto=? AND id=?', (project, identifier)).fetchone()
        if row is None:
            raise CoreError('proposta não encontrada neste projeto')
        return dict(id=identifier, etapa=STEPS[row['etapa']], proposta=json.loads(row['original']),
                    historico=json.loads(row['historico']), executou_mudanca=False)


def advance(storage, project, identifier, target, evidence):
    recommendation = None
    if target == 'recomendacao':
        as_object(evidence, ('avaliacao',), ('avaliacao',))
        recommendation = recommend(storage, project, evidence['avaliacao'])
    with session(storage, project, write=True) as conn:
        row = conn.execute('SELECT * FROM tie_mudancas WHERE projeto=? AND id=?', (project, identifier)).fetchone()
        if row is None or row['etapa'] + 1 >= len(STEPS) or target != STEPS[row['etapa'] + 1]:
            raise CoreError('etapa fora da sequência, ou proposta inexistente')
        original, history = json.loads(row['original']), json.loads(row['historico'])
        if target in ('avaliacao', 'comparacao', 'recomendacao'):
            as_object(evidence, ('avaliacao', 'alternativa') if target == 'comparacao' else ('avaliacao',),
                      ('avaliacao', 'alternativa') if target == 'comparacao' else ('avaliacao',))
            score = get(conn, project, evidence['avaliacao'])
            if score['revisao'] != original['revisao'] or not score['cobertura']:
                raise CoreError('avaliação deve medir a revisão proposta')
            if target in ('comparacao', 'recomendacao') and history[1]['evidencia']['avaliacao'] != evidence['avaliacao']:
                raise CoreError('avaliação diferente da aprovada para esta trajetória')
            if target == 'comparacao':
                other = get(conn, project, evidence['alternativa'])
                if ((other['tecnologia'], other['versao']) == (score['tecnologia'], score['versao']) or
                        not other['cobertura'] or other['pesos'] != score['pesos']
                        or other['medidas'].keys() != score['medidas'].keys()):
                    raise CoreError('comparação exige alternativa com mesma política e cobertura')
            if recommendation is not None:
                evidence = dict(evidence, veredito=recommendation['veredito'])
        elif target == 'experimento':
            as_object(evidence, ('ensaio',), ('ensaio',))
            key = token(evidence['ensaio'], 'ensaio')
            score = get(conn, project, history[1]['evidencia']['avaliacao'])
            if key not in score.get('ensaios', {}):
                raise CoreError('experimento não confirmado para a avaliação selecionada')
        elif target == 'aprovacao':
            as_object(evidence, ('operador', 'decisao'), ('operador', 'decisao'))
            if evidence['decisao'] != 'aprovar' or history[-1]['evidencia']['veredito'] != 'recomendar':
                raise CoreError('aprovação exige recomendação positiva e decisão explícita')
            checked(evidence['operador'], 120, 'identificação declarada do operador')
        else:
            as_object(evidence, ('referencia', 'nota'), ('referencia', 'nota'))
            reference(evidence['referencia'])
            checked(evidence['nota'], 1024, 'evidência declarada')
        history.append({'etapa': target, 'evidencia': evidence})
        conn.execute('UPDATE tie_mudancas SET etapa=?,historico=? WHERE id=?', (row['etapa'] + 1, dump(history), identifier))
        publish(conn, 'tie.mudanca', identifier, {'projeto': project, 'etapa': target})
    return dict(id=identifier, etapa=target, proposta=original, historico=history, executou_mudanca=False)


def context(storage, project, query):
    from .agents import AgentEngine
    from .context import Context
    from .memory import Memory
    from .tie_catalog import listing, schema_sql

    technologies = listing(storage, project, query, limit=8)
    with session(storage, project) as conn:
        knowledge = schema_sql(conn, 'conhecimento_schema') is not None
        agents = schema_sql(conn, 'agentes_esquema') is not None
    result: dict[str, object] = dict(tecnologias=technologies, memorias=[], contexto=None, agentes={'estado': 'nao_configurado'},
                  despacho_permitido=False)
    if knowledge:
        notes = Memory(storage, project).search(query, state='confirmado', limit=4)['resultados']
        result.update(memorias=[{k: n[k] for k in ('id', 'versao', 'fonte')} for n in notes],
                      contexto=Context(storage, project).search(query, budget=512, limit=4))
    if agents:
        result['agentes'] = {'estado': 'informativo', 'registros': [{k: agent[k] for k in ('id', 'adaptador', 'disponivel')}
                            for agent in AgentEngine(storage).diagnose(project=project, limit=20)]}
    return result


def handoff(storage, project, entry):
    """Fila opcional e local; transfere apenas metadados numéricos e veredito."""
    from .agents import AgentEngine

    report = recommend(storage, project, entry)
    summary = dump({k: report[k] for k in ('ordem', 'revisao', 'veredito', 'cobertura', 'confianca', 'pontuacao')})
    task = AgentEngine(storage).enqueue(project, 'contagem', summary, attempts=1)
    return dict(tarefa={k: task[k] for k in ('id', 'estado', 'agente')}, enviado_externamente=False)
