"""Mede a fila local em workspaces descartáveis; não invoca provedores."""

import json
import os
from pathlib import Path
import platform
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory

from .phase02 import ROOT, command


def sample(workspace, width):
    workspace.mkdir()
    init, _ = command(workspace, 'init')
    command(workspace, 'agentes', 'migrar')
    command(workspace, 'agentes', 'registrar', 'texto', 'local-texto', 'contagem')
    project, _ = command(workspace, 'projetos', 'adicionar', 'Sintético', str(workspace))
    # A entrada da CLI vem de stdin; preparar pela API local, medir execução pela CLI real.
    from engrenagem.core.config import Settings
    from engrenagem.core.storage import Storage
    from engrenagem.engines.agents import AgentEngine
    engine = AgentEngine(Storage(Settings.load(workspace)))
    for _ in range(4):
        record = engine.enqueue(project['id'], 'contagem', 'engrenagem ' * 400)
        engine.checkpoint(project['id'], record['id'], 'aprovar')
    complete = []
    runs = []
    for _ in range(4 // width):
        result, metrics = command(workspace, 'agentes', 'executar', project['id'], '--paralelo', str(width))
        runs.append(metrics)
        complete.extend(result['processadas'])
    assert len(complete) == 4 and all(x['estado'] == 'concluida' and x['resultado']['palavras'] == 400 for x in complete)
    return {'paralelo': width, 'tarefas': 4, 'tempo_ms': round(sum(x['ms'] for x in runs), 3),
            'cpu_cli_ms': round(sum(x['cpu_ms'] for x in runs), 3),
            'rss_cli_kib': max(x['rss_pico_kib'] for x in runs), 'sqlite_bytes': Path(init['caminho']).stat().st_size,
            'duracao_worker_mediana_ms': median(x['duracao'] for x in complete)}


def main():
    scratch = Path(os.environ['TMPDIR']).resolve(strict=True)
    if scratch == ROOT or ROOT in scratch.parents or scratch in ROOT.parents:
        raise RuntimeError('TMPDIR deve estar separado da raiz do projeto')
    print(json.dumps({'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version, 'repeticoes': 3}))
    with TemporaryDirectory(prefix='engrenagem-agent-bench-', dir=scratch) as directory:
        root = Path(directory)
        samples = []
        for n in range(3):
            for width in ((1, 4) if n % 2 == 0 else (4, 1)):
                run = sample(root / f'{n}-{width}', width)
                samples.append(run)
                print(json.dumps(run))
    for width in (1, 4):
        rows = [x for x in samples if x['paralelo'] == width]
        summary = {key: median(x[key] for x in rows) for key in rows[0] if key not in {'paralelo', 'tarefas'}}
        print(json.dumps({'paralelo': width, 'medianas': summary}))


if __name__ == '__main__':
    main()
