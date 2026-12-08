"""Mede o Studio em fixtures locais, sem executar software importado."""
import json
import os
from pathlib import Path
import platform
import resource
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

from .phase02 import build, command
from engrenagem.core.config import Settings
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines import knowledge_schema, tie_catalog, tie_lab
from engrenagem.engines.context import Context
from engrenagem.engines.memory import Memory
from engrenagem.studio import create_server
from engrenagem.studio_data import dispatch


def timed(fn):
    start, cpu = perf_counter_ns(), process_time_ns()
    value = fn()
    return value, dict(ms=round((perf_counter_ns() - start) / 1e6, 3),
                       cpu_ms=round((process_time_ns() - cpu) / 1e6, 3))


def sample(area, size, projects, memory):
    folder = area / 'fonte'
    source_bytes = build(folder, size)
    storage = Storage(Settings.load(area))
    storage.init()
    knowledge_schema.migrate(storage)
    root = Projects(storage).add('Benchmark local', folder)['id']
    for i in range(projects - 1):
        extra = area / f'projeto-{i}'
        extra.mkdir()
        Projects(storage).add(f'Projeto sintético {i}', extra)
    notes, context = Memory(storage, root), Context(storage, root)
    for i in range(memory):
        notes.save('decisao', f'Moagem {i}', 'benchmark', f'Rotor métrico número {i}.')
    index, initial = timed(context.index)
    cached, unchanged = timed(context.index)
    found, search = timed(lambda: notes.search('rotor', limit=16))
    loaded, project_list = timed(lambda: dispatch(storage, 'projetos', {}, False))
    if index['atualizados'] != size or cached['inalterados'] != size or len(found['resultados']) != 16 or len(loaded) != projects:
        raise RuntimeError('resultados fora da carga definida')
    def server_start():
        with create_server(area, port=0):
            pass
    _, studio_start = timed(server_start)
    _, cli = command(area, 'projetos', 'listar')
    return dict(arquivos=size, bytes_fonte=source_bytes, notas=memory, projetos=projects,
                indice_inicial=initial, indice_sem_mudanca=unchanged, pesquisa_memoria=search,
                lista_projetos=project_list, servidor_local=studio_start, cli_fria=cli)


def main():
    print(json.dumps(dict(kernel=platform.release(), arquitetura=platform.machine(), python=platform.python_version(),
                          sqlite=sqlite3.sqlite_version, cpus=len(os.sched_getaffinity(0)), repeticoes=3)))
    for size, projects, memory in ((40, 3, 32), (800, 100, 500)):
        rows = []
        for _ in range(3):
            with TemporaryDirectory(prefix='bench07-') as private:
                rows.append(sample(Path(private), size, projects, memory))
                print(json.dumps(dict(amostra=rows[-1])), flush=True)
        metrics = {key: {metric: median(row[key][metric] for row in rows) for metric in block}
                   for key, block in rows[0].items() if isinstance(block, dict)}
        print(json.dumps(dict(arquivos=size, medianas=metrics)), flush=True)
    print(json.dumps(dict(rss_max_harness_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
    with TemporaryDirectory(prefix='tie07-') as private:
        area = Path(private)
        store = Storage(Settings.load(area))
        store.init()
        tie_catalog.migrate(store)
        source = area / 'fonte'
        source.mkdir()
        project = Projects(store).add('Receita fixa de controle TIE', source)['id']
        plan = tie_lab.plan(store, project, 'ordenacao', 5, 4096, 42)
        tie_lab.approve(store, project, plan['id'], plan['sha256'])
        result = tie_lab.execute(store, project, plan['id'])
        print(json.dumps(dict(tie=result), ensure_ascii=False))
        if result['estado'] != 'concluido':
            raise RuntimeError('controle TIE não concluído')


if __name__ == '__main__':
    main()
