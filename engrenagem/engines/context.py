"""Índice local de contexto, snapshots por projeto e recuperação textual limitada."""
import json
from pathlib import Path
import os
from typing import Protocol

from ..core.config import CoreError
from ..core.events import publish
from .context_files import PATH_LIMIT, Traverse, analyze, chunks, open_root, subtree
from .knowledge_schema import connection
from .text_policy import LEXEME, folded, index_text, limit_of, match_text, matcher, terms

PATH_FILTER = " AND (? = '' OR substr(caminho, 1, length(?)) = ?)"


class ContextRetriever(Protocol):
    """Contrato para backends futuros; não permite enviar dados por padrão."""
    def search(self, query: str, *, folder: str | None, budget: int, limit: int) -> dict: ...


def generation(conn, project) -> int:
    row = conn.execute("SELECT geracao FROM contexto_indice WHERE projeto = ?", (project,)).fetchone()
    return row[0] if row else 0


def token_upper_bound(text: str) -> int:
    """Proxy conservador para texto em tokenizadores baseados em bytes; não universal."""
    return len(text.encode('utf-8'))


def excerpt(text: str, tokens: tuple[str, ...], remaining: int) -> str:
    if token_upper_bound(text) <= remaining:
        return text
    # Escolhe uma janela em torno de um termo presente, não o início fixo.
    for match in LEXEME.finditer(text):
        if folded(match[0]) in tokens and token_upper_bound(match[0]) <= remaining:
            return text[match.start():].encode()[:remaining].decode('utf-8', 'ignore')
    return text.encode()[:remaining].decode('utf-8', 'ignore')


def read_cursor(cursor: str, project: str, prefix: str, revision: int) -> str:
    if not cursor:
        return ''
    if len(cursor.encode()) > 2 * PATH_LIMIT + 1024:
        raise CoreError("cursor de mapa inválido")
    try:
        values = json.loads(cursor)
    except (ValueError, RecursionError) as exc:
        raise CoreError("cursor de mapa inválido") from exc
    if (not isinstance(values, list) or len(values) != 4 or type(values[0]) is not int
            or not all(isinstance(item, str) for item in values[1:])):
        raise CoreError("cursor de mapa inválido")
    origin, owner, folder, path = values
    if owner != project or folder != prefix:
        raise CoreError("cursor pertence a outro projeto ou pasta")
    if revision != origin:
        raise CoreError("cursor de geração antiga; reinicie a paginação")
    if not path.isprintable() or len(path.encode()) > PATH_LIMIT or not path.startswith(prefix):
        raise CoreError("cursor de mapa inválido")
    return path


class Context:
    def __init__(self, storage, project):
        self.storage, self.project = storage, project

    def index(self, *, maximum=3000):
        limit_of(maximum, 10000)
        with connection(self.storage, self.project, require_active=True) as (conn, _, project):
            root = Path(project['caminho'])
            previous = dict(conn.execute("SELECT caminho, sha256 FROM contexto_arquivos WHERE projeto = ?",
                                         (self.project,)).fetchall())
            before = generation(conn, self.project)
        settings = self.storage.settings
        excluded = settings.workspace / 'data'
        traverse = Traverse(previous, maximum, excluded)
        if root == excluded or excluded in root.parents:
            raise CoreError("não é permitido indexar o armazenamento do Studio")
        with open_root(root, settings.workspace) as fd:
            files = sorted(traverse.walk(root, fd, os.fstat(fd).st_dev), key=lambda file: file.path)
        removed = sorted(previous.keys() - {file.path for file in files})
        updates = [(file, text, analyze(file.path, text)) for file in files if (text := file.text) is not None]
        with connection(self.storage, self.project, write=True) as (conn, fts, project):
            if generation(conn, self.project) != before or Path(project['caminho']) != root:
                raise CoreError("índice atualizado por outro processo; execute novamente")
            updated_generation = before
            if updates or removed or before == 0:
                updated_generation = before + 1
                conn.execute("INSERT INTO contexto_indice VALUES (?, ?) ON CONFLICT(projeto) DO UPDATE SET geracao = excluded.geracao",
                             (self.project, updated_generation))
                for path in (*removed, *(file.path for file, _, _ in updates)):
                    if fts:
                        conn.execute("DELETE FROM contexto_fts WHERE rowid IN (SELECT id FROM contexto_trechos WHERE projeto = ? AND caminho = ?)",
                                     (self.project, path))
                    conn.execute("DELETE FROM contexto_arquivos WHERE projeto = ? AND caminho = ?", (self.project, path))
                for file, contents, (symbols, dependencies) in updates:
                    conn.execute("INSERT INTO contexto_arquivos VALUES (?, ?, ?, ?, ?, ?)",
                                 (self.project, file.path, file.digest, file.size, json.dumps(symbols), json.dumps(dependencies)))
                    for line, text in chunks(contents):
                        cursor = conn.execute("INSERT INTO contexto_trechos(projeto, caminho, linha, texto) VALUES (?, ?, ?, ?)",
                                              (self.project, file.path, line, text))
                        if fts:
                            conn.execute("INSERT INTO contexto_fts(rowid, texto, caminho) VALUES (?, ?, ?)",
                                         (cursor.lastrowid, index_text(text), index_text(file.path)))
                publish(conn, "contexto.indexado", self.project,
                        {"geracao": updated_generation, "atualizados": len(updates), "removidos": len(removed)})
        return {"projeto": self.project, "geracao": updated_generation, "atualizados": len(updates),
                "removidos": len(removed), "inalterados": len(files) - len(updates),
                "ignorados": traverse.skipped, "bytes_lidos": traverse.read_bytes}

    def map(self, *, folder=None, after='', limit=50):
        prefix = subtree(folder)
        limit_of(limit)
        with connection(self.storage, self.project) as (conn, _, _):
            revision = generation(conn, self.project)
            last_path = read_cursor(after, self.project, prefix, revision)
            rows = conn.execute("SELECT caminho, sha256, tamanho, simbolos, dependencias FROM contexto_arquivos "
                                "WHERE projeto = ? AND caminho > ?" + PATH_FILTER + " ORDER BY caminho LIMIT ?",
                                (self.project, last_path, prefix, prefix, prefix, limit + 1)).fetchall()
            next_page = (json.dumps([revision, self.project, prefix, rows[limit - 1]['caminho']], ensure_ascii=False)
                         if len(rows) > limit else None)
            return {"projeto": self.project, "geracao": revision,
                    "arquivos": [dict(row, simbolos=json.loads(row['simbolos']), dependencias=json.loads(row['dependencias']))
                                 for row in rows[:limit]], "proximo": next_page}

    def search(self, query, *, folder=None, budget=1024, limit=8):
        tokens = terms(query)
        prefix = subtree(folder)
        limit_of(budget, 8192)
        limit_of(limit, 30)
        result, used = [], 0
        with connection(self.storage, self.project) as (conn, fts, _):
            if fts:
                base = "SELECT t.caminho AS caminho, t.linha, t.texto FROM contexto_fts JOIN contexto_trechos t ON t.id = contexto_fts.rowid WHERE contexto_fts MATCH ? AND t.projeto = ?"
                filter_path = PATH_FILTER.replace('substr(caminho', 'substr(t.caminho')
                order = " ORDER BY t.caminho, t.linha, t.id LIMIT ?"
                params = (match_text(tokens), self.project)
            else:
                matcher(conn, tokens)
                base = "SELECT caminho, linha, texto FROM contexto_trechos WHERE projeto = ? AND engrenagem_casa(texto || ' ' || caminho)"
                filter_path = PATH_FILTER
                order = " ORDER BY caminho, linha, id LIMIT ?"
                params = (self.project,)
            for row in conn.execute(base + filter_path + order, (*params, prefix, prefix, prefix, limit)):
                remaining = budget - used
                snippet = excerpt(row['texto'], tokens, remaining)
                if not snippet.strip():
                    continue
                cost = token_upper_bound(snippet)
                used += cost
                result.append(dict(row, texto=snippet, estimativa=cost, cortado=snippet != row['texto']))
                if snippet != row['texto'] or used == budget:
                    break
            return {"projeto": self.project, "geracao": generation(conn, self.project),
                    "busca": "fts5" if fts else "textual", "estimador": "bytes_utf8_do_texto",
                    "orcamento": budget, "uso_estimado": used, "trechos": result}
