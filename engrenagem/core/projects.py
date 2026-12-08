"""Cadastro local de projetos: não lê, escreve, nem executa seus arquivos."""
from pathlib import Path
from uuid import UUID, uuid4

from .config import CoreError
from .events import publish
from .storage import Storage


class Projects:
    def __init__(self, storage: Storage):
        self.storage = storage

    def add(self, name: str, path: Path) -> dict:
        name = name.strip()
        if not 1 <= len(name) <= 120 or not name.isprintable():
            raise CoreError("nome do projeto deve ter de 1 a 120 caracteres imprimíveis")
        canonical = path.resolve(strict=True)
        if not canonical.is_dir():
            raise CoreError("caminho do projeto deve ser um diretório existente")
        project = {"id": str(uuid4()), "nome": name, "caminho": str(canonical), "estado": "ativo"}
        with self.storage.transaction(write=True) as conn:
            if conn.execute("SELECT 1 FROM projetos WHERE caminho = ?", (str(canonical),)).fetchone():
                raise CoreError("caminho de projeto já cadastrado")
            conn.execute("INSERT INTO projetos(id, nome, caminho, estado) VALUES (:id, :nome, :caminho, :estado)",
                         project)
            publish(conn, "projeto.criado", project["id"], {"estado": "ativo"})
        return project

    def list(self) -> list[dict]:
        with self.storage.transaction() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM projetos ORDER BY nome, id")]

    def archive(self, project_id: str) -> dict:
        try:
            valid = str(UUID(project_id)) == project_id
        except ValueError:
            valid = False
        if not valid:
            raise CoreError("identificador deve ser um UUID canônico")
        with self.storage.transaction(write=True) as conn:
            row = conn.execute("SELECT * FROM projetos WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise CoreError("projeto não encontrado")
            if row["estado"] == "ativo":
                conn.execute("UPDATE projetos SET estado = 'arquivado' WHERE id = ?", (project_id,))
                publish(conn, "projeto.arquivado", project_id, {"estado": "arquivado"})
            return dict(row, estado="arquivado")
