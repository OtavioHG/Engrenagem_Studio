"""Especificações, classificação e planejamento transacionais da Fase 05."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re

from ..core.config import CoreError
from ..core.events import publish
from .context_files import ALLOWED, denied
from .knowledge_schema import schema_sql
from .text_policy import checked

DDL = {
    'eng_schema': 'CREATE TABLE eng_schema (versao INTEGER PRIMARY KEY CHECK(versao=1))',
    'eng_registros': '''CREATE TABLE eng_registros (
        projeto TEXT NOT NULL REFERENCES projetos(id), tipo TEXT NOT NULL, id TEXT NOT NULL,
        versao INTEGER NOT NULL, dados TEXT NOT NULL, hash TEXT NOT NULL,
        PRIMARY KEY(projeto,tipo,id,versao)
    )''',
}
WEIGHTS = dict(risco=25, complexidade=20, escopo=15, integracoes=15, incerteza=15, recursos=10)
LEVELS = ('D', 'C', 'B', 'A', 'S')
RISK = ('baixo', 'medio', 'alto', 'critico')
STAGES = ('concepcao', 'especificacao', 'projecao', 'contextualizacao', 'construcao', 'verificacao', 'evolucao')


def dump(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def hash_of(value):
    return sha256(dump(value).encode()).hexdigest()


def shape(value, required, optional=()):
    if type(value) is not dict or set(required) - value.keys() or value.keys() - set(required) - set(optional):
        raise CoreError('campos obrigatórios ausentes ou desconhecidos')
    return value


def integer(value, minimum=0, maximum=2**31 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise CoreError('inteiro fora dos limites')
    return value


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}', value):
        raise CoreError('identificador local inválido')
    return value


def sequence(values, cap=40):
    if type(values) is not list or len(values) > cap:
        raise CoreError('lista inválida ou acima da cota')
    return values


def ids(values, cap=40):
    items = [ident(v) for v in sequence(values, cap)]
    if len(set(items)) != len(items):
        raise CoreError('lista contém identificador duplicado')
    return items


def path_of(value):
    if (not isinstance(value, str) or len(value) > 240 or not re.fullmatch(r'[A-Za-z0-9_./-]+', value)
            or any(not part or denied(part) for part in value.split('/')) or len(value.split('/')) > 12
            or PurePosixPath(value).suffix.lower() not in ALLOWED):
        raise CoreError('caminho lógico fora da política de arquivos de engenharia')
    return value


def inspect(conn):
    if any(schema_sql(conn, name) != sql for name, sql in DDL.items()):
        raise CoreError('esquema de engenharia ausente ou incompatível; use engenharia migrar')
    if [row[0] for row in conn.execute('SELECT versao FROM eng_schema LIMIT 2')] != [1]:
        raise CoreError('versão do esquema de engenharia inválida')


def migrate(storage):
    with storage.transaction(write=True) as conn:
        if schema_sql(conn, 'eng_schema') is None:
            for sql in DDL.values():
                conn.execute(sql)
            conn.execute('INSERT INTO eng_schema VALUES (1)')
            publish(conn, 'engenharia.migrada', 'engenharia', {'versao': 1})
        inspect(conn)
    return {'versao': 1}


@contextmanager
def session(storage, project, *, write=False, recovery=False):
    with storage.transaction(write=write, recover_hot=recovery) as conn:
        inspect(conn)
        row = conn.execute('SELECT estado FROM projetos WHERE id=?', (project,)).fetchone()
        if row is None or (write and not recovery and row[0] != 'ativo'):
            raise CoreError('projeto inexistente ou arquivado para esta operação')
        yield conn, row[0]


def decode(row):
    return dict(id=row['id'], versao=row['versao'], dados=json.loads(row['dados']), sha256=row['hash'])


def latest(conn, project, kind, key='atual'):
    row = conn.execute('SELECT * FROM eng_registros WHERE projeto=? AND tipo=? AND id=? ORDER BY versao DESC LIMIT 1',
                       (project, kind, key)).fetchone()
    return decode(row) if row is not None else None


def current(conn, project, kind, cap=120):
    rows = conn.execute('''SELECT r.* FROM eng_registros r WHERE r.projeto=? AND r.tipo=? AND NOT EXISTS (
        SELECT 1 FROM eng_registros n WHERE n.projeto=r.projeto AND n.tipo=r.tipo AND n.id=r.id AND n.versao>r.versao)
        ORDER BY r.id LIMIT ?''', (project, kind, cap + 1)).fetchall()
    if len(rows) > cap:
        raise CoreError('limite de registros do projeto excedido')
    return {row['id']: decode(row) for row in rows}


def append(conn, project, kind, key, data, expected=None):
    prior = latest(conn, project, kind, key)
    version = prior['versao'] if prior else 0
    if expected is not None and version != integer(expected):
        raise CoreError('versão desatualizada; consulte o histórico')
    fingerprint = hash_of(dict(projeto=project, tipo=kind, id=key, versao=version + 1, dados=data))
    conn.execute('INSERT INTO eng_registros VALUES (?,?,?,?,?,?)', (project, kind, key, version + 1, dump(data), fingerprint))
    publish(conn, 'engenharia.' + kind, key, dict(projeto=project, versao=version + 1, sha256=fingerprint))
    return dict(id=key, versao=version + 1, dados=data, sha256=fingerprint)


def history(storage, project, kind, key, after=0):
    with session(storage, project) as (conn, _):
        return [decode(row) for row in conn.execute('''SELECT * FROM eng_registros
            WHERE projeto=? AND tipo=? AND id=? AND versao>? ORDER BY versao LIMIT 50''', (project, kind, key, integer(after)))]


def graph(items):
    """Topologia, revisão de dependências e caminho mais longo (empates estáveis)."""
    visited, visiting, order, best = set(), set(), [], {}

    def visit(key):
        if key not in items:
            raise CoreError('dependência inexistente no projeto')
        if key in visiting:
            raise CoreError('atividade ou requisito com ciclo')
        if key not in visited:
            visiting.add(key)
            deps = [visit(name) for name in items[key].get('depende', [])]
            minutes, path = max(deps, default=(0, ()))
            best[key] = (minutes + items[key].get('minutos', 0), (*path, key))
            visiting.remove(key)
            visited.add(key)
            order.append(key)
        return best[key]

    duration, route = max((visit(key) for key in sorted(items)), default=(0, ()))
    return order, duration, list(route)


def idea(storage, project, expected, value):
    shape(value, ('titulo', 'problema', 'objetivo'), ('restricoes',))
    data: dict[str, object] = {k: checked(value[k], 768, k) for k in ('titulo', 'problema', 'objetivo')}
    data['restricoes'] = [checked(v, 320, 'restrição') for v in sequence(value.get('restricoes', []), 16)]
    with session(storage, project, write=True) as (conn, _):
        return append(conn, project, 'ideia', 'atual', data, expected)


def requirement(storage, project, expected, value):
    shape(value, ('id', 'tipo', 'titulo', 'criterios', 'risco'), ('historia', 'restricoes', 'depende', 'implementacao'))
    key = ident(value['id'])
    if value['tipo'] not in ('funcional', 'nao-funcional') or value['risco'] not in RISK:
        raise CoreError('tipo ou risco de requisito inválido')
    criteria = []
    for check in sequence(value['criterios'], 16):
        shape(check, ('id', 'descricao', 'verificacao'), ('arquivo',))
        method = check['verificacao']
        if method not in ('python-sintaxe', 'json-estrutura', 'utf8', 'manual') or ('arquivo' in check) != (method != 'manual'):
            raise CoreError('critério exige método reconhecido e, quando aplicável, arquivo lógico')
        criteria.append(dict(id=ident(check['id']), descricao=checked(check['descricao'], 512, 'critério'),
                             verificacao=method, **({'arquivo': path_of(check['arquivo'])} if method != 'manual' else {})))
    if not ids([check['id'] for check in criteria], 16):
        raise CoreError('requisito exige critérios de aceitação')
    data: dict[str, object] = dict(tipo=value['tipo'], titulo=checked(value['titulo'], 240, 'título'), criterios=criteria, risco=value['risco'],
                depende=ids(value.get('depende', [])), implementacao=[path_of(v) for v in sequence(value.get('implementacao', []))],
                restricoes=[checked(v, 320, 'restrição') for v in sequence(value.get('restricoes', []), 16)])
    if 'historia' in value:
        story = shape(value['historia'], ('como', 'quero', 'para'))
        data['historia'] = {k: checked(v, 320, 'história de usuário') for k, v in story.items()}
    with session(storage, project, write=True) as (conn, _):
        requirements = current(conn, project, 'requisito')
        if len(requirements) == 120 and key not in requirements:
            raise CoreError('limite de requisitos excedido')
        graph({**{k: row['dados'] for k, row in requirements.items()}, key: data})
        return append(conn, project, 'requisito', key, data, expected)


def classify(storage, project, value):
    shape(value, ('fatores',), ('pesos', 'limiares'))
    factors = shape(value['fatores'], WEIGHTS)
    weights = shape(value.get('pesos', WEIGHTS), WEIGHTS)
    score = sum(integer(factors[k], 0, 100) * integer(weights[k], 0, 100) for k in WEIGHTS)
    thresholds = sequence(value.get('limiares', [20, 40, 60, 80]), 4)
    if (sum(weights.values()) != 100 or len(thresholds) != 4 or
            sorted({integer(x, 1, 100) for x in thresholds}) != thresholds):
        raise CoreError('pesos devem somar 100 e limiares devem ser crescentes')
    tier = sum(score >= x * 100 for x in thresholds)
    advice = dict(autonomia='humana' if tier >= 2 else 'assistida',
                  revisao_arquitetural=tier >= 2, revisao_independente=tier >= 3,
                  controles=['testes_locais', 'revisao_humana'] + (['integracao', 'seguranca', 'recursos'] if tier >= 2 else []))
    with session(storage, project, write=True) as (conn, _):
        return append(conn, project, 'classificacao', 'atual', dict(nivel=LEVELS[tier], pontuacao=score / 100,
                      fatores=factors, pesos=weights, limiares=thresholds, orientacao=advice, altera_permissoes=False))


def diagram(value):
    shape(value, ('nos', 'arestas'))
    nodes = [shape(n, ('id', 'rotulo'), ('x', 'y')) for n in sequence(value['nos'], 100)]
    known = set(ids([n['id'] for n in nodes], 100))
    normalized = [dict(id=n['id'], rotulo=checked(n['rotulo'], 160, 'nó'), x=integer(n.get('x', 0), 0, 10000),
                       y=integer(n.get('y', 0), 0, 10000)) for n in nodes]
    edges = []
    for edge in sequence(value['arestas'], 200):
        shape(edge, ('de', 'para'))
        a, b = ident(edge['de']), ident(edge['para'])
        if a not in known or b not in known:
            raise CoreError('aresta aponta para nó inexistente')
        edges.append(dict(de=a, para=b))
    return dict(nos=normalized, arestas=edges)


def plan(storage, project, expected, value):
    shape(value, ('tarefas',), ('arquitetura', 'decisoes'))
    tasks = {}
    with session(storage, project, write=True) as (conn, _):
        reqs = current(conn, project, 'requisito')
        classification = latest(conn, project, 'classificacao')
        inspiration = latest(conn, project, 'ideia')
        for entry in sequence(value['tarefas'], 100):
            shape(entry, ('id', 'titulo', 'minutos', 'requisitos'), ('depende',))
            key = ident(entry['id'])
            links = ids(entry['requisitos'])
            if key in tasks or not links or set(links) - reqs.keys():
                raise CoreError('tarefa duplicada ou sem requisitos válidos')
            tasks[key] = dict(titulo=checked(entry['titulo'], 240, 'título'), minutos=integer(entry['minutos'], 1, 100000),
                              requisitos={k: reqs[k]['sha256'] for k in links}, depende=ids(entry.get('depende', [])))
        if not tasks:
            raise CoreError('plano sem tarefas')
        order, duration, critical = graph(tasks)
        if {key for task in tasks.values() for key in task['requisitos']} != reqs.keys():
            raise CoreError('plano deve rastrear cada requisito atual')
        flow = dict(nos=[dict(id=k, rotulo=tasks[k]['titulo'], x=0, y=i * 80) for i, k in enumerate(order)],
                    arestas=[dict(de=d, para=k) for k in order for d in tasks[k]['depende']])
        architecture = diagram(value['arquitetura']) if 'arquitetura' in value else dict(nos=[], arestas=[])
        decisions = []
        for decision in sequence(value.get('decisoes', []), 20):
            shape(decision, ('titulo', 'contexto', 'decisao', 'consequencias'))
            decisions.append({k: checked(v, 600, k) for k, v in decision.items()})
        return append(conn, project, 'plano', 'atual', dict(tarefas=tasks, ordem=order, duracao_min=duration,
                      caminho_critico=critical, fluxo=flow, arquitetura=architecture, decisoes=decisions,
                      classificacao=classification['sha256'] if classification else None,
                      ideia=inspiration['sha256'] if inspiration else None), expected)


def export_plan(storage, project, format_name):
    with session(storage, project) as (conn, _):
        record = latest(conn, project, 'plano')
    if record is None:
        raise CoreError('sem plano')
    if format_name == 'json':
        return record
    if format_name == 'yaml':
        return dump(record) + '\n'  # JSON é subconjunto de YAML 1.2.
    data = record['dados']
    lines = ['flowchart TD']
    for node in data['fluxo']['nos']:
        label = re.sub(r'[^\w .,:-]', ' ', node['rotulo'], flags=re.UNICODE)
        lines.append(f'  n{node["id"]}["{label}"]')
    lines += [f'  n{e["de"]} --> n{e["para"]}' for e in data['fluxo']['arestas']]
    text = '\n'.join(lines) + '\n'
    if format_name == 'mermaid':
        return text
    return '# Plano\n\nDuração estimada: ' + str(data['duracao_min']) + ' min.\n\n```mermaid\n' + text + '```\n'
