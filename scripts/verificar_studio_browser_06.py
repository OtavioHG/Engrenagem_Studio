"""E2E em Chromium existente, sem rede externa, usando banco descartável."""
from contextlib import ExitStack
from hashlib import file_digest
from pathlib import Path

import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from engrenagem.core.config import Settings
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines import engineering as eng, engineering_cycle, knowledge_schema, agent_schema, tie_catalog
from engrenagem.engines.agents import AgentEngine
from engrenagem.engines.memory import Memory
from engrenagem.engines.context import Context
from engrenagem.studio import create_server

ROOT = Path(__file__).resolve().parents[1]


def fixture(area):
    storage = Storage(Settings.load(area))
    storage.init()
    for migrate in (eng.migrate, knowledge_schema.migrate, agent_schema.migrate, tie_catalog.migrate):
        migrate(storage)
    folder = area / 'projeto'
    folder.mkdir()
    (folder / 'README.md').write_text('# Catálogo de peças\nAmostra sintética de inventário.\n', encoding='utf-8')
    project = Projects(storage).add('Catálogo de peças · Laboratório', folder)['id']
    eng.idea(storage, project, 0, dict(titulo='Catálogo de peças', problema='Contagem manual', objetivo='Consulta local'))
    eng.classify(storage, project, {'fatores': dict.fromkeys(eng.WEIGHTS, 20)})
    eng.requirement(storage, project, 0, dict(id='R1', titulo='Consultar inventário', tipo='funcional', risco='baixo',
                    criterios=[dict(id='C1', descricao='Revisar catálogo', verificacao='manual')]))
    plan = eng.plan(storage, project, 0, dict(tarefas=[dict(id='T1', titulo='Revisar catálogo', minutos=8,
                    requisitos=['R1'])], arquitetura=dict(nos=[dict(id='A', rotulo='Workspace', x=36, y=36),
                    dict(id='B', rotulo='Core Python', x=276, y=118), dict(id='C', rotulo='SQLite', x=520, y=210)],
                    arestas=[dict(de='A', para='B'), dict(de='B', para='C')])))
    engineering_cycle.review_plan(storage, project, plan['sha256'], 'aceito')
    Context(storage, project).index()
    Memory(storage, project).save('decisao', 'Persistência SQLite', 'fixture', 'Usar SQLite para o inventário.',
                                   state='confirmado')
    AgentEngine(storage).register('local', 'local-texto', ['contagem'])
    AgentEngine(storage).enqueue(project, 'contagem', 'peça arruela porca')
    tie_catalog.ingest(storage, project, 'oficial', 'browser', {'apos':'', 'proximo':'1', 'itens':[
        dict(chave='sqlite', nome='SQLite', tipo='banco', versao='fixture', referencia='https://example.invalid/sqlite')]})
    return storage, project


def digest():
    try:
        with (ROOT / 'data/studio.sqlite3').open('rb') as db:
            return file_digest(db, 'sha256').hexdigest()
    except FileNotFoundError:
        return None


def main():
    if len(sys.argv) != 3 or socket.if_nameindex() != [(1, 'lo')]:
        raise SystemExit('Uso: em namespace somente loopback, <executável Chromium> <diretório privado vazio de evidências>')
    chrome, output = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    if not chrome.is_file() or not output.is_dir() or output.stat().st_mode & 0o077 or any(output.iterdir()):
        raise SystemExit('executável inválido ou diretório de evidências não privado/vazio')
    node = shutil.which('node')
    if not node:
        raise SystemExit('Node local indisponível')
    original = digest()
    try:
        with ExitStack() as stack:
            area = Path(stack.enter_context(TemporaryDirectory(prefix='studio06-browser-')))
            db = area / 'laboratorio'
            db.mkdir(mode=0o700)
            storage, project = fixture(db)
            server_edit = stack.enter_context(create_server(db, port=0, writable=True))
            server_read = stack.enter_context(create_server(db, port=0))
            for server in (server_edit, server_read):
                thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
                thread.start()
                stack.callback(thread.join, 5)
                stack.callback(server.shutdown)
            env = {'PATH': '/usr/bin:/bin', 'HOME': str(area), 'TMPDIR': str(area), 'LC_ALL':'C.UTF-8'}
            urls = [f'{s.origin}/#chave={s.key}' for s in (server_edit, server_read)]
            cmd = [node, str(ROOT / 'tests/studio_browser.mjs'), str(chrome), str(area), str(output)]
            subprocess.run(cmd, input='\n'.join(urls), text=True, timeout=120, check=True, env=env)
            with eng.session(storage, project) as (conn, _):
                plan = eng.latest(conn, project, 'plano')
                assert plan is not None and plan['versao'] == 2
                assert plan['dados']['arquitetura']['nos'][0]['rotulo'] == 'Workspace revisado'
            assert engineering_cycle.state(storage, project)['etapas'][2]['estado'] == 'pendente'
            assert AgentEngine(storage).tasks(project)[0]['estado'] == 'cancelada'
            print('SQLite descartável: versão 2, revisão novamente pendente, cancelamento confirmado')
    finally:
        after = digest()
        if original is None and after is None:
            print('Checkout sem banco principal, conforme esperado.')
        else:
            print('Banco principal preservado:', original == after)
        if original != after:
            raise SystemExit('banco principal alterado')


if __name__ == '__main__':
    main()
