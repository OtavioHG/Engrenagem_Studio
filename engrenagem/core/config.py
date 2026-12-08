"""Configuração local e limites de caminhos do espaço de trabalho."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import tomllib


class CoreError(ValueError):
    """Erro operacional apresentável ao usuário."""


def local_path(root: Path, relative: Path) -> Path:
    """Recusa links simbólicos e mantém o caminho no espaço confiável."""
    if relative.is_absolute() or ".." in relative.parts:
        raise CoreError("caminho deve permanecer na área local")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise CoreError("caminho local não pode conter links simbólicos")
    return path


def check_local_tree(workspace: Path, leaf: Path) -> None:
    """Exclui terceiros da cadeia de nomes usada pelo Studio."""
    uid = os.geteuid()
    for path in (*reversed(workspace.parents), workspace, leaf):
        try:
            props = path.lstat()
        except FileNotFoundError:
            if path == leaf:
                continue
            raise
        sticky_root_parent = path not in (workspace, leaf) and props.st_uid == 0 and props.st_mode & stat.S_ISVTX
        if (not stat.S_ISDIR(props.st_mode) or props.st_uid not in (uid, 0)
                or (props.st_mode & 0o022 and not sticky_root_parent)
                or (path in (workspace, leaf) and props.st_uid != uid)):
            raise CoreError('caminho local deve estar sob controle do operador')


@dataclass(frozen=True, slots=True)
class Settings:
    workspace: Path
    database: Path
    busy_timeout_ms: int
    config_file: Path | None

    @classmethod
    def load(cls, workspace: Path) -> "Settings":
        root = workspace.resolve(strict=True)
        if not root.is_dir():
            raise CoreError("espaço de trabalho deve ser um diretório")
        config = local_path(root, Path("config/studio.toml"))
        check_local_tree(root, config.parent)
        settings = {}
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            fd = os.open(config, flags)
        except FileNotFoundError:
            loaded = None
        else:
            loaded = config
            with os.fdopen(fd, 'rb') as file:
                props = os.fstat(file.fileno())
                if (not stat.S_ISREG(props.st_mode) or props.st_nlink != 1 or props.st_uid != os.geteuid()
                        or props.st_mode & 0o022):
                    raise CoreError('config/studio.toml deve ser um arquivo regular sob controle do operador')
                raw = file.read(16_385)
            if len(raw) > 16_384:
                raise CoreError("configuração excede 16 KiB")
            try:
                document = tomllib.loads(raw.decode("utf-8"))
            except (ValueError, RecursionError) as exc:
                raise CoreError("TOML inválido em config/studio.toml") from exc
            settings = document.get("studio", {})
            if (document.keys() - {"studio"} or not isinstance(settings, dict)
                    or settings.keys() - {"banco", "espera_banco_ms"}):
                raise CoreError("campo não reconhecido na configuração")
        raw_path = settings.get("banco", "data/studio.sqlite3")
        if not isinstance(raw_path, str) or any(ord(c) < 32 for c in raw_path):
            raise CoreError("caminho do banco inválido")
        relative = Path(raw_path)
        if (len(relative.parts) != 2 or relative.parts[0] != "data"
                or relative.suffix != ".sqlite3"):
            raise CoreError("caminho do banco deve ser data/<nome>.sqlite3")
        timeout = settings.get("espera_banco_ms", 2500)
        if type(timeout) is not int or not 1 <= timeout <= 10_000:
            raise CoreError("espera_banco_ms deve ser um inteiro de 1 a 10000")
        return cls(root, local_path(root, relative), timeout, loaded)
