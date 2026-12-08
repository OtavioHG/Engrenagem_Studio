"""Abertura, ownership e transações do banco local."""
from contextlib import contextmanager
import ctypes
import errno
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Iterator

from .config import CoreError, Settings, check_local_tree, local_path

APPLICATION_ID = 0x454E4753  # ENGS
SCHEMA_VERSION = 1
SCHEMA = {
    "projetos": """CREATE TABLE projetos (
        id TEXT PRIMARY KEY NOT NULL,
        nome TEXT NOT NULL,
        caminho TEXT NOT NULL UNIQUE,
        estado TEXT NOT NULL CHECK (estado IN ('ativo', 'arquivado'))
    )""",
    "eventos": """CREATE TABLE eventos (
        sequencia INTEGER PRIMARY KEY,
        tipo TEXT NOT NULL,
        entidade_id TEXT NOT NULL,
        registrado_em TEXT NOT NULL,
        dados TEXT NOT NULL
    )""",
    "modulos": """CREATE TABLE modulos (
        id TEXT PRIMARY KEY NOT NULL,
        versao TEXT NOT NULL,
        capacidades TEXT NOT NULL
    )""",
}
SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _sync_dir(path):
    fd = os.open(path, DIRECTORY_FLAGS)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _recovery_header_matches(db):
    # Abrir e fechar o inode neste processo cancelaria locks POSIX de outras conexões locais.
    probe = """import os, sys
with os.fdopen(os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as db:
    header = db.read(100)
sys.exit(0 if len(header) == 100 and header.startswith(b'SQLite format 3\\0')
         and int.from_bytes(header[60:64], 'big') == int(sys.argv[2])
         and int.from_bytes(header[68:72], 'big') == int(sys.argv[3]) else 1)
"""
    try:
        completed = subprocess.run([sys.executable, '-ISB', '-c', probe, str(db), str(SCHEMA_VERSION),
                                    str(APPLICATION_ID)], env={}, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)
    except subprocess.TimeoutExpired:
        return False
    return completed.returncode == 0


def _publish_new(source: Path, target: Path) -> None:
    """Publica um arquivo completo sem substituir o destino (Linux)."""
    try:
        renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as exc:
        raise CoreError("inicialização atômica requer renameat2 no Linux") from exc
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                         ctypes.c_char_p, ctypes.c_uint)
    renameat2.restype = ctypes.c_int
    at_fdcwd, rename_noreplace = -100, 1
    if renameat2(at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(target), rename_noreplace):
        code = ctypes.get_errno()
        if code in {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP}:
            raise CoreError("sistema de arquivos não oferece publicação atômica sem substituição")
        raise OSError(code, os.strerror(code))


class Storage:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _path(self) -> Path:
        db = self.settings.database
        check_local_tree(self.settings.workspace, db.parent)
        for suffix in ("", *SIDECAR_SUFFIXES):
            path = local_path(self.settings.workspace, Path("data") / (db.name + suffix))
            try:
                props = path.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(props.st_mode) or props.st_nlink != 1:
                raise CoreError("arquivos SQLite devem ser regulares e sem links múltiplos")
            if props.st_uid != os.geteuid() or props.st_mode & 0o022:
                raise CoreError("arquivos SQLite devem estar sob controle do operador local")
        return db

    @contextmanager
    def _connect(self, db: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        mode = "rw" if write else "ro"
        connection = sqlite3.connect(db.as_uri() + "?mode=" + mode, uri=True,
                                     timeout=self.settings.busy_timeout_ms / 1000,
                                     isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA trusted_schema = OFF")
            if write:
                connection.execute("PRAGMA synchronous = EXTRA")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _version(conn: sqlite3.Connection) -> int:
        owner = conn.execute("PRAGMA application_id").fetchone()[0]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if owner != APPLICATION_ID:
            raise CoreError("banco não pertence ao Engrenagem Studio")
        if version != SCHEMA_VERSION:
            raise CoreError(f"versão de esquema SQLite não suportada: {version}")
        for name, expected in SCHEMA.items():
            actual = conn.execute("SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = ?",
                                  (name,)).fetchone()
            if actual is None or actual[0] != expected:
                raise CoreError(f"esquema SQLite incompleto ou incompatível: {name}")
        return version

    def init(self) -> dict:
        db = self._path()
        def confirm():
            result = self.status()
            _sync_dir(db.parent)
            _sync_dir(self.settings.workspace)
            return result

        if db.exists():
            return confirm()
        if any(db.with_name(db.name + suffix).exists() for suffix in SIDECAR_SUFFIXES):
            # Evita confundir um journal anterior com o do banco recém-criado.
            if db.exists():
                return confirm()
            raise CoreError("arquivo auxiliar SQLite sem banco; preserve-o para diagnóstico")
        try:
            db.parent.mkdir(mode=0o700)
        except FileExistsError:
            pass
        else:
            db.parent.chmod(0o700)
        check_local_tree(self.settings.workspace, db.parent)
        with TemporaryDirectory(prefix=".genesis-", dir=db.parent) as temporary:
            stage = Path(temporary)
            stage.chmod(0o700)
            staged = stage / db.name
            staged.touch(mode=0o600, exist_ok=False)
            staged.chmod(0o600)
            with self._connect(staged, write=True) as conn:
                for statement in SCHEMA.values():
                    conn.execute(statement)
                conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                self._version(conn)
            try:
                _publish_new(staged, db)
            except FileExistsError:
                pass  # Outro processo ganhou a disputa; conferir o destino em leitura.
        return confirm()

    def status(self) -> dict:
        db = self._path()
        if not db.exists():
            return {"caminho": str(db), "estado": "nao_inicializado"}
        with self._connect(db) as conn:
            version = self._version(conn)
        return {"caminho": str(db), "estado": "pronto", "esquema": version}

    @contextmanager
    def transaction(self, *, write: bool = False, recover_hot: bool = False) -> Iterator[sqlite3.Connection]:
        db = self._path()
        if not db.exists():
            raise CoreError("banco não inicializado; execute init")
        if write:
            try:
                with self._connect(db) as conn:
                    self._version(conn)
            except sqlite3.OperationalError as exc:
                if not recover_hot or getattr(exc, 'sqlite_errorcode', None) != sqlite3.SQLITE_READONLY_ROLLBACK:
                    raise
                # Um rollback journal quente exige abertura gravável. Checa identificação sem
                # ignorar o sidecar nem abrir mutações da aplicação antes de validar o esquema.
                if not _recovery_header_matches(db):
                    raise CoreError('banco não identificado para recuperação do rollback') from exc
        with self._connect(db, write=write) as conn:
            self._version(conn)
            yield conn
