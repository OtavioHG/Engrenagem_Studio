"""Worker fixo, carregado apenas no sandbox do laboratório Linux."""
import hashlib
import json
import os
import platform
import random
import resource
import socket
import statistics
import sys
from pathlib import Path
from time import monotonic_ns, process_time_ns


def main():
    wall = monotonic_ns()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_AS, (192 << 20, 192 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 20, 1 << 20))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    samples, count, seed = map(int, sys.argv[1:])
    if (socket.if_nameindex() != [(1, 'lo')] or os.getcwd() != '/lab'
            or any(Path(p).exists() for p in ('/home', '/run/media', '/workspace', '/etc/passwd', '/dev/dri'))):
        raise RuntimeError('fronteira de isolamento inesperada')
    rng = random.Random(seed)
    numbers = [rng.randrange(1 << 28) for _ in range(count)]
    expected = sorted(numbers)
    private = Path('entrada.json')
    private.write_text(json.dumps(numbers), encoding='ascii')
    results = {}
    for name, algorithm in (('sorted', lambda: sorted(numbers)), ('list.sort', lambda: sort_copy(numbers))):
        elapsed, cpu = [], []
        errors = 0
        for _ in range(samples):
            start, used = monotonic_ns(), process_time_ns()
            output = algorithm()
            cpu.append(process_time_ns() - used)
            elapsed.append(monotonic_ns() - start)
            errors += int(output != expected)
        results[name] = {'latencia_ns': elapsed, 'mediana_ns': statistics.median(elapsed), 'cpu_ns': cpu,
                         'erros': errors, 'taxa_erros': errors / samples}
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(json.dumps({'amostras_ok': samples - max(x['erros'] for x in results.values()), 'checksum': hashlib.sha256(
        json.dumps(expected).encode()).hexdigest(), 'armazenamento_bytes': private.stat().st_size,
        'rss_pico_kib': usage.ru_maxrss, 'vram_kib': None, 'tempo_ns': monotonic_ns() - wall,
        'comparacao': results, 'ambiente': {'kernel': platform.release(), 'arquitetura': platform.machine(),
        'python': platform.python_version(), 'cpus_acessiveis': len(os.sched_getaffinity(0))},
        'dependencias': ['stdlib Python', 'Bubblewrap externo'], 'isolamento': 'namespace_sem_egress'}, allow_nan=False))


def sort_copy(values):
    copied = list(values)
    copied.sort()
    return copied


if __name__ == '__main__':
    main()
