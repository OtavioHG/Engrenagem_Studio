"""Registros de memória por projeto, com revisões imutáveis e proveniência."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from uuid import uuid4

from ..core.config import CoreError
from ..core.events import publish
from .knowledge_schema import connection
from .text_policy import checked, index_text, limit_of, matcher, match_text, terms

KINDS = frozenset("decisao conversa requisito erro solucao experimento benchmark preferencia conhecimento evidencia teste licao tarefa".split())
STATES = frozenset({"confirmado", "hipotese", "desatualizado", "rejeitado"})
BODY_LIMIT = 32_768
TITLE_LIMIT, SOURCE_LIMIT = 240, 512
# JSON escapado pode usar seis bytes para cada byte de metadado ASCII.
MARKDOWN_LIMIT = BODY_LIMIT + 6 * (TITLE_LIMIT + SOURCE_LIMIT) + 512
HEADER = "<!-- engrenagem-memoria:1 "
SCOPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")
LATEST = "NOT EXISTS (SELECT 1 FROM memorias newer WHERE newer.projeto = m.projeto AND newer.id = m.id AND newer.versao > m.versao)"
FILTERS = " AND m.projeto = ? AND (? IS NULL OR m.agente = ?) AND (? IS NULL OR m.tarefa = ?) AND (? IS NULL OR m.tipo = ?) AND (? IS NULL OR m.estado = ?)"


def scope(value):
    if value is not None and (not SCOPE.fullmatch(value) or not checked(value, 80, "escopo")):
        raise CoreError("identificador de agente/tarefa inválido")
    return value


def render(record) -> str:
    fields = {name: record[name] for name in ("tipo", "titulo", "fonte")}
    encoded = json.dumps(fields, ensure_ascii=True, separators=(",", ":"))
    encoded = encoded.replace("<", "\\u003c").replace(">", "\\u003e")
    return f"{HEADER}{encoded} -->\n{record['texto']}"


def parse_markdown(markdown, origin):
    checked(markdown, MARKDOWN_LIMIT, "Markdown", multiline=True)
    if markdown.startswith(HEADER):
        head, newline, body = markdown.partition("\n")
        if not newline or not head.endswith(" -->"):
            raise CoreError("cabeçalho Markdown Engrenagem incompleto")
        try:
            fields = json.loads(head[len(HEADER):-4])
        except (ValueError, RecursionError) as exc:
            raise CoreError("cabeçalho Markdown Engrenagem inválido") from exc
        if not isinstance(fields, dict) or fields.keys() != {"tipo", "titulo", "fonte"} or not all(isinstance(v, str) for v in fields.values()):
            raise CoreError("metadados Markdown inválidos")
        return fields["tipo"], fields["titulo"], fields["fonte"], body
    if markdown.startswith("<!-- engrenagem-memoria:"):
        raise CoreError("versão Markdown Engrenagem não suportada")
    heading = next((line[2:].strip() for line in markdown.splitlines() if line.startswith("# ")), "")
    if len(heading.encode("utf-8")) > 240:
        heading = ""
    return "conhecimento", heading or "Nota importada", origin, markdown


class Memory:
    def __init__(self, storage, project):
        self.storage, self.project = storage, project

    def save(self, kind, title, source, body, *, agent=None, task=None, state="hipotese",
             confidence=None, identifier=None, expected=None, digest=None, imported_from=None):
        if kind not in KINDS or state not in STATES:
            raise CoreError("tipo ou estado de memória desconhecido")
        if confidence is not None and (type(confidence) is not int or not 0 <= confidence <= 100):
            raise CoreError("confiança deve ser um inteiro de 0 a 100")
        if (identifier is None) != (expected is None) or (expected is not None and not 1 <= expected < 2**63 - 1):
            raise CoreError("atualização exige id e versão esperada válida")
        record = {
            "projeto": self.project, "id": identifier or str(uuid4()), "tipo": kind,
            "titulo": checked(title, TITLE_LIMIT, "título"), "fonte": checked(source, SOURCE_LIMIT, "fonte"),
            "texto": checked(body, BODY_LIMIT, "texto", multiline=True), "hash_origem": digest,
            "arquivo_origem": imported_from,
            "agente": scope(agent), "tarefa": scope(task), "estado": state, "confianca": confidence,
            "registrado_em": datetime.now(timezone.utc).isoformat(),
        }
        with connection(self.storage, self.project, write=True) as (conn, fts, _):
            if identifier is not None:
                current = conn.execute("SELECT rowid, versao FROM memorias WHERE projeto = ? AND id = ? ORDER BY versao DESC LIMIT 1",
                                       (self.project, identifier)).fetchone()
                if current is None or current["versao"] != expected:
                    raise CoreError("memória inexistente neste projeto ou versão desatualizada")
                if fts:
                    conn.execute("DELETE FROM memorias_fts WHERE rowid = ?", (current["rowid"],))
            record["versao"] = (expected or 0) + 1
            new = conn.execute("""INSERT INTO memorias(projeto, id, versao, tipo, titulo, texto, fonte,
                                   hash_origem, arquivo_origem, agente, tarefa, estado, confianca, registrado_em)
                                   VALUES (:projeto,:id,:versao,:tipo,:titulo,:texto,:fonte,
                                   :hash_origem,:arquivo_origem,:agente,:tarefa,:estado,:confianca,:registrado_em)""", record)
            if fts:
                conn.execute("INSERT INTO memorias_fts(rowid, titulo, texto) VALUES (?, ?, ?)",
                             (new.lastrowid, index_text(title), index_text(body)))
            publish(conn, "memoria.revisada" if identifier else "memoria.registrada", record["id"],
                    {"projeto": self.project, "versao": record["versao"]})
        return record

    def history(self, identifier, *, after=0, limit=50):
        if type(after) is not int or not 0 <= after <= 2**63 - 1:
            raise CoreError("cursor de versão inválido")
        with connection(self.storage, self.project) as (conn, _, _):
            rows = conn.execute("SELECT * FROM memorias WHERE projeto = ? AND id = ? AND versao > ? ORDER BY versao LIMIT ?",
                                (self.project, identifier, after, limit_of(limit)))
            return [dict(row) for row in rows]

    def search(self, query, *, agent=None, task=None, kind=None, state=None, limit=20):
        tokens = terms(query)
        agent, task = scope(agent), scope(task)
        if (kind is not None and kind not in KINDS) or (state is not None and state not in STATES):
            raise CoreError("tipo ou estado de memória desconhecido")
        with connection(self.storage, self.project) as (conn, fts, _):
            if fts:
                base = "SELECT m.* FROM memorias_fts JOIN memorias m ON m.rowid = memorias_fts.rowid WHERE memorias_fts MATCH ?"
                term = match_text(tokens)
                order = " ORDER BY m.registrado_em DESC, m.id LIMIT ?"
            else:
                matcher(conn, tokens)
                base = "SELECT m.* FROM memorias m WHERE engrenagem_casa(m.titulo || ' ' || m.texto) AND " + LATEST
                term = None
                order = " ORDER BY m.registrado_em DESC, m.id LIMIT ?"
            filters = (self.project, agent, agent, task, task, kind, kind, state, state, limit_of(limit))
            rows = conn.execute(base + FILTERS + order, ((term,) if fts else ()) + filters)
            return {"busca": "fts5" if fts else "textual", "resultados": [dict(row) for row in rows]}

    def export(self, identifier, version=None):
        with connection(self.storage, self.project) as (conn, _, _):
            record = conn.execute("SELECT * FROM memorias WHERE projeto = ? AND id = ? AND (? IS NULL OR versao = ?) ORDER BY versao DESC LIMIT 1",
                                  (self.project, identifier, version, version)).fetchone()
            if record is None:
                raise CoreError("memória não encontrada neste projeto")
            return render(record)

    def import_markdown(self, markdown, origin, *, agent=None, task=None):
        origin = checked(origin, 512, "origem Markdown")
        kind, title, source, body = parse_markdown(markdown, origin)
        return self.save(kind, title, source, body, agent=agent, task=task,
                         digest=sha256(markdown.encode("utf-8")).hexdigest(), imported_from=origin)
