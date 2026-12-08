"""Ensaio WAL: somente workspaces artificiais dentro de TMPDIR."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier

ROOT = Path(__file__).resolve().parents[1]


def cli(workspace, *args):
    result = subprocess.run([sys.executable, '-B', '-m', 'engrenagem', '--workspace', str(workspace), *args],
                            cwd=ROOT, capture_output=True, encoding='utf-8', check=True, timeout=10)
    return json.loads(result.stdout)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def auxiliary(path):
    return sorted(p.name for p in path.parent.iterdir() if p.name != path.name)


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def fixture(area, name, *, wal=True):
    workspace = area / name
    workspace.mkdir()
    path = Path(cli(workspace, 'init')['caminho']).resolve(strict=True)
    expected = workspace / 'data/studio.sqlite3'
    require(path == expected and area in path.parents, 'banco deve ser a fixture recém-criada')
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as connection:
        if wal:
            require(connection.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal', 'modo WAL')
        require(connection.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'integridade inicial')
    require(not auxiliary(path), 'fixture começa sem auxiliares')
    return workspace, path


def check_readers(area):
    wal_files = ['studio.sqlite3-shm', 'studio.sqlite3-wal']
    for name, command, is_wal in [('delete', 'diagnostico', False), ('wal_status', 'diagnostico', True),
                                  ('wal_init', 'init', True)]:
        workspace, path = fixture(area, name, wal=is_wal)
        before = digest(path)
        report = cli(workspace, command)
        status = report['banco'] if command == 'diagnostico' else report
        after, aux = digest(path), auxiliary(path)
        require(before == after and status['estado'] == 'pronto', name)
        require(aux == (wal_files if is_wal else []), name + ': auxiliares divergentes')
        print(json.dumps({'cenario': name, 'antes': before, 'depois': after, 'aux_antes': [], 'aux_depois': aux}))

    workspace, path = fixture(area, 'wal_concorrente')
    before = digest(path)
    barrier = Barrier(8)

    def reader(index):
        barrier.wait(timeout=5)
        if index % 2 == 0:
            return cli(workspace, 'diagnostico')['banco']['estado']
        return cli(workspace, 'init')['estado']

    with ThreadPoolExecutor(max_workers=8) as workers:
        ready = list(workers.map(reader, range(8)))
    after, aux = digest(path), auxiliary(path)
    require(ready == ['pronto'] * 8 and before == after and aux == wal_files, 'leitores concorrentes')
    print(json.dumps({'cenario': 'wal_concorrente', 'leitores': len(ready), 'antes': before,
                      'depois': after, 'aux_antes': [], 'aux_depois': aux}))

    workspace, path = fixture(area, 'wal_leitor_escritor')
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, isolation_level=None)) as writer:
        writer.execute('BEGIN IMMEDIATE')
        writer.execute("INSERT INTO modulos VALUES ('fixture-wal', '1.0.0', '[]')")
        before, aux_before = digest(path), auxiliary(path)
        with ThreadPoolExecutor(max_workers=4) as workers:
            rows = list(workers.map(lambda _: cli(workspace, 'modulos', 'listar'), range(4)))
        after, aux_after = digest(path), auxiliary(path)
        require(rows == [[]] * 4 and before == after and aux_after == wal_files, 'leitores não veem gravação pendente')
        writer.rollback()
    require(cli(workspace, 'modulos', 'listar') == [], 'rollback do escritor')
    print(json.dumps({'cenario': 'wal_leitor_escritor', 'leitores': len(rows), 'antes': before,
                      'depois': after, 'aux_antes': aux_before, 'aux_depois': aux_after, 'rollback': 'ok'}))


if __name__ == '__main__':
    scratch = Path(os.environ['TMPDIR']).resolve(strict=True)
    require(scratch.is_dir() and scratch != ROOT and ROOT not in scratch.parents and scratch not in ROOT.parents,
            'TMPDIR deve estar fora da árvore do projeto')
    print(f'Python {platform.python_version()} / SQLite {sqlite3.sqlite_version} / {platform.system()}')
    with TemporaryDirectory(prefix='engrenagem-wal-', dir=scratch) as temporary:
        check_readers(Path(temporary).resolve(strict=True))
