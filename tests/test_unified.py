"""Fase 07: contratos entre os motores e o adaptador visual."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.events import EventStream
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines import engineering as eng, engineering_cycle as cycle
from engrenagem.engines import engineering_quality as quality
from engrenagem.engines import engineering_experience as experience
from engrenagem.engines.agents import AgentEngine
from engrenagem.studio_data import dispatch
from scripts import demo_unificada_07 as demo


class UnifiedTests(TestCase):
    def setUp(self):
        self.area = Path(self.enterContext(TemporaryDirectory(prefix='unified07-')))
        self.store = demo.workspace(self.area)

    def test_ciclo_real_e_historico_visual_incluem_atestacao_sem_inferencia(self):
        start = demo.prepare(self.store)
        project = start['projeto']
        self.assertEqual((start['nivel'], start['tie']), ('D', 'inconclusivo'))
        proposal = demo.propose(self.store, project, start['plano'])
        self.assertTrue(proposal['contexto']['memoria'])
        self.assertEqual(proposal['contexto']['referencias_contexto'][0]['caminho'], 'README.md')
        engine = AgentEngine(self.store)
        self.assertEqual(engine.execute(project), {'processadas': []})
        task = proposal['agente']['tarefa']['id']
        engine.checkpoint(project, task, 'aprovar')
        engine.execute(project)
        self.assertEqual(engine.inspect_task(project, task)['estado'], 'concluida')
        verified = demo.verify(self.store, project, proposal['patch'], proposal['sha256'])
        self.assertIn('Ran 2 tests', verified['testes'])
        self.assertIn('\nOK\n', verified['testes'])
        with self.assertRaises(CoreError):
            quality.evolve(self.store, project, {'nota': 'ainda não revisado'})
        # Exercita o contrato de aprovação; esta decisão é uma fixture, não um parecer humano.
        store = demo.workspace(self.area)
        complete = demo.finish(store, project, verified['arvore'], 'Fixture: conferência do diff e dos testes')
        self.assertEqual([s['estado'] for s in complete['ciclo']['etapas']], ['concluida'] * 7)
        records = dispatch(store, 'qualidade', {'projeto': project}, False)
        self.assertEqual({r['tipo'] for r in records}, {'validacao-tarefa', 'atestacao', 'relatorio-qualidade', 'evidencia'})
        attestation = next(r for r in records if r['tipo'] == 'atestacao')
        self.assertEqual(attestation['dados']['arvore'], verified['arvore'])
        self.assertEqual(attestation['dados']['origem'], 'revisao_humana_declarada')
        self.assertEqual([p.name for p in (self.area / 'projeto').iterdir()], ['README.md'])
        diagram = complete['plano_json']['dados']['arquitetura']
        imported = experience.import_record(store, project, dict(origem='documentacao', versao=1,
            referencia='exportacao sintética do plano', diagrama=diagram))
        self.assertFalse(imported['dados']['executado'])
        other = self.area / 'outro'
        other.mkdir()
        other_id = Projects(store).add('Outro', other)['id']
        self.assertEqual(dispatch(store, 'arquitetura', {'projeto': other_id}, False)['importados'], [])
        self.assertEqual(dispatch(store, 'qualidade', {'projeto': other_id}, False), [])
        self.assertEqual(dispatch(store, 'ciclo', {'projeto': project}, False), cycle.state(store, project))

    def test_restauracao_e_migracao_interrompida_com_gravadores_concorrentes(self):
        self.store.init()
        source = self.area / 'projeto'
        source.mkdir()
        project = Projects(self.store).add('Dados anteriores às extensões', source)['id']
        db_path = self.store.settings.database
        backup = self.area / 'core-backup.sqlite3'
        with closing(sqlite3.connect(db_path)) as origin, closing(sqlite3.connect(backup)) as destination:
            origin.backup(destination)

        # Falha de escrita real durante a transação do último migrador. Os outros
        # passos já confirmados devem permanecer; DDL e evento de Engenharia, não.
        for migrate in demo.MIGRATIONS[:-1]:
            migrate(self.store)
        with self.store.transaction(write=True) as conn:
            conn.execute("CREATE TRIGGER fail BEFORE INSERT ON eventos WHEN NEW.tipo='engenharia.migrada' "
                         "BEGIN SELECT RAISE(ABORT,'interrupção sintética'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            eng.migrate(self.store)
        readback = demo.workspace(self.area)
        states = dispatch(readback, 'sessao', {}, False)['estado_modulos']
        self.assertEqual(states, dict(engenharia='ausente', conhecimento='pronto', agentes='pronto', tie='pronto'))
        with readback.transaction(write=True) as conn:
            conn.execute('DROP TRIGGER fail')
        with ThreadPoolExecutor(2) as workers:
            self.assertEqual(list(workers.map(eng.migrate, (self.store, readback))), [{'versao': 1}] * 2)
        self.assertEqual(sum(row['tipo'] == 'engenharia.migrada' for row in EventStream(readback).read()), 1)
        with readback.transaction() as conn:
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.assertEqual(Projects(readback).list()[0]['id'], project)

        # Rollback ensaiado em destino separado: o banco migrado fica intacto.
        with TemporaryDirectory(prefix='unified07-restore-') as folder:
            restored = demo.workspace(Path(folder))
            restored.init()
            with closing(sqlite3.connect(backup)) as saved, closing(sqlite3.connect(restored.settings.database)) as dest:
                saved.backup(dest)
            self.assertEqual(Projects(restored).list(), Projects(readback).list())
            self.assertFalse(any(dispatch(restored, 'sessao', {}, False)['modulos'].values()))
            self.assertTrue(all(dispatch(readback, 'sessao', {}, False)['modulos'].values()))
            with restored.transaction() as conn:
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
            with restored.transaction(write=True) as conn:
                conn.execute('PRAGMA user_version = 999')
            with self.assertRaises(CoreError):
                restored.status()
