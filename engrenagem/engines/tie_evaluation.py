"""Avaliação explícita e recomendações reprodutíveis sem preenchimento de lacunas."""
import json

from ..core.config import CoreError
from ..core.events import publish
from .text_policy import checked
from .tie_catalog import as_object, cursor, dump, reference, session, token

WEIGHTS = dict(adequacao=20, desempenho=15, seguranca=15, confiabilidade=10, eficiencia=10,
               compatibilidade=10, manutenibilidade=10, custo=5, documentacao=5)


def evaluate(storage, project, revision, request):
    as_object(request, ('pesos', 'medidas', 'contexto'), ('medidas', 'contexto'))
    weights = {**dict.fromkeys(WEIGHTS, 0), **as_object(request.get('pesos', WEIGHTS), WEIGHTS)}
    if any(type(x) is not int or not 0 <= x <= 100 for x in weights.values()) or sum(weights.values()) != 100:
        raise CoreError('pesos devem ser inteiros não negativos somando 100')
    measured = as_object(request['medidas'], WEIGHTS)
    local_jobs = set()
    for criterion, item in measured.items():
        as_object(item, ('nota', 'confianca', 'evidencias', 'justificativa'), ('nota', 'confianca', 'evidencias', 'justificativa'))
        if weights[criterion] == 0 or any(type(item[k]) is not int or not 0 <= item[k] <= 100
                                          for k in ('nota', 'confianca')):
            raise CoreError('medida inválida ou critério sem peso')
        refs = item['evidencias']
        if type(refs) is not list or not 1 <= len(refs) <= 8:
            raise CoreError('critério medido exige evidência')
        for ref in refs:
            if isinstance(ref, str) and ref.startswith('ensaio:'):
                local_jobs.add(token(ref[7:], 'ensaio'))
            else:
                reference(ref)
        checked(item['justificativa'], 512, 'justificativa')
    context = as_object(request['contexto'], ('usar', 'evitar', 'impacto', 'riscos'), ('usar', 'evitar', 'impacto', 'riscos'))
    for field in ('usar', 'evitar', 'impacto'):
        checked(context[field], 512, field)
    if type(context['riscos']) is not list or len(context['riscos']) > 10:
        raise CoreError('riscos inválidos')
    for risk in context['riscos']:
        checked(risk, 256, 'risco')
    coverage = sum(weights[k] for k in measured)
    def weighted(field):
        return round(sum(weights[k] * v[field] for k, v in measured.items()) / coverage, 2) if coverage else None
    result = dict(politica=1, pesos=weights, medidas=measured, contexto=context, cobertura=coverage,
                  pontuacao=weighted('nota'), confianca=weighted('confianca'),
                  nao_avaliados=[k for k in WEIGHTS if weights[k] and k not in measured], revisao=revision)
    with session(storage, project, write=True) as conn:
        row = conn.execute('SELECT id FROM tie_revisoes WHERE projeto=? AND ordem=?', (project, cursor(revision))).fetchone()
        if not row:
            raise CoreError('revisão não encontrada neste projeto')
        local = {}
        for job in sorted(local_jobs):
            run = conn.execute("SELECT resultado FROM tie_ensaios WHERE projeto=? AND id=? AND estado='concluido'",
                               (project, job)).fetchone()
            if run is None:
                raise CoreError('evidência de ensaio não confirmada neste projeto')
            local[job] = {'recibo': json.loads(run['resultado'])['recibo'], 'escopo': 'fixture_sintetica'}
        result['ensaios'] = local
        entry = conn.execute('INSERT INTO tie_avaliacoes(projeto,revisao,dados) VALUES (?,?,?) RETURNING ordem',
                             (project, revision, dump(result))).fetchone()[0]
        publish(conn, 'tie.avaliado', row['id'], {'projeto': project, 'avaliacao': entry})
    return dict(result, ordem=entry)


def get(conn, project, entry):
    row = conn.execute('''SELECT a.dados,r.nome,r.versao,r.id FROM tie_avaliacoes a
        JOIN tie_revisoes r ON r.ordem=a.revisao AND a.projeto=r.projeto WHERE a.projeto=? AND a.ordem=?''',
                       (project, cursor(entry))).fetchone()
    if not row:
        raise CoreError('avaliação não encontrada neste projeto')
    return dict(json.loads(row['dados']), ordem=entry, nome=row['nome'], versao=row['versao'], tecnologia=row['id'])


def recommend(storage, project, entry, alternatives=()):
    if len(alternatives) > 10 or entry in alternatives:
        raise CoreError('alternativas inválidas')
    with session(storage, project) as conn:
        item = get(conn, project, entry)
        choices = [get(conn, project, number) for number in dict.fromkeys(alternatives)]
    weak = [k for k, v in item['medidas'].items() if k in ('seguranca', 'compatibilidade')
            and v['nota'] < 40 and v['confianca'] >= 70]
    score, confidence, coverage = item['pontuacao'], item['confianca'], item['cobertura']
    if weak:
        verdict, reason = 'nao_recomendar', 'critério crítico baixo: ' + ', '.join(weak)
    elif confidence is None or confidence < 70 or coverage < 70:
        verdict, reason = 'inconclusivo', 'cobertura ou confiança insuficiente'
    elif score >= 75:
        verdict, reason = 'recomendar', 'nota atingiu limiar e evidência mínima'
    elif score < 50:
        verdict, reason = 'nao_recomendar', 'nota abaixo do limiar de adequação'
    else:
        verdict, reason = 'inconclusivo', 'nota intermediária'
    return dict(item, veredito=verdict, motivo=reason, alternativas=[{
        **{k: alt[k] for k in ('ordem', 'nome', 'versao', 'pontuacao', 'cobertura', 'confianca')},
        'comparavel': (alt['pesos'] == item['pesos'] and alt['medidas'].keys() == item['medidas'].keys())}
        for alt in choices], altera_projeto=False)
