"""Catálogo TIE; entrada declarativa, nenhuma consulta de rede."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import re
from urllib.parse import urlsplit

from ..core.config import CoreError
from ..core.events import publish
from .knowledge_schema import schema_sql
from .text_policy import checked, folded, limit_of

KINDS = ('biblioteca', 'framework', 'linguagem', 'api', 'sdk', 'mcp', 'skill', 'plugin', 'agente',
         'modelo', 'banco', 'desenvolvimento', 'design', 'seguranca', 'automacao', 'metodologia')
SOURCES = ('github', 'gitlab', 'context7', 'deepwiki', 'oficial', 'registro', 'pypi', 'npm',
           'crates.io', 'hugging-face', 'cientifica', 'comunidade', 'catalogo-mcp', 'catalogo-plugin')
DDL = {
    'tie_schema': 'CREATE TABLE tie_schema (versao INTEGER PRIMARY KEY CHECK (versao=1))',
    'tie_fontes': '''CREATE TABLE tie_fontes (
        projeto TEXT NOT NULL REFERENCES projetos(id), origem TEXT NOT NULL, canal TEXT NOT NULL,
        cursor TEXT NOT NULL, ultimo INTEGER, intervalo INTEGER NOT NULL, max_itens INTEGER NOT NULL,
        pausado INTEGER NOT NULL, PRIMARY KEY (projeto, origem, canal)
    )''',
    'tie_lotes': '''CREATE TABLE tie_lotes (
        projeto TEXT NOT NULL, origem TEXT NOT NULL, canal TEXT NOT NULL, cursor TEXT NOT NULL,
        hash TEXT NOT NULL, recibo TEXT NOT NULL, PRIMARY KEY (projeto, origem, canal, cursor),
        FOREIGN KEY (projeto, origem, canal) REFERENCES tie_fontes(projeto, origem, canal)
    )''',
    'tie_revisoes': '''CREATE TABLE tie_revisoes (
        ordem INTEGER PRIMARY KEY, projeto TEXT NOT NULL REFERENCES projetos(id), id TEXT NOT NULL,
        origem TEXT NOT NULL, canal TEXT NOT NULL, versao TEXT NOT NULL, hash TEXT NOT NULL,
        referencia TEXT NOT NULL, observado TEXT NOT NULL, nome TEXT NOT NULL, tipo TEXT NOT NULL,
        dados TEXT NOT NULL, sinais TEXT NOT NULL
    )''',
    'tie_por_id': 'CREATE INDEX tie_por_id ON tie_revisoes(projeto,id,ordem)',
    'tie_avaliacoes': '''CREATE TABLE tie_avaliacoes (
        ordem INTEGER PRIMARY KEY, projeto TEXT NOT NULL REFERENCES projetos(id), revisao INTEGER NOT NULL REFERENCES tie_revisoes(ordem),
        dados TEXT NOT NULL
    )''',
    'tie_ensaios': '''CREATE TABLE tie_ensaios (
        id TEXT PRIMARY KEY NOT NULL, projeto TEXT NOT NULL REFERENCES projetos(id), plano TEXT NOT NULL,
        estado TEXT NOT NULL, resultado TEXT
    )''',
    'tie_mudancas': '''CREATE TABLE tie_mudancas (
        id TEXT PRIMARY KEY NOT NULL, projeto TEXT NOT NULL REFERENCES projetos(id), etapa INTEGER NOT NULL,
        original TEXT NOT NULL, historico TEXT NOT NULL
    )''',
}


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def token(value, label, maximum=160) -> str:
    value = checked(value, maximum, label)
    if not re.fullmatch(r'[A-Za-z0-9@._/:+~-]+', value):
        raise CoreError(f'{label} inválido')
    return value


def as_object(value, allowed, required=()):
    if type(value) is not dict or value.keys() - set(allowed) or set(required) - value.keys():
        raise CoreError('campos ausentes ou desconhecidos')
    return value


def reference(value):
    checked(value, 1024, 'referência')
    url = urlsplit(value)
    if (url.scheme != 'https' or not re.fullmatch(r'[a-zA-Z0-9.-]+', url.netloc)
            or not url.hostname or url.query or url.fragment or any(c.isspace() for c in value)):
        raise CoreError('referência exige HTTPS sem credenciais, consulta, fragmento ou porta')
    return value


def normalize(source, item):
    required = {'chave', 'nome', 'tipo', 'versao', 'referencia'}
    scalar = {'licenca', 'descricao', 'atividade', 'custo'}
    lists = {'requisitos', 'compatibilidade', 'dependencias', 'alertas', 'documentacao', 'evidencias', 'sinais'}
    as_object(item, required | scalar | lists, required)
    data = dict(item)
    key = token(data['chave'], 'identidade da fonte')
    if source == 'pypi':
        key = re.sub(r'[-_.]+', '-', key).lower()
    elif source in {'github', 'npm', 'crates.io'}:
        key = key.lower()
    data['chave'] = key
    data['nome'] = checked(data['nome'], 160, 'nome').strip()
    if data['tipo'] not in KINDS:
        raise CoreError('classificação tecnológica desconhecida')
    data['versao'] = token(data['versao'], 'versão')
    reference(data['referencia'])
    for field in scalar & data.keys():
        checked(data[field], 512, field)
    for field in lists & data.keys():
        if type(data[field]) is not list or len(data[field]) > 12:
            raise CoreError('lista de metadados inválida')
        values = [reference(val) if field in {'documentacao', 'evidencias'} else checked(val, 256, field)
                  for val in data[field]]
        data[field] = sorted(set(values))
    return data


def inspect(conn):
    if any(schema_sql(conn, name) != sql for name, sql in DDL.items()):
        raise CoreError('esquema TIE ausente ou incompatível; execute tecnologia migrar')
    if [r[0] for r in conn.execute('SELECT versao FROM tie_schema LIMIT 2')] != [1]:
        raise CoreError('versão do TIE incompatível')


def migrate(storage):
    with storage.transaction(write=True) as conn:
        if schema_sql(conn, 'tie_schema') is None:
            for sql in DDL.values():
                conn.execute(sql)
            conn.execute('INSERT INTO tie_schema VALUES (1)')
            publish(conn, 'tie.migrado', 'tie', {'versao': 1})
        inspect(conn)
    return {'versao': 1}


@contextmanager
def session(storage, project, *, write=False, active=True, recover_hot=False):
    with storage.transaction(write=write, recover_hot=recover_hot) as conn:
        inspect(conn)
        row = conn.execute('SELECT estado FROM projetos WHERE id=?', (project,)).fetchone()
        if row is None or (write and active and row[0] != 'ativo'):
            raise CoreError('projeto inexistente ou arquivado para esta operação')
        yield conn


def source_key(project, source, channel):
    if source not in SOURCES:
        raise CoreError('origem não suportada')
    return project, source, token(channel, 'canal', 64)


def trend(previous, data):
    if previous is None:
        return ['nova_tecnologia', *data.get('sinais', [])]
    fields = {'versao': 'mudanca_versao', 'licenca': 'mudanca_licenca', 'compatibilidade': 'mudanca_compatibilidade',
              'alertas': 'mudanca_alertas', 'atividade': 'mudanca_atividade', 'dependencias': 'mudanca_dependencias'}
    return [name for field, name in fields.items() if previous.get(field) != data.get(field)] + data.get('sinais', [])


def ingest(storage, project, source, channel, batch):
    key = source_key(project, source, channel)
    as_object(batch, ('apos', 'proximo', 'itens'), ('apos', 'proximo', 'itens'))
    after = token(batch['apos'], 'cursor') if batch['apos'] != '' else ''
    following = token(batch['proximo'], 'cursor')
    if not isinstance(batch['itens'], list) or len(batch['itens']) > 100 or after == following:
        raise CoreError('lote ou cursor inválido')
    items = [normalize(source, item) for item in batch['itens']]
    if len({(i['chave'], i['versao']) for i in items}) != len(items):
        raise CoreError('versão duplicada no lote')
    batch_hash = digest(dump([following, items]))
    with session(storage, project, write=True) as conn:
        conn.execute("INSERT OR IGNORE INTO tie_fontes VALUES (?,?,?,'',NULL,0,100,0)", key)
        receipt = conn.execute('SELECT hash,recibo FROM tie_lotes WHERE projeto=? AND origem=? AND canal=? AND cursor=?',
                               (*key, after)).fetchone()
        if receipt:
            if receipt['hash'] != batch_hash:
                raise CoreError('lote conflitante para cursor já consumido')
            return json.loads(receipt['recibo'])
        current = conn.execute('SELECT * FROM tie_fontes WHERE projeto=? AND origem=? AND canal=?', key).fetchone()
        stamp = datetime.now(timezone.utc)
        tick = int(stamp.timestamp())
        if current['cursor'] != after or conn.execute('SELECT 1 FROM tie_lotes WHERE projeto=? AND origem=? AND canal=? AND cursor=?',
                                                       (*key, following)).fetchone():
            raise CoreError('cursor fora da sequência ou cíclico')
        if (current['pausado'] or len(items) > current['max_itens'] or
                (current['ultimo'] is not None and tick < current['ultimo'] + current['intervalo'])):
            raise CoreError('fonte pausada, em cache ou acima da cota local')
        added = 0
        for data in items:
            identifier = digest(dump([source, data['chave']]))
            serialized = dump(data)
            fingerprint = digest(serialized)
            latest = conn.execute('SELECT dados,hash FROM tie_revisoes WHERE projeto=? AND id=? AND origem=? AND canal=? ORDER BY ordem DESC LIMIT 1',
                                  (project, identifier, source, channel)).fetchone()
            if latest and latest['hash'] == fingerprint:
                continue
            signals = trend(json.loads(latest['dados']) if latest else None, data)
            conn.execute('''INSERT INTO tie_revisoes(projeto,id,origem,canal,versao,hash,referencia,observado,nome,tipo,dados,sinais)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                         (project, identifier, source, channel, data['versao'], fingerprint, data['referencia'],
                          stamp.isoformat(), data['nome'], data['tipo'], serialized, dump(signals)))
            added += 1
        result = {'adicionados': added, 'inalterados': len(items) - added, 'cursor': following}
        conn.execute('INSERT INTO tie_lotes VALUES (?,?,?,?,?,?)', (*key, after, batch_hash, dump(result)))
        conn.execute('UPDATE tie_fontes SET cursor=?,ultimo=? WHERE projeto=? AND origem=? AND canal=?', (following, tick, *key))
        publish(conn, 'tie.lote_importado', project, {'origem': source, 'itens': len(items), 'adicionados': added})
        return result


def view(row):
    return dict(row, dados=json.loads(row['dados']), sinais=json.loads(row['sinais']))


def cursor(value):
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise CoreError('cursor local inválido')
    return value


def listing(storage, project, query=None, kind=None, after=0, limit=50):
    if kind is not None and kind not in KINDS:
        raise CoreError('classificação tecnológica desconhecida')
    query = folded(checked(query, 160, 'consulta')) if query is not None else ''
    with session(storage, project) as conn:
        conn.create_function('tie_folded', 1, folded, deterministic=True)
        return [view(r) for r in conn.execute('''SELECT r.* FROM tie_revisoes r WHERE r.projeto=? AND r.ordem>?
            AND (? IS NULL OR r.tipo=?) AND instr(tie_folded(r.nome),?)>0 AND NOT EXISTS (
              SELECT 1 FROM tie_revisoes n WHERE n.projeto=r.projeto AND n.id=r.id AND n.ordem>r.ordem)
            ORDER BY r.ordem LIMIT ?''', (project, cursor(after), kind, kind, query, limit_of(limit)))]


def history(storage, project, identifier, after=0, limit=50):
    with session(storage, project) as conn:
        return [view(r) for r in conn.execute('SELECT * FROM tie_revisoes WHERE projeto=? AND id=? AND ordem>? ORDER BY ordem LIMIT ?',
                                              (project, identifier, cursor(after), limit_of(limit)))]


def configure_source(storage, project, source, channel, interval, maximum, paused):
    key = source_key(project, source, channel)
    if type(interval) is not int or not 0 <= interval <= 86400 or type(paused) is not bool:
        raise CoreError('política de fonte inválida')
    with session(storage, project, write=True) as conn:
        conn.execute('''INSERT INTO tie_fontes VALUES (?,?,?,'',NULL,?,?,?)
            ON CONFLICT (projeto,origem,canal) DO UPDATE SET intervalo=excluded.intervalo,
                max_itens=excluded.max_itens, pausado=excluded.pausado''', (*key, interval, limit_of(maximum), int(paused)))
        publish(conn, 'tie.fonte_configurada', project, {'origem': source, 'pausado': paused})
    return {'origem': source, 'canal': channel, 'rede': False, 'pausado': paused}


def sources(storage, project, after='', limit=50):
    stamp = int(datetime.now(timezone.utc).timestamp())
    with session(storage, project) as conn:
        rows = conn.execute('''SELECT *,origem || '|' || canal AS chave FROM tie_fontes WHERE projeto=?
                  AND origem || '|' || canal>? ORDER BY chave LIMIT ?''', (project, after, limit_of(limit)))
        return [dict(row, rede=False, devida=not row['pausado'] and (
            row['ultimo'] is None or row['ultimo'] + row['intervalo'] <= stamp)) for row in rows]


def signals(storage, project, after=0, limit=50):
    with session(storage, project) as conn:
        return [view(r) for r in conn.execute('''SELECT * FROM tie_revisoes WHERE projeto=? AND ordem>?
              AND sinais<>'[]' ORDER BY ordem LIMIT ?''', (project, cursor(after), limit_of(limit)))]
