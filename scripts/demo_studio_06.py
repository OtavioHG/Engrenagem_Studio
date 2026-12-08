"""Inicializa somente um workspace privado vazio para a demonstração sintética."""
from argparse import ArgumentParser
from pathlib import Path
import tempfile

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.core.modules import Modules
from engrenagem.engines import agent_schema, engineering as eng, engineering_build as build
from engrenagem.engines import engineering_cycle as cycle, engineering_quality as quality
from engrenagem.engines import knowledge_schema, tie_catalog as tie
from engrenagem.engines.agents import AgentEngine
from engrenagem.engines.context import Context
from engrenagem.engines.memory import Memory


def seed(root):
    scratch = Path(tempfile.gettempdir()).resolve()
    if root.parent != scratch or root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077 or any(root.iterdir()):
        raise CoreError('demonstração exige pasta privada vazia sob TMPDIR')
    s = Storage(Settings.load(root))
    s.init()
    for migrate in (knowledge_schema.migrate, agent_schema.migrate, eng.migrate, tie.migrate):
        migrate(s)
    path = root / 'projeto'
    path.mkdir()
    (path / 'README.md').write_text('# Projeto sintético\nInventário local de peças.\n', encoding='utf-8')
    project = Projects(s).add('Inventário de peças · Demo', path)['id']
    eng.idea(s, project, 0, dict(titulo='Inventário de peças', problema='Contagem manual divergente', objetivo='Consulta local'))
    eng.classify(s, project, {'fatores': dict.fromkeys(eng.WEIGHTS, 20)})
    eng.requirement(s, project, 0, dict(id='R1', titulo='Catálogo consultável', tipo='funcional', risco='baixo',
                    criterios=[dict(id='C1', descricao='O módulo deve compilar', verificacao='python-sintaxe', arquivo='app.py')]))
    plan = eng.plan(s, project, 0, dict(tarefas=[dict(id='T1', titulo='Preparar módulo local', minutos=8, requisitos=['R1'])],
                    arquitetura=dict(nos=[dict(id='A', rotulo='Workspace', x=36,y=36),dict(id='B',rotulo='Core Python',x=276,y=118),
                                           dict(id='C',rotulo='SQLite',x=520,y=210)],arestas=[dict(de='A',para='B'),dict(de='B',para='C')])))
    cycle.review_plan(s, project, plan['sha256'], 'aceito')
    Context(s, project).index()
    Memory(s, project).save('decisao','Persistência local','fixture','Usar SQLite para o inventário.',state='confirmado')
    cycle.contextualize(s, project, {'consulta':'inventário'})
    item = build.scaffold(s, project, 'T1', 'python')
    build.review(s, project, item['id'], item['sha256'], 'aceito')
    build.apply(s, project, item['id'])
    quality.verify(s, project, 'T1','R1','C1')
    quality.validate(s, project, 'T1')
    AgentEngine(s).register('local','local-texto',['contagem'])
    AgentEngine(s).enqueue(project,'contagem','peça arruela porca')
    tie.ingest(s, project, 'oficial', 'demo', {'apos':'','proximo':'1','itens':[
        dict(chave='sqlite',nome='SQLite',tipo='banco',versao='fixture',referencia='https://example.invalid/sqlite')]})
    return project


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('workspace',type=Path)
    print(seed(parser.parse_args().workspace))
