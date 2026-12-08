"""Fluxos reais da Fase 03 em workspaces temporários."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3

from unittest.mock import patch

from engrenagem.core.config import Settings
from engrenagem.core.storage import Storage
from engrenagem.engines.agents import AgentEngine, CLAIM_MARGIN_MS, lease_ms
from engrenagem.engines.agent_adapters import LocalText
from test_knowledge import WorkspaceCase


class AgentTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.ag = lambda *args, **kwargs: self.cli_ok('agentes', *args, **kwargs)
        self.ag('migrar')
        self.ag('registrar', 'local-a', 'local-texto', 'contagem')

    def queue(self, text='um dois', *options):
        return self.ag('enfileirar', self.project, 'contagem', *options, text=text)

    def test_registry_routing_explicit_approval_and_result(self):
        self.ag('registrar', 'codex-a', 'codex', 'contagem')
        job = self.queue()
        self.assertEqual(job['agente'], 'local-a')
        self.assertEqual(self.ag('executar', self.project)['processadas'], [])
        self.ag('aprovar', self.project, job['id'])
        self.assertEqual(self.ag('executar', self.project)['processadas'][0]['resultado']['palavras'], 2)
        self.assertEqual(self.ag('tarefas', self.project)[0]['estado'], 'concluida')
        self.assertEqual(self.ag('diagnosticar', 'local-a')['execucao'], 'local')

    def test_dependencies_and_cancellation_do_not_cross_projects(self):
        first = self.queue()
        second = self.queue('tarefa dependente', '--depende', first['id'])
        other = self.new_project('outro')
        self.assertEqual(self.cli('agentes', 'aprovar', other, first['id']).returncode, 2)
        self.assertEqual(self.cli('agentes', 'enfileirar', other, 'contagem', '--depende', first['id'], text='outro').returncode, 2)
        self.ag('aprovar', self.project, second['id'])
        self.assertEqual(self.ag('executar', self.project)['processadas'], [])
        self.ag('cancelar', self.project, first['id'])
        self.assertEqual(self.ag('tarefas', self.project)[1]['estado'], 'bloqueada')

    def test_concurrent_executors_claim_once(self):
        job = self.queue()
        self.ag('aprovar', self.project, job['id'])
        with ThreadPoolExecutor(max_workers=2) as pool:
            batches = list(pool.map(lambda _: self.ag('executar', self.project)['processadas'], range(2)))
        self.assertEqual(sum(map(len, batches)), 1)
        self.assertEqual(self.ag('tarefas', self.project)[0]['tentativas'], 1)

    def test_autonomous_setting_does_not_bypass_approval(self):
        self.ag('politica', self.project, 'autonomo', 'aprendiz')
        job = self.queue()
        self.assertEqual(job['estado'], 'aguardando_aprovacao')
        self.assertEqual(self.ag('executar', self.project)['processadas'], [])
        self.assertEqual(self.cli('agentes', 'enfileirar', self.project, 'contagem', text='password = fixture-sintetica').returncode, 2)

    def test_checkpoints_expirados_de_outro_projeto_nao_travam_fila(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        stale = [self.queue() for _ in range(4)]
        for job in stale:
            self.ag('aprovar', self.project, job['id'])
        self.assertEqual(len(engine.claim(self.project, 4)), 4)
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute('UPDATE agentes_tarefas SET expira=0 WHERE projeto=?', (self.project,))
        other = self.new_project('outro')
        next_job = self.ag('enfileirar', other, 'contagem', text='outro projeto')
        self.ag('aprovar', other, next_job['id'])
        self.assertEqual(self.ag('executar', other)['processadas'][0]['id'], next_job['id'])
        resumed = self.ag('executar', self.project, '--paralelo', 4)['processadas']
        self.assertEqual(len(resumed), 4)
        self.assertTrue(all(row['tentativas'] == 2 and row['estado'] == 'concluida' for row in resumed))

    def test_review_is_scoped_and_audited(self):
        job = self.queue()
        self.ag('aprovar', self.project, job['id'])
        self.ag('executar', self.project)
        self.assertEqual(self.cli('agentes', 'revisar', self.project, job['id'], 'local-a', 'aceito').returncode, 2)
        review = self.ag('revisar', self.project, job['id'], 'revisor-humano', 'aceito', text='Resultado conferido.')
        self.assertEqual(review['veredito'], 'aceito')
        self.assertEqual(self.ag('revisoes', self.project, job['id']), [review])
        event = self.cli_ok('eventos', 'listar')[-1]
        self.assertEqual(event['tipo'], 'agentes.revisada')
        self.assertNotIn('Resultado conferido.', str(event))

    def test_inspecao_mostra_payload_so_no_projeto_correto(self):
        job = self.queue('conferir texto persistido')
        self.assertNotIn('texto', job)
        self.assertEqual(self.ag('inspecionar', self.project, job['id'])['texto'], 'conferir texto persistido')
        self.assertEqual(self.cli('agentes', 'inspecionar', self.new_project('outro'), job['id']).returncode, 2)

    def test_revisoes_paginadas_por_tarefa(self):
        job = self.queue()
        self.ag('aprovar', self.project, job['id'])
        self.ag('executar', self.project)
        for reviewer in ('revisor-a', 'revisor-b'):
            self.ag('revisar', self.project, job['id'], reviewer, 'aceito', text='Parecer local.')
        first, = self.ag('revisoes', self.project, job['id'], '--limite', 1)
        second, = self.ag('revisoes', self.project, job['id'], '--apos', first['cursor'])
        self.assertEqual([first['revisor'], second['revisor']], ['revisor-a', 'revisor-b'])

    def test_rota_encontra_especialidade_apos_cem_agentes(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        for index in range(100):
            engine.register(f'a-{index:03}', 'local-texto', ['contagem'])
        engine.register('z-especialista', 'local-texto', ['medicao'])
        self.assertEqual(self.queue('contagem', '--especialidade', 'medicao')['agente'], 'z-especialista')

    def test_claim_cancelled_before_worker_does_not_produce_result(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        job = self.queue('deve ser descartada')
        self.ag('aprovar', self.project, job['id'])
        work, = engine.claim(self.project, 1)
        self.ag('cancelar', self.project, job['id'])
        with patch('engrenagem.engines.agent_adapters.subprocess.Popen', side_effect=AssertionError('worker não deveria iniciar')):
            self.assertEqual(engine._run_one(work)['estado'], 'cancelada')
        self.assertIsNone(self.ag('tarefas', self.project)[0]['resultado'])

    def test_tempo_limite_e_maximo_de_tentativas(self):
        job = self.queue('prazo de inicialização curto', '--prazo-ms', '1', '--tentativas', '1')
        self.ag('aprovar', self.project, job['id'])
        failed, = self.ag('executar', self.project)['processadas']
        self.assertEqual((failed['estado'], failed['tentativas']), ('falhou', 1))
        self.assertIn(failed['erro'], {'timeout', 'prazo_de_inicio_expirado'})
        self.assertEqual(self.ag('executar', self.project)['processadas'], [])

    def test_margem_de_finalizacao_nao_autoriza_partida(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        job = self.queue('entrada', '--tentativas', '1')
        self.ag('aprovar', self.project, job['id'])
        work, = engine.claim(self.project, 1)
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute('UPDATE agentes_tarefas SET expira=? WHERE projeto=? AND id=?',
                       (lease_ms() + CLAIM_MARGIN_MS // 2, self.project, job['id']))
        with patch('engrenagem.engines.agent_adapters.subprocess.Popen', side_effect=AssertionError('não iniciar')):
            result = engine._run_one(work)
        self.assertEqual((result['estado'], result['erro']), ('falhou', 'prazo_de_inicio_expirado'))

    def test_adaptador_real_enforca_timeout(self):
        self.assertEqual(LocalText().execute('contagem', 'teste', 1), (None, 'timeout'))

    def test_revogacao_durante_worker_descarta_resultado(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        job = self.queue()
        self.ag('aprovar', self.project, job['id'])
        work, = engine.claim(self.project, 1)
        original = LocalText.exchange

        def revoke(process, *args, **kwargs):
            engine.enable('local-a', False)
            return original(process, *args, **kwargs)

        with patch.object(LocalText, 'exchange', staticmethod(revoke)):
            current = engine._run_one(work)
        self.assertEqual(current['estado'], 'cancelada')
        self.assertIsNone(current['resultado'])

    def test_falha_temporaria_do_worker_e_registrada(self):
        engine = AgentEngine(Storage(Settings.load(self.area)))
        job = self.queue('entrada', '--tentativas', '1')
        self.ag('aprovar', self.project, job['id'])
        with patch('engrenagem.engines.agent_adapters.TemporaryDirectory', side_effect=OSError('fixture')):
            result, = engine.execute(self.project)['processadas']
        self.assertEqual((result['estado'], result['erro']), ('falhou', 'falha_do_worker'))

    def test_contexto_local_ignora_memoria_nao_confirmada(self):
        for state in ('confirmado', 'hipotese'):
            self.cli_ok('memoria', self.project, 'registrar', 'evidencia', 'Engrenagem', 'fixture', '--estado', state,
                        text='engrenagem ' + state)
        (self.area / 'projeto/README.md').write_text('engrenagem observada', encoding='utf-8')
        self.cli_ok('contexto', self.project, 'indexar')
        preview = self.ag('contexto', self.project, 'engrenagem', '--tokens', 100)
        self.assertEqual([x['texto'] for x in preview['memorias']], ['engrenagem confirmado'])
        self.assertEqual([x['texto'] for x in preview['trechos']], ['engrenagem observada'])
        self.assertFalse(preview['transmitido'])

    def test_migracao_fase03_concorrente_e_rollback_em_conflito(self):
        area = self.area / 'isolado'
        area.mkdir()
        self.area = area
        path = self.cli_ok('init')['caminho']
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE agentes_politica (fixture TEXT)')
        self.assertEqual(self.cli('agentes', 'migrar').returncode, 2)
        with closing(sqlite3.connect(path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'agentes_esquema'").fetchone())
            db.execute('ALTER TABLE agentes_politica RENAME TO fixture_conflito')
        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(list(pool.map(lambda _: self.ag('migrar'), range(4))), [{'versao': 1}] * 4)
        self.assertEqual([r['tipo'] for r in self.cli_ok('eventos', 'listar')], ['agentes.migrado'])
