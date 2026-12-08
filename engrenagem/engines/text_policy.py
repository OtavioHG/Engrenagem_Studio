"""Política local para entrada textual e consultas de conhecimento."""
import re
import unicodedata

from ..core.config import CoreError

SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{12,})\b|"
    r"\b(?:[a-z0-9_-]*(?:password|passwd|senha|secret|token|api[_-]?key|access[_-]?key))"
    r"[\"']?\s*[:=]\s*[\"']?\s*[^\s\"'`,;<>]{6,}|"
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}|://[^\s/@:]+:[^\s/@]+@", re.IGNORECASE,
)
LEXEME = re.compile(r"[^\W_]+", re.UNICODE)


def sensitive(text: str) -> bool:
    return bool(SECRET.search(text))


def checked(text: str, maximum: int, label: str, *, multiline=False) -> str:
    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > maximum:
        raise CoreError(f"{label} vazio ou acima de {maximum} bytes")
    if any(not ch.isprintable() and not (multiline and ch in "\r\n\t") for ch in text):
        raise CoreError(f"{label} contém caracteres de controle")
    if sensitive(text):
        raise CoreError("conteúdo potencialmente sensível recusado")
    return text


def folded(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def index_text(text: str) -> str:
    return ' '.join(LEXEME.findall(folded(text)))


def terms(text: str) -> tuple[str, ...]:
    checked(text, 256, "consulta")
    tokens = tuple(dict.fromkeys(LEXEME.findall(folded(text))))
    if not 1 <= len(tokens) <= 12:
        raise CoreError("consulta deve conter de 1 a 12 termos")
    return tokens


def matcher(conn, tokens) -> None:
    wanted = frozenset(tokens)
    conn.create_function("engrenagem_casa", 1,
                         lambda text: int(wanted.issubset(LEXEME.findall(folded(text)))), deterministic=True)


def match_text(tokens) -> str:
    # Apenas letras/dígitos normalizados; o usuário não fornece operadores FTS.
    return " AND ".join('"' + token + '"' for token in tokens)


def limit_of(limit: int, maximum: int = 100) -> int:
    if type(limit) is not int or not 1 <= limit <= maximum:
        raise CoreError(f"limite deve ser um inteiro de 1 a {maximum}")
    return limit
