"""Migração explícita da extensão Memory & Context; não altera o esquema do Core."""
from contextlib import closing, contextmanager
from functools import lru_cache
import sqlite3

from ..core.config import CoreError
from ..core.events import publish

DDL = {
    "conhecimento_schema": """CREATE TABLE conhecimento_schema (
        versao INTEGER PRIMARY KEY CHECK (versao = 1), fts INTEGER NOT NULL CHECK (fts IN (0, 1))
    )""",
    "memorias": """CREATE TABLE memorias (
        projeto TEXT NOT NULL REFERENCES projetos(id), id TEXT NOT NULL, versao INTEGER NOT NULL,
        tipo TEXT NOT NULL, titulo TEXT NOT NULL, texto TEXT NOT NULL, fonte TEXT NOT NULL,
        hash_origem TEXT, arquivo_origem TEXT, estado TEXT NOT NULL, confianca INTEGER, agente TEXT, tarefa TEXT,
        registrado_em TEXT NOT NULL, PRIMARY KEY (projeto, id, versao)
    )""",
    "contexto_indice": """CREATE TABLE contexto_indice (
        projeto TEXT PRIMARY KEY NOT NULL REFERENCES projetos(id), geracao INTEGER NOT NULL
    )""",
    "contexto_arquivos": """CREATE TABLE contexto_arquivos (
        projeto TEXT NOT NULL REFERENCES contexto_indice(projeto), caminho TEXT NOT NULL,
        sha256 TEXT NOT NULL, tamanho INTEGER NOT NULL, simbolos TEXT NOT NULL, dependencias TEXT NOT NULL,
        PRIMARY KEY (projeto, caminho)
    )""",
    "contexto_trechos": """CREATE TABLE contexto_trechos (
        id INTEGER PRIMARY KEY, projeto TEXT NOT NULL, caminho TEXT NOT NULL,
        linha INTEGER NOT NULL, texto TEXT NOT NULL,
        FOREIGN KEY (projeto, caminho) REFERENCES contexto_arquivos(projeto, caminho) ON DELETE CASCADE
    )""",
}
INDEXES = {
    "contexto_trechos_arquivo": "CREATE INDEX contexto_trechos_arquivo ON contexto_trechos(projeto, caminho, linha)",
}
FTS = {
    "memorias_fts": "CREATE VIRTUAL TABLE memorias_fts USING fts5(titulo, texto, tokenize='unicode61 remove_diacritics 0')",
    "contexto_fts": "CREATE VIRTUAL TABLE contexto_fts USING fts5(texto, caminho, tokenize='unicode61 remove_diacritics 0')",
}
PROVISIONAL_FTS = {name: sql.replace('remove_diacritics 0', 'remove_diacritics 2') for name, sql in FTS.items()}


@lru_cache(maxsize=1)
def supports_fts() -> bool:
    with closing(sqlite3.connect(":memory:")) as probe:
        try:
            probe.execute("CREATE VIRTUAL TABLE teste USING fts5(texto)")
        except sqlite3.OperationalError as exc:
            if str(exc) != "no such module: fts5":
                raise
            return False
    return True


def schema_sql(conn, name):
    row = conn.execute("SELECT sql FROM sqlite_schema WHERE name = ?", (name,)).fetchone()
    return row[0] if row else None


def inspect(conn) -> bool:
    if schema_sql(conn, "conhecimento_schema") is None:
        raise CoreError("execute migrar-conhecimento para habilitar memória e contexto")
    if schema_sql(conn, "conhecimento_schema") != DDL["conhecimento_schema"]:
        raise CoreError("esquema de conhecimento incompatível")
    marker = conn.execute("SELECT versao, fts FROM conhecimento_schema LIMIT 2").fetchall()
    if len(marker) != 1 or marker[0][0] != 1 or marker[0][1] not in (0, 1):
        raise CoreError("versão da extensão de conhecimento não suportada")
    fts = bool(marker[0][1])
    expected = DDL | INDEXES | (FTS if fts else {})
    if any(schema_sql(conn, name) != sql for name, sql in expected.items()):
        if fts and all(schema_sql(conn, name) == sql for name, sql in (DDL | INDEXES | PROVISIONAL_FTS).items()):
            raise CoreError("índice FTS5 do candidato preliminar; preserve o backup. Não há atualização automática desse índice")
        raise CoreError("esquema de conhecimento incompleto ou incompatível")
    return fts


def migrate(storage, *, without_fts=False) -> dict:
    available = not without_fts and supports_fts()
    with storage.transaction(write=True) as conn:
        if schema_sql(conn, "conhecimento_schema") is None:
            for statement in (DDL | INDEXES | (FTS if available else {})).values():
                conn.execute(statement)
            conn.execute("INSERT INTO conhecimento_schema(versao, fts) VALUES (1, ?)", (int(available),))
            publish(conn, "conhecimento.migrado", "conhecimento", {"versao": 1, "fts5": available})
        fts = inspect(conn)
    return {"versao": 1, "busca": "fts5" if fts and supports_fts() else "textual", "fts5_no_banco": fts}


@contextmanager
def connection(storage, project_id, *, write=False, require_active=None):
    with storage.transaction(write=write) as conn:
        fts = inspect(conn)
        # A opção de fallback é decidida na migração. Leituras ainda funcionam
        # noutro runtime; escritas não podem tornar incoerente um índice existente.
        usable = fts and supports_fts()
        if write and fts and not usable:
            raise CoreError("este banco precisa de um runtime com FTS5 para escrever")
        row = conn.execute("SELECT id, caminho, estado FROM projetos WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise CoreError("projeto não encontrado")
        if (write if require_active is None else require_active) and row["estado"] != "ativo":
            raise CoreError("projeto arquivado não aceita novas gravações")
        yield conn, usable, row
