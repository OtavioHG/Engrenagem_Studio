"""Barramento local durável. Os produtores compartilham a transação do domínio."""
from datetime import datetime, timezone
import json
import sqlite3

from .config import CoreError
from .storage import Storage


def publish(conn: sqlite3.Connection, kind: str, entity_id: str, data: dict) -> None:
    conn.execute(
        "INSERT INTO eventos(tipo, entidade_id, registrado_em, dados) VALUES (?, ?, ?, ?)",
        (kind, entity_id, datetime.now(timezone.utc).isoformat(), json.dumps(data, allow_nan=False)),
    )


class EventStream:
    def __init__(self, storage: Storage):
        self.storage = storage

    def read(self, *, after: int = 0, limit: int = 50) -> list[dict]:
        if type(after) is not int or not 0 <= after <= 2**63 - 1:
            raise CoreError("cursor deve ser um inteiro SQLite não negativo")
        if type(limit) is not int or not 1 <= limit <= 200:
            raise CoreError("limite deve ser um inteiro entre 1 e 200")
        with self.storage.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM eventos WHERE sequencia > ? ORDER BY sequencia LIMIT ?",
                (after, limit),
            ).fetchall()
        return [dict(row, dados=json.loads(row["dados"])) for row in rows]
