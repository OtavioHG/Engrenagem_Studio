"""Experiência e contratos de extensão sem execução de integrações."""
from ..core.config import CoreError
from .engineering import append, diagram, dump, hash_of, integer, session, shape, latest
from .engineering_cycle import build_gate, state
from .text_policy import checked

MODES = ('amador', 'profissional')
ORIGINS = ('plugin', 'mcp', 'skill', 'ferramenta', 'agente', 'ide', 'documentacao', 'rea')
GUIDE = {
    'concepcao': ('Registre o problema e o resultado esperado.', 'ideia'),
    'especificacao': ('Defina requisitos verificáveis e pese o risco.', 'requisito / classificar'),
    'projecao': ('Planeje as tarefas e revise o plano pelo hash.', 'plano / revisar-plano'),
    'contextualizacao': ('Recupere referências locais pertinentes.', 'contextualizar'),
    'construcao': ('Revise o diff e aplique sobre a versão esperada.', 'patch / diff / revisar-patch / aplicar'),
    'verificacao': ('Confira cada critério na árvore atual. Sintaxe não prova comportamento.', 'verificar / atestar / validar'),
    'evolucao': ('Registre o próximo objetivo após verificar o plano.', 'evoluir'),
}


def mode(storage, project, value):
    shape(value, ('experiencia', 'aprendiz'))
    if value['experiencia'] not in MODES or type(value['aprendiz']) is not bool:
        raise CoreError('experiência ou opção educacional inválida')
    with session(storage, project, write=True) as (conn, _):
        return append(conn, project, 'modo', 'atual', dict(**value, altera_permissoes=False))


def explain(storage, project, *, visual=False):
    with session(storage, project) as (conn, _):
        chosen = latest(conn, project, 'modo')
        plan = latest(conn, project, 'plano')
        validation = latest(conn, project, 'arvore')
    prefs = chosen['dados'] if chosen else dict(experiencia='amador', aprendiz=False, altera_permissoes=False)
    stage = state(storage, project)
    pending = [dict(etapa=s['etapa'], orientacao=GUIDE[s['etapa']][0], comando=GUIDE[s['etapa']][1])
               for s in stage['etapas'] if s['estado'] == 'pendente']
    if prefs['experiencia'] == 'amador':
        pending = pending[:1]
    result = dict(modo=prefs, proximos_passos=pending, inferencia=False)
    if prefs['experiencia'] == 'profissional':
        result['etapas'] = stage['etapas']
    if prefs['aprendiz'] or visual:
        result['aprendizado'] = dict(decisoes=plan['dados']['decisoes'] if plan else [],
            conceitos=['Caminho crítico estima a cadeia mais longa sem considerar capacidade da equipe.',
                       'Hash vincula versões, mas não autentica pessoas.',
                       'Compilar encontra erros sintáticos; não substitui testes de comportamento.',
                       'Rollback cria outra versão da árvore, não altera o histórico nem o Git.'],
            arquivos=list(validation['dados']['arquivos']) if validation else [])
    return result


def import_record(storage, project, value):
    shape(value, ('origem', 'versao', 'referencia', 'diagrama'), ('observacao',))
    if value['origem'] not in ORIGINS or integer(value['versao']) != 1:
        raise CoreError('origem ou versão do contrato indisponível')
    data = dict(origem=value['origem'], versao=1, referencia=checked(value['referencia'], 256, 'proveniência'),
                diagrama=diagram(value['diagrama']), executado=False, autorizado=False, verificacao='declarada')
    if 'observacao' in value:
        data['observacao'] = checked(value['observacao'], 768, 'observação')
    key = hash_of(data)[:32]
    with session(storage, project, write=True) as (conn, _):
        return latest(conn, project, 'importacao', key) or append(conn, project, 'importacao', key, data, 0)


def handoff(storage, project, task):
    from .agents import AgentEngine

    with session(storage, project) as (conn, _):
        plan, _ = build_gate(conn, project)
        item = plan['dados']['tarefas'].get(task)
        if item is None:
            raise CoreError('tarefa fora do plano')
        meta = dump(dict(requisitos=len(item['requisitos']), dependencias=len(item['depende']), minutos=item['minutos']))
    result = AgentEngine(storage).enqueue(project, 'contagem', meta, attempts=1)
    return dict(tarefa={k: result[k] for k in ('id', 'agente', 'estado')}, externo=False, aprovado=False)
