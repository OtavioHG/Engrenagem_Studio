"""Benchmark determinístico das duas estratégias de busca em árvores descartáveis."""
import argparse
import json
import os
from pathlib import Path
import platform
import select
import sqlite3
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]


def command(workspace, *args):
    begin = perf_counter_ns()
    child = subprocess.Popen([sys.executable, '-B', '-m', 'engrenagem', '--workspace', str(workspace), *args],
                             cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # Cada processo CLI é acompanhado individualmente; medir depois de reaped via wait4.
    assert child.stdout is not None and child.stderr is not None

    streams = {child.stdout: bytearray(), child.stderr: bytearray()}
    buffers = dict(streams)
    while streams:
        elapsed = (perf_counter_ns() - begin) / 1e9
        ready, _, _ = select.select(list(streams), [], [], max(0, 45 - elapsed))
        if not ready:
            child.kill()
            child.wait()
            raise RuntimeError('CLI excedeu limite do benchmark')
        for stream in ready:
            data = os.read(stream.fileno(), 32768)
            if data:
                streams[stream].extend(data)
            else:
                stream.close()
                streams.pop(stream)
    _, status, usage = os.wait4(child.pid, 0)
    child.returncode = os.waitstatus_to_exitcode(status)
    if child.returncode:
        raise RuntimeError(buffers[child.stderr].decode('utf-8', 'replace'))
    elapsed = (perf_counter_ns() - begin) / 1e6
    return json.loads(buffers[child.stdout]), {'ms': round(elapsed, 3), 'cpu_ms': round(1000 * (usage.ru_utime + usage.ru_stime), 3),
                                                'rss_pico_kib': usage.ru_maxrss}


def build(root, size):
    root.mkdir()
    total = 0
    for i in range(size):
        directory = root / f'grupo{i % 10}'
        directory.mkdir(exist_ok=True)
        lines = [f'"""Módulo sintético de moagem número {i}."""\nimport math\n\n']
        lines += [f'def func_{j}(value):\n    """Calcula uma métrica do lote {i}, sequência {j}."""\n    return math.floor(value + {i + j})\n\n'
                  for j in range(14)]
        data = ''.join(lines).encode('utf-8')
        (directory / f'mod_{i:04}.py').write_bytes(data)
        total += len(data)
    return total


def run_sample(area, mode, size):
    area.mkdir()
    source = area / 'projeto'
    source_bytes = build(source, size)
    init, _ = command(area, 'init')
    migration, _ = command(area, 'migrar-conhecimento', *(['--sem-fts'] if mode == 'textual' else []))
    if migration['busca'] != mode:
        raise RuntimeError(f'modo {mode} indisponível no runtime')
    project, _ = command(area, 'projetos', 'adicionar', 'Sintético', str(source))
    db = Path(init['caminho'])
    samples = {}
    indexed, stats = command(area, 'contexto', project['id'], 'indexar')
    assert indexed['atualizados'] == size
    samples['inicial'] = dict(stats, **indexed, sqlite_bytes=db.stat().st_size)
    indexed, stats = command(area, 'contexto', project['id'], 'indexar')
    assert indexed['inalterados'] == size and indexed['atualizados'] == 0
    samples['cache'] = dict(stats, **indexed, sqlite_bytes=db.stat().st_size)
    edited = source / 'grupo0/mod_0000.py'
    edited.write_bytes(edited.read_bytes() + b'\n# rotor dedicado\n')
    indexed, stats = command(area, 'contexto', project['id'], 'indexar')
    assert indexed['atualizados'] == 1 and indexed['inalterados'] == size - 1
    samples['incremental'] = dict(stats, **indexed, sqlite_bytes=db.stat().st_size)
    matches, stats = command(area, 'contexto', project['id'], 'buscar', 'rotor', '--tokens', '2048')
    assert any('rotor' in row['texto'] for row in matches['trechos'])
    samples['busca'] = dict(stats, trechos=len(matches['trechos']), uso=matches['uso_estimado'], sqlite_bytes=db.stat().st_size)
    for values in samples.values():
        values.pop('projeto', None)
    return {'modo': mode, 'arquivos': size, 'bytes_fonte': source_bytes, 'amostras': samples}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--arquivos', type=int, default=240)
    cli.add_argument('--repeticoes', type=int, default=3)
    args = cli.parse_args()
    if not 1 <= args.arquivos <= 2000 or not 1 <= args.repeticoes <= 10:
        cli.error('limites: 1–2000 arquivos, 1–10 repetições')
    scratch = Path(os.environ['TMPDIR']).resolve(strict=True)
    if scratch == ROOT or ROOT in scratch.parents or scratch in ROOT.parents:
        cli.error('TMPDIR deve estar separado da raiz do projeto')
    print(json.dumps({'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                      'sistema': platform.system(), 'repeticoes': args.repeticoes}), flush=True)
    with TemporaryDirectory(prefix='engrenagem-benchmark-', dir=scratch) as name:
        area = Path(name)
        runs = []
        for n in range(args.repeticoes):
            for mode in (('fts5', 'textual') if n % 2 == 0 else ('textual', 'fts5')):
                result = run_sample(area / f'{mode}-{n}', mode, args.arquivos)
                runs.append(result)
                print(json.dumps(result), flush=True)
    for mode in ('fts5', 'textual'):
        samples = [run['amostras'] for run in runs if run['modo'] == mode]
        summary = {stage: {measure: median([run[stage][measure] for run in samples])
                           for measure in ('ms', 'cpu_ms', 'rss_pico_kib', 'sqlite_bytes')}
                   for stage in ('inicial', 'cache', 'incremental', 'busca')}
        print(json.dumps({'modo': mode, 'medianas': summary}))


if __name__ == '__main__':
    main()
