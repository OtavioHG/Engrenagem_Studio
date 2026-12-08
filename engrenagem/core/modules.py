"""Registro declarativo de módulos; não carrega nem concede capacidades."""
import json
import re

from .config import CoreError
from .events import publish
from .storage import Storage

IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{0,47}")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
CAPABILITY = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")


def manifest(identifier: str, version: str, capabilities: list[str]) -> dict:
    return {"id": identifier, "versao": version, "capacidades": capabilities, "modo": "somente_metadados"}


class Modules:
    def __init__(self, storage: Storage):
        self.storage = storage

    def register(self, identifier: str, version: str, capabilities: list[str]) -> dict:
        if not IDENTIFIER.fullmatch(identifier):
            raise CoreError("id de módulo inválido")
        if not VERSION.fullmatch(version):
            raise CoreError("versão do módulo deve ser numérica: X.Y.Z")
        if len(capabilities) > 32 or any(len(cap) > 64 or not CAPABILITY.fullmatch(cap) for cap in capabilities):
            raise CoreError("capacidade inválida; use nomes como contexto.leitura (até 32 capacidades)")
        caps = sorted(set(capabilities))
        with self.storage.transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM modulos WHERE id = ?", (identifier,)).fetchone():
                raise CoreError("id de módulo já registrado")
            conn.execute("INSERT INTO modulos(id, versao, capacidades) VALUES (?, ?, ?)",
                         (identifier, version, json.dumps(caps)))
            publish(conn, "modulo.registrado", identifier, {"versao": version})
        return manifest(identifier, version, caps)

    def list(self) -> list[dict]:
        with self.storage.transaction() as conn:
            rows = conn.execute("SELECT id, versao, capacidades FROM modulos ORDER BY id").fetchall()
        return [manifest(row["id"], row["versao"], json.loads(row["capacidades"])) for row in rows]
