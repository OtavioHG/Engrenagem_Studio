"""Leitura defensiva e análise estática limitada de arquivos locais no Linux."""
import ast
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import re
import stat

from ..core.config import CoreError
from .text_policy import sensitive

FILE_LIMIT = 96 * 1024
TREE_BYTES = 24 * 1024 * 1024
TREE_ENTRIES = 20_000
DEPTH_LIMIT = 24
PATH_LIMIT = 4096
ALLOWED = frozenset(".py .md .rst .txt .toml .json .yaml .yml .js .jsx .ts .tsx .css .html .sql .rs .go .java .c .h .cpp".split())
BLOCK_NAMES = frozenset("data evidence node_modules vendor dist build target cache __pycache__ logs private backups fixtures-secrets venv site-packages".split())
BLOCK_WORDS = re.compile(r"(?:^|[._ -])(?:secrets?|credentials?|credenciais?|tokens?|passwords?|senhas?|id_rsa|id_ed25519|keys?|vault|kubeconfig|netrc)(?:$|[._ -])", re.I)
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def denied(name: str) -> bool:
    low = name.casefold()
    return (low.startswith('.') or low in BLOCK_NAMES or bool(BLOCK_WORDS.search(low))
            or not name.isprintable() or '\\' in name or sensitive(name))


def subtree(value: str | None) -> str:
    if value is None or value == '.':
        return ''
    value = value.rstrip('/')
    path = PurePosixPath(value)
    if (not value or path.is_absolute() or path.as_posix() != value or '..' in path.parts
            or any(denied(x) for x in path.parts) or len(value.encode()) > 512):
        raise CoreError("pasta de contexto deve ser relativa ao projeto, sem caminhos sensíveis")
    return value + '/'


@contextmanager
def open_root(path: Path, workspace: Path):
    if not path.is_absolute() or path == Path('/') or '..' in path.parts:
        raise CoreError("raiz de indexação inválida")
    home = Path.home().resolve()
    if path == home or path in home.parents:
        raise CoreError("indexação exige um projeto delimitado, não a pasta pessoal ou um ancestral")
    # O diretório scratch do Hermes é a infraestrutura comum dos ensaios,
    # não parte do projeto selecionado. Só o prefixo exato pode ser omitido.
    scratch = home / '.hermes/cache/scratch'
    checked_parts = (path.relative_to(scratch).parts
                     if scratch in workspace.parents and (path == workspace or workspace in path.parents)
                     else path.parts[1:])
    if path.parts[1] in {'etc', 'proc', 'sys', 'dev', 'root'} or any(denied(part) for part in checked_parts):
        raise CoreError("a raiz está em um caminho excluído pela política de indexação")
    fd = os.open('/', DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@dataclass(frozen=True)
class File:
    path: str
    digest: str
    size: int
    text: str | None


class Traverse:
    def __init__(self, previous: dict, maximum: int, excluded: Path | None):
        self.previous = previous
        self.maximum = maximum
        self.excluded = excluded
        self.visited = self.skipped = self.read_bytes = self.files = 0

    def read(self, parent, name, relative, initial):
        fd = os.open(name, FILE_FLAGS, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            def identity(props):
                return (props.st_dev, props.st_ino, props.st_mode, props.st_nlink,
                        props.st_size, props.st_mtime_ns, props.st_ctime_ns)
            if not stat.S_ISREG(before.st_mode) or identity(initial) != identity(before):
                raise CoreError("arquivo mudou durante a indexação; execute novamente")
            data = stream.read(FILE_LIMIT + 1)
            if identity(os.fstat(stream.fileno())) != identity(before):
                raise CoreError("arquivo mudou durante a leitura; execute novamente")
        self.read_bytes += len(data)
        if self.read_bytes > TREE_BYTES:
            raise CoreError("limite de bytes da indexação excedido; índice anterior preservado")
        if len(data) > FILE_LIMIT:
            return None
        digest = sha256(data).hexdigest()
        if self.previous.get(relative) == digest:
            return File(relative, digest, len(data), None)
        try:
            text = data.decode('utf-8')
        except UnicodeError:
            return None
        if not text.strip() or sensitive(text) or any(not ch.isprintable() and ch not in '\n\r\t' for ch in text):
            return None
        return File(relative, digest, len(data), text)

    def walk(self, root, parent, device, relative='', depth=0):
        if depth > DEPTH_LIMIT:
            raise CoreError("profundidade máxima de indexação excedida")
        with os.scandir(parent) as entries:
            for entry in entries:
                self.visited += 1
                if self.visited > TREE_ENTRIES:
                    raise CoreError("limite de entradas da indexação excedido")
                name = entry.name
                path = relative + name
                if denied(name) or (self.excluded is not None and root / path == self.excluded):
                    self.skipped += 1
                    continue
                if len(path.encode()) > PATH_LIMIT:
                    raise CoreError("caminho relativo acima de 4096 bytes; índice anterior preservado")
                info = entry.stat(follow_symlinks=False)
                if info.st_dev != device:
                    self.skipped += 1
                    continue
                if stat.S_ISDIR(info.st_mode):
                    child = os.open(name, DIR_FLAGS, dir_fd=parent)
                    try:
                        child_info = os.fstat(child)
                        if (child_info.st_dev, child_info.st_ino) != (info.st_dev, info.st_ino):
                            raise CoreError("diretório mudou durante a indexação; execute novamente")
                        yield from self.walk(root, child, device, path + '/', depth + 1)
                    finally:
                        os.close(child)
                    continue
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > FILE_LIMIT
                        or Path(name).suffix.casefold() not in ALLOWED):
                    self.skipped += 1
                    continue
                self.files += 1
                if self.files > self.maximum:
                    raise CoreError("limite de arquivos excedido; índice anterior preservado")
                result = self.read(parent, name, path, info)
                if result is None:
                    self.skipped += 1
                else:
                    yield result


def analyze(path: str, text: str) -> tuple[list[dict], list[str]]:
    suffix = Path(path).suffix.casefold()
    if suffix in {'.md', '.rst'}:
        return ([{"nome": line.lstrip('#').strip()[:160], "tipo": "secao", "linha": i}
                 for i, line in enumerate(text.splitlines(), 1) if re.match(r'^#{1,6} \S', line)][:256], [])
    if suffix != '.py':
        return [], []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return [], []
    symbols, dependencies = [], set()
    stack: list[tuple[ast.AST, tuple[str, ...]]] = [(tree, ())]
    while stack:
        node, parents = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            parents = (*parents, node.name)
            if len(symbols) < 256:
                symbols.append({"nome": '.'.join(parents)[:256], "linha": node.lineno,
                                "tipo": "classe" if isinstance(node, ast.ClassDef) else "funcao"})
        if isinstance(node, ast.Import):
            dependencies.update(x.name[:256] for x in node.names)
        if isinstance(node, ast.ImportFrom):
            dependencies.add(('.' * node.level + (node.module or ''))[:256])
        stack.extend((child, parents) for child in reversed(list(ast.iter_child_nodes(node))))
    return symbols, sorted(dependencies)[:256]


def _segments(line):
    width = 480 if line.isascii() else 255
    position = 0
    while len(line) - position > width:
        end = position + width
        # Recua até o início da palavra que cruza a borda. Palavras maiores
        # que o segmento necessariamente são divididas.
        edge = end
        if line[end].isalnum():
            while edge > position and line[edge - 1].isalnum():
                edge -= 1
        if edge > position:
            end = edge
        yield line[position:end]
        position = end
    yield line[position:]


def chunks(text: str):
    """Limita cada trecho; preserva a linha de início para navegação."""
    block, size, start = [], 0, 1
    for lineno, line in enumerate(text.splitlines(), 1):
        for segment in _segments(line):
            cost = len(segment.encode()) + 1
            if block and size + cost > 1024:
                value = '\n'.join(block)
                if value.strip():
                    yield start, value
                block, size = [], 0
            if not block:
                start = lineno
            block.append(segment)
            size += cost
    value = '\n'.join(block)
    if value.strip():
        yield start, value
