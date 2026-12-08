"""Worker determinístico: operações fixas sobre JSON, nunca interpreta comandos."""
import json
import ctypes
import os
import resource
import signal
import sys
import unicodedata


def process(payload):
    text = payload['texto']
    kind = payload['tipo']
    if kind == 'contagem':
        return {'palavras': len(text.split()), 'bytes_utf8': len(text.encode()), 'linhas': len(text.splitlines())}
    if kind == 'normalizacao':
        return {'texto': ' '.join(unicodedata.normalize('NFC', text).split())}
    raise ValueError('operação local não suportada')


if __name__ == '__main__':
    # Linux: refuse to process input if the owning parent already disappeared.
    parent = int(sys.argv[1])
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise SystemExit(70)
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(143))
    resource.setrlimit(resource.RLIMIT_CPU, (1, 1))
    resource.setrlimit(resource.RLIMIT_AS, (96 << 20, 96 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    raw = sys.stdin.buffer.read(49_153)
    if len(raw) > 49_152:
        raise ValueError('entrada local acima do limite')
    result = process(json.loads(raw))
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(json.dumps({'resultado': result, 'consumo': {
        'cpu_us': round((usage.ru_utime + usage.ru_stime) * 1_000_000),
        'rss_pico_kib': usage.ru_maxrss, 'tokens_modelo': 0, 'custo_microusd': 0,
    }}, ensure_ascii=False))
