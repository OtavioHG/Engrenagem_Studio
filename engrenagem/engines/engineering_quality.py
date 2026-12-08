"""Verificadores de dados, evidência durável e validação vinculada ao snapshot."""
from hashlib import sha256
import json
import os
import platform
import re
import sqlite3
import stat
from uuid import UUID, uuid4

from ..core.config import CoreError
from . import tie_catalog, tie_evaluation
from .engineering import append, dump, hash_of, ident, inspect, latest, session, shape
from .engineering_build import current_tree, tree
from .engineering_cycle import build_gate
from .knowledge_schema import schema_sql
from .recovery_journal import Journal
from .text_policy import checked

LIMIT = 16384
ADAPTERS = {
    'python-sintaxe': ('python', 'analise-estatica', 'compile sem execução'),
    'json-estrutura': ('json', 'contrato', 'json.loads e verificação de objeto ou lista'),
    'utf8': ('texto', 'contrato', 'UTF-8 estrito'),
}
CATEGORIES = ('unitario', 'integracao', 'regressao', 'contrato', 'interface', 'analise-estatica', 'formatacao',
              'cobertura', 'benchmark', 'dependencias', 'seguranca', 'revisao')
BIND_KEYS = ('projeto', 'plano', 'arvore', 'tarefa', 'requisito', 'criterio')
SCOPE = 'verifica somente o contrato selecionado; não executa o programa nem mede cobertura'


def inputs(conn, project, task, req=None, criterion=None):
    plan, snapshot = current_tree(conn, project)
    data = snapshot['dados']
    tasks = plan['dados']['tarefas']
    if task not in tasks or task not in data['tarefas']:
        raise CoreError('tarefa sem construção na árvore do plano atual')
    requirements = {key: latest(conn, project, 'requisito', key) for key in tasks[task]['requisitos']}
    if req is None:
        return plan, snapshot, requirements
    requirement = requirements.get(req)
    if requirement is not None:
        for item in requirement['dados']['criterios']:
            if item['id'] == criterion:
                return plan, snapshot, item
    raise CoreError('critério fora da tarefa atual')


def binding(project, plan, snapshot, task, req, criterion):
    return dict(projeto=project, plano=plan['sha256'], arvore=snapshot['sha256'], tarefa=task, requisito=req, criterio=criterion)


def strict_json(text):
    def object_pairs(items):
        value = dict(items)
        if len(value) != len(items):
            raise ValueError('chaves repetidas')
        return value

    def invalid(_):
        raise ValueError('constante inválida')

    return json.loads(text, object_pairs_hook=object_pairs, parse_constant=invalid)


def measure(item, files):
    method = item['verificacao']
    if method not in ADAPTERS:
        raise CoreError('critério manual exige atestação humana')
    language, category, command = ADAPTERS[method]
    name = item['arquivo']
    text = files.get(name)
    result, error = 'passou', None
    if text is None:
        result, error = 'falhou', 'arquivo_ausente'
    else:
        try:
            if method == 'python-sintaxe':
                compile(text, '<snapshot>', 'exec', dont_inherit=True)
            elif method == 'json-estrutura':
                if type(strict_json(text)) not in (dict, list):
                    raise ValueError('raiz não estruturada')
            else:
                text.encode('utf-8', 'strict')
        except (ValueError, SyntaxError, RecursionError, OverflowError) as exc:
            result, error = 'falhou', type(exc).__name__
    return dict(origem='observada_local', metodo=method, linguagem=language, categoria=category, comando=command,
                ambiente=dict(sistema=platform.system(), arquitetura=platform.machine(), python=platform.python_version(),
                              sqlite=sqlite3.sqlite_version), resultado=result, falha=error,
                artefato=dict(arquivo=name, sha256=sha256(text.encode()).hexdigest() if text is not None else None),
                limitacao=SCOPE)


def fingerprint(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[0-9a-f]{64}', value))


def observation_valid(data):
    if (type(data) is not dict or data.keys() != set(BIND_KEYS) | {'origem', 'metodo', 'linguagem', 'categoria',
            'comando', 'ambiente', 'resultado', 'falha', 'artefato', 'limitacao', 'tentativa', 'ordem'} or
            not isinstance(data['tentativa'], str) or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', data['tentativa']) or
            type(data['ordem']) is not int or not 1 <= data['ordem'] < 2**63 or
            not all(fingerprint(data[k]) for k in ('plano', 'arvore')) or data['origem'] != 'observada_local' or
            not isinstance(data['metodo'], str) or data['metodo'] not in ADAPTERS or data['limitacao'] != SCOPE):
        return False
    if tuple(data[k] for k in ('linguagem', 'categoria', 'comando')) != ADAPTERS[data['metodo']]:
        return False
    if any(not isinstance(data[k], str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}', data[k])
           for k in ('tarefa', 'requisito', 'criterio')):
        return False
    env, artifact = data['ambiente'], data['artefato']
    if (type(env) is not dict or env.keys() != {'sistema', 'arquitetura', 'python', 'sqlite'} or
            not all(isinstance(v, str) and 0 < len(v) <= 128 and v.isprintable() for v in env.values()) or
            type(artifact) is not dict or artifact.keys() != {'arquivo', 'sha256'} or not isinstance(artifact['arquivo'], str)):
        return False
    code = data['falha']
    if code is None:
        return data['resultado'] == 'passou' and fingerprint(artifact['sha256'])
    return (data['resultado'] == 'falhou' and code in ('arquivo_ausente', 'ValueError', 'JSONDecodeError',
            'SyntaxError', 'IndentationError', 'TabError', 'RecursionError', 'OverflowError', 'UnicodeEncodeError') and
            (artifact['sha256'] is None if code == 'arquivo_ausente' else fingerprint(artifact['sha256'])))


class EvidenceJournal(Journal):
    def __init__(self, settings):
        super().__init__(settings)
        self.name = '.eng-evidencia-' + sha256(os.fsencode(settings.database.name)).hexdigest()

    @staticmethod
    def _read(fd, name):
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), 'rb') as file:
            info = os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid() or
                    stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > LIMIT):
                raise ValueError('recibo inseguro')
            raw = file.read(LIMIT + 1)
        doc = strict_json(raw)
        if type(doc) is not dict or doc.keys() != {'corpo', 'sha256'}:
            raise ValueError('recibo inválido')
        body = doc['corpo']
        if (type(body) is not dict or body.keys() != {'evento', 'projeto', 'dados'} or
                len(raw) > LIMIT or dump(doc).encode() != raw or doc['sha256'] != hash_of(body) or
                not isinstance(body['projeto'], str) or str(UUID(body['projeto'])) != body['projeto'] or
                not observation_valid(body['dados']) or body['dados']['projeto'] != body['projeto'] or
                body['evento'] != {'evento': name[:-5]} or name[:-5] != record_id(body['dados'])):
            raise ValueError('recibo inválido')
        return doc

    def store(self, doc):
        name = doc['corpo']['evento']['evento'] + '.json'
        raw = dump(doc).encode()
        if len(raw) > LIMIT:
            raise CoreError('recibo de qualidade excede a cota')
        with self.locked() as fd:
            try:
                existing = self._read(fd, name)
            except FileNotFoundError:
                self._write(fd, name, raw)
            else:
                if existing != doc:
                    raise CoreError('recibo em conflito')
            os.fsync(fd)


def record_id(data):
    # Identidade da tentativa; conteúdo idêntico em outra tentativa não deduplica.
    return data['tentativa']


def apply(storage, doc):
    body = doc['corpo']
    project, data = body['projeto'], body['dados']
    key = body['evento']['evento']
    if not observation_valid(data) or key != record_id(data) or data['projeto'] != project:
        return None
    with storage.transaction(write=True, recover_hot=True) as conn:
        inspect(conn)
        anchor = {k: data[k] for k in BIND_KEYS}
        anchor_key = hash_of(anchor)[:32]
        reserved = conn.execute("""SELECT dados FROM eng_registros WHERE projeto=?
            AND tipo='tentativa-qualidade' AND id=? AND versao=?""", (project, anchor_key, data['ordem'])).fetchone()
        if reserved is None or json.loads(reserved[0]) != dict(anchor, tentativa=key, metodo=data['metodo']):
            return None
        def version(kind, key, digest):
            row = conn.execute('SELECT dados FROM eng_registros WHERE projeto=? AND tipo=? AND id=? AND hash=?',
                               (project, kind, key, digest)).fetchone()
            return json.loads(row[0]) if row else None
        plan = version('plano', 'atual', data['plano'])
        tree_data = version('arvore', 'atual', data['arvore'])
        if not plan or not tree_data or tree_data['plano'] != data['plano'] or data['tarefa'] not in tree_data['tarefas']:
            return None
        task = plan['tarefas'].get(data['tarefa'])
        req = version('requisito', data['requisito'], task['requisitos'].get(data['requisito'])) if task else None
        item = next((c for c in req['criterios'] if c['id'] == data['criterio']), None) if req else None
        artifact = data['artefato']
        if not item or item['verificacao'] != data['metodo'] or item.get('arquivo') != artifact['arquivo']:
            return None
        text = tree_data['arquivos'].get(artifact['arquivo'])
        content_hash = sha256(text.encode()).hexdigest() if text is not None else None
        if artifact['sha256'] != content_hash:
            return None
        saved = latest(conn, project, 'evidencia', key)
        if saved is not None:
            return saved if saved['dados'] == data else None
        saved = append(conn, project, 'evidencia', key, data, 0)
        current = latest(conn, project, 'tentativa-qualidade', anchor_key)
        if current and current['versao'] == data['ordem']:
            append(conn, project, 'criterio-observado', anchor_key, dict(**data, recibo=saved['sha256']))
        return saved


def reconcile(storage):
    journal = EvidenceJournal(storage.settings)
    records, invalid = journal.pending()
    accepted = unmatched = 0
    for doc in records:
        if apply(storage, doc) is None:
            unmatched += 1
        else:
            journal.acknowledge(doc)
            accepted += 1
    return dict(reconciliados=accepted, sem_vinculo=unmatched, invalidos=invalid)


def verify(storage, project, task, req, criterion):
    with session(storage, project, write=True) as (conn, _):
        plan, snapshot, item = inputs(conn, project, task, req, criterion)
        if item['verificacao'] not in ADAPTERS:
            raise CoreError('critério manual exige atestação humana')
        anchor = binding(project, plan, snapshot, task, req, criterion)
        attempt = str(uuid4())
        reserved = append(conn, project, 'tentativa-qualidade', hash_of(anchor)[:32],
                          dict(anchor, tentativa=attempt, metodo=item['verificacao']))
    data = dict(anchor, tentativa=attempt, ordem=reserved['versao'], **measure(item, snapshot['dados']['arquivos']))
    body = dict(evento={'evento': record_id(data)}, projeto=project, dados=data)
    doc = dict(corpo=body, sha256=hash_of(body))
    journal = EvidenceJournal(storage.settings)
    journal.store(doc)
    result = apply(storage, doc)
    if result is None:
        raise CoreError('recibo preservado para triagem')
    journal.acknowledge(doc)
    return result


def attest(storage, project, task, req, criterion, request):
    shape(request, ('decisao', 'nota', 'arvore'))
    if request['decisao'] not in ('passou', 'falhou'):
        raise CoreError('decisão de atestação inválida')
    note = checked(request['nota'], 768, 'nota de revisão')
    with session(storage, project, write=True) as (conn, _):
        plan, snapshot, item = inputs(conn, project, task, req, criterion)
        if not fingerprint(request['arvore']) or request['arvore'] != snapshot['sha256']:
            raise CoreError('atestação exige SHA-256 exato da árvore revisada')
        if item['verificacao'] != 'manual':
            raise CoreError('atestação não substitui resultado de método automático')
        key = hash_of(binding(project, plan, snapshot, task, req, criterion))[:32]
        return append(conn, project, 'atestacao', key, dict(**binding(project, plan, snapshot, task, req, criterion),
                      origem='revisao_humana_declarada', resultado=request['decisao'], nota=note, metodo='manual'))


def report(storage, project, request):
    shape(request, ('categoria', 'origem', 'resultado', 'comando', 'ambiente', 'versao', 'artefato', 'limitacao'))
    if (request['categoria'] not in CATEGORIES or request['origem'] not in ('simulada', 'declarada_local', 'declarada_externa')
            or request['resultado'] not in ('passou', 'falhou', 'nao_executado')):
        raise CoreError('metadados de qualidade inválidos')
    data = {k: checked(v, 768, k) for k, v in request.items()}
    with session(storage, project, write=True) as (conn, _):
        return append(conn, project, 'relatorio-qualidade', hash_of(data)[:32], dict(**data, credito_automatico=False))


def evaluation(conn, project, task):
    plan, snapshot, requirements = inputs(conn, project, task)
    checks = []
    for req, specification in requirements.items():
        if specification is None:
            raise CoreError('requisito do plano não encontrado')
        for item in specification['dados']['criterios']:
            criteria = binding(project, plan, snapshot, task, req, item['id'])
            if item['verificacao'] == 'manual':
                record = latest(conn, project, 'atestacao', hash_of(criteria)[:32])
            else:
                # Chaves estáveis no prefixo do vínculo, resultado e versões ficam no histórico.
                key = hash_of(criteria)[:32]
                record = latest(conn, project, 'criterio-observado', key)
                attempt = latest(conn, project, 'tentativa-qualidade', key)
                if (not record or not attempt or record['dados'].get('ordem') != attempt['versao'] or
                        record['dados'].get('tentativa') != attempt['dados']['tentativa']):
                    record = None
            evidence = record['dados'] if record else None
            if (not evidence or any(evidence.get(k) != v for k, v in criteria.items()) or
                    evidence['metodo'] != item['verificacao']):
                evidence, record = None, None
            checks.append(dict(requisito=req, criterio=item['id'], metodo=item['verificacao'],
                               resultado=evidence['resultado'] if evidence else 'pendente',
                               evidencia=record['sha256'] if record else None))
    valid = all(c['resultado'] == 'passou' for c in checks)
    return dict(tarefa=task, arvore=snapshot['sha256'], plano=plan['sha256'], criterios=checks,
                estado='validado_local' if valid else 'pendente', validado_externamente=False, pronto_producao=False)


def validate(storage, project, task):
    with session(storage, project, write=True) as (conn, _):
        data = evaluation(conn, project, task)
        return append(conn, project, 'validacao-tarefa', ident(task), data)


def aggregate(conn, project):
    plan, _ = build_gate(conn, project)
    snapshot = tree(conn, project)
    proofs = {}
    for task in plan['dados']['tarefas']:
        if task not in snapshot['dados']['tarefas']:
            return None
        record = latest(conn, project, 'validacao-tarefa', task)
        if not record or record['dados']['estado'] != 'validado_local' or record['dados'] != evaluation(conn, project, task):
            return None
        proofs[task] = record['sha256']
    return dict(arvore=snapshot['sha256'], plano=plan['sha256'], tarefas=proofs)


def evolve(storage, project, value):
    shape(value, ('nota',))
    note = checked(value['nota'], 1024, 'nota de evolução')
    with session(storage, project, write=True) as (conn, _):
        proofs = aggregate(conn, project)
        if not proofs:
            raise CoreError('evolução exige evidência de todas as tarefas do plano atual')
        return append(conn, project, 'evolucao', 'atual', dict(validacao=hash_of(proofs), nota=note, pronto_producao=False))


def tools(storage, project, query, evaluation_id=None):
    with session(storage, project) as (conn, _):
        exists = schema_sql(conn, 'tie_schema') is not None
    return dict(tie='local' if exists else 'nao_configurado', categorias=CATEGORIES, adaptadores=ADAPTERS,
                candidatos=tie_catalog.listing(storage, project, query, limit=12) if exists else [],
                recomendacao=tie_evaluation.recommend(storage, project, evaluation_id) if evaluation_id is not None else None,
                instalou_ou_executou=False)
