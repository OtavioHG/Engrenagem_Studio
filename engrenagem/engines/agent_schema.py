"""Extensão aditiva, independente das versões do Core e de conhecimento."""
from contextlib import contextmanager

from ..core.config import CoreError
from ..core.events import publish
from .knowledge_schema import schema_sql

DDL = {
    'agentes_esquema': 'CREATE TABLE agentes_esquema (versao INTEGER PRIMARY KEY CHECK (versao = 1))',
    'agentes_registro': '''CREATE TABLE agentes_registro (
        id TEXT PRIMARY KEY NOT NULL, adaptador TEXT NOT NULL, perfil TEXT NOT NULL, ativo INTEGER NOT NULL
    )''',
    'agentes_politica': '''CREATE TABLE agentes_politica (
        projeto TEXT PRIMARY KEY NOT NULL REFERENCES projetos(id), nivel TEXT NOT NULL, modo TEXT NOT NULL
    )''',
    'agentes_tarefas': '''CREATE TABLE agentes_tarefas (
        ordem INTEGER PRIMARY KEY, projeto TEXT NOT NULL REFERENCES projetos(id), id TEXT NOT NULL,
        agente TEXT NOT NULL REFERENCES agentes_registro(id), tipo TEXT NOT NULL, dados TEXT NOT NULL,
        estado TEXT NOT NULL, tentativas INTEGER NOT NULL DEFAULT 0, max_tentativas INTEGER NOT NULL,
        prazo_ms INTEGER NOT NULL, criado INTEGER NOT NULL, concessao TEXT, expira INTEGER, boot TEXT,
        resultado TEXT, erro TEXT, duracao INTEGER, decisao TEXT NOT NULL, UNIQUE(projeto, id)
    )''',
    'agentes_dependencias': '''CREATE TABLE agentes_dependencias (
        projeto TEXT NOT NULL, tarefa TEXT NOT NULL, requisito TEXT NOT NULL,
        PRIMARY KEY(projeto, tarefa, requisito),
        FOREIGN KEY(projeto, tarefa) REFERENCES agentes_tarefas(projeto, id),
        FOREIGN KEY(projeto, requisito) REFERENCES agentes_tarefas(projeto, id)
    )''',
    'agentes_tarefa_estado': 'CREATE INDEX agentes_tarefa_estado ON agentes_tarefas(projeto, estado, ordem)',
    'agentes_revisoes': '''CREATE TABLE agentes_revisoes (
        ordem INTEGER PRIMARY KEY, projeto TEXT NOT NULL, tarefa TEXT NOT NULL,
        revisor TEXT NOT NULL, veredito TEXT NOT NULL, parecer TEXT NOT NULL, registrado INTEGER NOT NULL,
        FOREIGN KEY(projeto, tarefa) REFERENCES agentes_tarefas(projeto, id)
    )''',
    'agentes_prazos': 'CREATE INDEX agentes_prazos ON agentes_tarefas(expira) WHERE expira IS NOT NULL',
}


PROCESS_DDL = '''CREATE TABLE agentes_processos (
    projeto TEXT NOT NULL, tarefa TEXT NOT NULL, concessao TEXT NOT NULL,
    estado TEXT NOT NULL, metodo TEXT, consumo TEXT, PRIMARY KEY(projeto, tarefa),
    FOREIGN KEY(projeto, tarefa) REFERENCES agentes_tarefas(projeto, id)
)'''

RECOVERY_DDL = '''CREATE TABLE agentes_recuperacao (
    evento TEXT PRIMARY KEY NOT NULL, sha256 TEXT NOT NULL
)'''


def inspect(conn):
    if schema_sql(conn, 'agentes_esquema') is None:
        raise CoreError('execute agentes migrar para habilitar o motor')
    if any(schema_sql(conn, name) != sql for name, sql in DDL.items()):
        raise CoreError('estrutura da extensão de agentes incompatível')
    if [row[0] for row in conn.execute('SELECT versao FROM agentes_esquema LIMIT 2')] != [1]:
        raise CoreError('versão da extensão de agentes incompatível')


def migrate(storage):
    with storage.transaction(write=True) as conn:
        new = schema_sql(conn, 'agentes_esquema') is None
        if new:
            for sql in DDL.values():
                conn.execute(sql)
            conn.execute('INSERT INTO agentes_esquema VALUES (1)')
            publish(conn, 'agentes.migrado', 'agentes', {'versao': 1})
        inspect(conn)
        if schema_sql(conn, 'agentes_processos') is None:
            conn.execute(PROCESS_DDL)
            if not new:
                publish(conn, 'agentes.processos_migrados', 'agentes', {'versao': 1})
        elif schema_sql(conn, 'agentes_processos') != PROCESS_DDL:
            raise CoreError('estrutura de monitoramento incompatível')
        if schema_sql(conn, 'agentes_recuperacao') is None:
            conn.execute(RECOVERY_DDL)
        elif schema_sql(conn, 'agentes_recuperacao') != RECOVERY_DDL:
            raise CoreError('estrutura de recuperação incompatível')
    return {'versao': 1}


@contextmanager
def session(storage, project=None, *, write=False, active=True, recover_hot=False):
    with storage.transaction(write=write, recover_hot=recover_hot) as conn:
        inspect(conn)
        if schema_sql(conn, 'agentes_processos') != PROCESS_DDL:
            raise CoreError('monitoramento ausente ou incompatível; execute agentes migrar')
        if schema_sql(conn, 'agentes_recuperacao') != RECOVERY_DDL:
            raise CoreError('recuperação ausente ou incompatível; execute agentes migrar')
        if project is not None:
            row = conn.execute('SELECT estado FROM projetos WHERE id = ?', (project,)).fetchone()
            if row is None or (write and active and row[0] != 'ativo'):
                raise CoreError('projeto inexistente ou arquivado para esta operação')
        yield conn
