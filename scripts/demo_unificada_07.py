"""Demonstração descartável, com pausas para decisões explícitas do operador."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import gettempdir
from typing import Any

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.events import EventStream
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines import agent_schema, engineering as eng, engineering_build as build
from engrenagem.engines import engineering_cycle as cycle, engineering_experience as experience
from engrenagem.engines import engineering_quality as quality, knowledge_schema
from engrenagem.engines import tie_catalog as tie, tie_evaluation
from engrenagem.engines.agents import AgentEngine
from engrenagem.engines.context import Context
from engrenagem.engines.memory import Memory

FILES = {
    'app.py': 'def saldo(entrada: int, saida: int) -> int:\n    return entrada - saida\n',
    'test_app.py': ('import unittest\nfrom app import saldo\n\nclass SaldoTest(unittest.TestCase):\n'
                    '    def test_entrada_e_saida(self):\n        self.assertEqual(saldo(7, 3), 4)\n'
                    '    def test_saida_sem_estoque(self):\n        self.assertEqual(saldo(0, 2), -2)\n'),
}
MIGRATIONS = (knowledge_schema.migrate, agent_schema.migrate, tie.migrate, eng.migrate)


def workspace(root):
    root = root.absolute()
    if (root.parent != Path(gettempdir()).resolve() or root.resolve(strict=True) != root or
            not root.is_dir() or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077):
        raise CoreError('use uma pasta privada sob TMPDIR')
    return Storage(Settings.load(root))


def prepare(store) -> dict[str, Any]:
    root = store.settings.workspace
    if any(root.iterdir()):
        raise CoreError('prepare exige workspace vazio')
    store.init()
    for migrate in MIGRATIONS:
        migrate(store)
    source = root / 'projeto'
    source.mkdir(mode=0o700)
    (source / 'README.md').write_text('# Inventário\nConsulta de saldo por entrada e saída.\n', encoding='utf-8')
    project = Projects(store).add('Saldo de estoque · Demo 07', source)['id']
    eng.idea(store, project, 0, dict(titulo='Saldo de estoque', problema='Conferência manual', objetivo='Calcular saldo localmente'))
    eng.requirement(store, project, 0, dict(id='R1', titulo='Calcular saldo', tipo='funcional', risco='baixo', criterios=[
        dict(id='C1', descricao='Módulo Python compila', verificacao='python-sintaxe', arquivo='app.py'),
        dict(id='C2', descricao='Operador confere diff e relatório dos dois testes de comportamento', verificacao='manual')]))
    classification = eng.classify(store, project, {'fatores': dict.fromkeys(eng.WEIGHTS, 12)})
    tie.ingest(store, project, 'oficial', 'demo07', {'apos': '', 'proximo': '1', 'itens': [
        dict(chave='python', nome='Python', tipo='linguagem', versao=sys.version.split()[0], referencia='https://docs.python.org/3/'),
        dict(chave='sqlite', nome='SQLite', tipo='banco', versao=sqlite3.sqlite_version, referencia='https://sqlite.org/') ]})
    python = tie.listing(store, project, 'Python')[0]
    score = tie_evaluation.evaluate(store, project, python['ordem'], dict(
        medidas=dict(adequacao=dict(nota=90, confianca=90, evidencias=['https://docs.python.org/3/library/stdtypes.html'],
                            justificativa='O cálculo usa apenas inteiros e a biblioteca padrão. Nota declarada, sem benchmark.')),
        contexto=dict(usar='Aritmética de inventário local', evitar='Usar este parecer para cargas não medidas',
                      impacto='Nenhuma dependência extra no projeto', riscos=['Cobertura limitada à adequação declarada'])))
    choice = quality.tools(store, project, 'Python', score['ordem'])['recomendacao']
    assert isinstance(choice, dict)
    classification_data = classification['dados']
    assert isinstance(classification_data, dict)
    diagram = dict(nos=[dict(id='A', rotulo='Entrada e saída', x=36, y=72),
                        dict(id='B', rotulo='Função de saldo', x=276, y=152),
                        dict(id='C', rotulo='Testes unittest', x=516, y=72)],
                   arestas=[dict(de='A', para='B'), dict(de='B', para='C')])
    plan = eng.plan(store, project, 0, dict(tarefas=[dict(id='T1', titulo='Implementar saldo', minutos=8, requisitos=['R1'])],
        arquitetura=diagram, decisoes=[dict(titulo='Python padrão', contexto='Operação aritmética pequena e offline',
        decisao='Função pura em Python + unittest; SQLite só no Studio',
        consequencias=f'TIE: {choice["veredito"]}; decisão do operador, sem notas de desempenho.')]))
    Memory(store, project).save('decisao', 'Inventário sem dependências', 'demo07',
                               'O cálculo do inventário usa Python padrão; SQLite guarda o ciclo do Studio.', state='confirmado')
    Context(store, project).index()
    AgentEngine(store).register('inventario-local', 'local-texto', ['contagem'])
    return dict(projeto=project, plano=plan['sha256'], nivel=classification_data['nivel'], tie=choice['veredito'])


def propose(store, project, fingerprint) -> dict[str, Any]:
    cycle.review_plan(store, project, fingerprint, 'aceito')
    context = cycle.contextualize(store, project, {'consulta': 'inventário'})
    task = experience.handoff(store, project, 'T1')
    proposed = build.propose(store, project, dict(tarefa='T1', arquivos=FILES))
    return dict(patch=proposed['id'], sha256=proposed['sha256'], diff=build.preview(store, project, proposed['id']),
                contexto=context['dados'], agente=task)


def verify(store, project, patch, fingerprint) -> dict[str, Any]:
    build.review(store, project, patch, fingerprint, 'aceito')
    tree = build.apply(store, project, patch)
    exported = build.materialize(store, project, tree['sha256'])
    folder = Path(str(exported['diretorio']))
    if ({p.name for p in folder.iterdir()} != FILES.keys() or
            any((folder / name).is_symlink() or (folder / name).read_bytes() != text.encode() for name, text in FILES.items())):
        raise CoreError('cópia materializada diverge da receita fixa; não executada')
    # Somente a receita fixa auditada, não um executor de projetos do usuário.
    result = subprocess.run([sys.executable, '-I', '-B', '-m', 'unittest', 'discover', '-s', str(folder), '-v'],
                            cwd=folder, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8'},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False, timeout=15)
    if result.returncode != 0 or b'Ran 2 tests' not in result.stdout or b'\nOK\n' not in result.stdout:
        raise CoreError('testes de comportamento da demonstração não passaram')
    report = quality.report(store, project, dict(categoria='unitario', origem='declarada_local', resultado='passou',
        comando='python -I -B -m unittest discover (receita sintética fixa)', ambiente=sys.platform,
        versao=sys.version.split()[0], artefato=sha256(result.stdout).hexdigest(),
        limitacao='Registro do harness sem crédito automático; exige conferência e atestação do operador.'))
    evidence = quality.verify(store, project, 'T1', 'R1', 'C1')
    return dict(arvore=tree['sha256'], exportacao=exported, testes=result.stdout.decode(),
                relatorio=report['sha256'], evidencia=evidence['sha256'])


def finish(store, project, fingerprint, note) -> dict[str, Any]:
    quality.attest(store, project, 'T1', 'R1', 'C2', dict(arvore=fingerprint, decisao='passou', nota=note))
    record = quality.validate(store, project, 'T1')
    evolution = quality.evolve(store, project, {'nota': 'Próximo ciclo: validar limites de entrada.'})
    return dict(ciclo=cycle.state(store, project), validacao=record['sha256'], evolucao=evolution['sha256'],
                eventos=[e for e in EventStream(store).read(limit=200) if e['dados'].get('projeto') == project],
                plano_json=eng.export_plan(store, project, 'json'))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    commands = parser.add_subparsers(dest='step', required=True)
    commands.add_parser('preparar')
    for name, args in [('propor', ('projeto', 'plano')), ('verificar', ('projeto', 'patch', 'sha256')),
                       ('evoluir', ('projeto', 'arvore', 'nota'))]:
        sub = commands.add_parser(name)
        for arg in args:
            sub.add_argument(arg)
    options = parser.parse_args()
    try:
        store = workspace(options.workspace)
        if options.step == 'preparar':
            result = prepare(store)
        elif options.step == 'propor':
            result = propose(store, options.projeto, options.plano)
        elif options.step == 'verificar':
            result = verify(store, options.projeto, options.patch, options.sha256)
        else:
            result = finish(store, options.projeto, options.arvore, options.nota)
    except (CoreError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f'{exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
