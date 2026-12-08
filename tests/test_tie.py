"""A Fase 04 roda em bancos descartáveis, sem agentes externos."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import shutil
import sqlite3
import subprocess
import sys
from test_knowledge import WorkspaceCase


class TieTests(WorkspaceCase):
    def require_lab_binary(self):
        from engrenagem.engines.tie_lab import BWRAP

        if not BWRAP.is_file():
            self.skipTest('Bubblewrap do sistema ausente')

    def tie(self, *args, payload=None):
        return self.cli_ok('tecnologia', *args, text=json.dumps(payload) if payload is not None else None)

    def ingest(self, name='exemplo', cursor='', following='1', **metadata):
        return self.tie('importar', self.project, 'pypi', 'fixture', payload={
            'apos': cursor, 'proximo': following, 'itens': [{'chave': name, 'nome': name,
              'tipo': 'biblioteca', 'versao': '1.0', 'referencia': 'https://pypi.org/project/exemplo/', **metadata}]})

    def test_importa_catalogo_persistente_sem_migrar_agentes(self):
        self.tie('migrar')
        first = self.ingest(licenca='MIT')
        self.assertEqual(self.ingest(licenca='MIT'), first)
        technology, = self.tie('listar', self.project, '--consulta', 'EXEMPLO')
        self.assertEqual(technology['versao'], '1.0')
        revision, = self.tie('historico', self.project, technology['id'])
        self.assertEqual(revision['dados']['licenca'], 'MIT')
        self.assertEqual(revision['origem'], 'pypi')
        self.assertEqual(self.tie('listar', self.new_project('outro')), [])

    def test_lote_concorrente_tem_um_recibo_e_uma_revisao(self):
        self.tie('migrar')
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.ingest(), range(4)))
        self.assertEqual(len({r['cursor'] for r in results}), 1)
        technology, = self.tie('listar', self.project)
        self.assertEqual(len(self.tie('historico', self.project, technology['id'])), 1)
        self.assertEqual(sum(e['tipo'] == 'tie.lote_importado' for e in self.cli_ok('eventos', 'listar')), 1)

    def test_monitor_local_cache_pausa_e_detecta_licenca(self):
        self.tie('migrar')
        self.ingest(licenca='MIT')
        self.ingest(cursor='1', following='2', licenca='Apache-2.0')
        events = self.tie('sinais', self.project)
        self.assertEqual(events[-1]['sinais'], ['mudanca_licenca'])
        self.tie('monitor', self.project, 'pypi', 'fixture', '--pausar', '--intervalo', '60', '--max-itens', '1')
        source, = self.tie('fontes', self.project)
        self.assertFalse(source['rede'])
        self.assertFalse(source['devida'])
        failed = self.cli('tecnologia', 'importar', self.project, 'pypi', 'fixture', text=json.dumps({
            'apos': '2', 'proximo': '3', 'itens': []}))
        self.assertEqual(failed.returncode, 2)
        self.assertEqual(self.tie('fontes', self.project)[0]['cursor'], '2')

    def test_retorno_para_versao_ja_observada_atualiza_catalogo_e_sinal(self):
        self.tie('migrar')
        self.ingest(versao='1.0')
        self.ingest(cursor='1', following='2', versao='2.0')
        self.assertEqual(self.ingest(cursor='2', following='3', versao='1.0')['adicionados'], 1)
        self.assertEqual(self.ingest(cursor='3', following='4', versao='1.0')['inalterados'], 1)
        self.assertEqual(self.tie('listar', self.project)[0]['versao'], '1.0')
        self.assertEqual(self.tie('sinais', self.project)[-1]['sinais'], ['mudanca_versao'])

    def test_pontuacao_parcial_e_recomendacao_negativa_e_positiva(self):
        self.tie('migrar')
        self.ingest()
        technology, = self.tie('listar', self.project)
        revision = technology['ordem']
        payload = {'medidas': {'seguranca': {'nota': 15, 'confianca': 90, 'evidencias': [technology['referencia']],
                                            'justificativa': 'fixture de auditoria'}},
                   'contexto': {'usar': 'protótipo local', 'evitar': 'dados de produção', 'impacto': 'reduzir risco',
                                'riscos': ['dependência sem revisão']}}
        negative = self.tie('avaliar', self.project, revision, payload=payload)
        self.assertEqual((negative['pontuacao'], negative['cobertura'], negative['confianca']), (15, 15, 90))
        self.assertIn('desempenho', negative['nao_avaliados'])
        self.assertEqual(self.tie('recomendar', self.project, negative['ordem'])['veredito'], 'nao_recomendar')
        payload['pesos'] = {'seguranca': 100}
        payload['medidas']['seguranca']['nota'] = 90
        positive = self.tie('avaliar', self.project, revision, payload=payload)
        self.assertEqual(self.tie('recomendar', self.project, positive['ordem'], '--alternativa', str(negative['ordem']))['veredito'],
                         'recomendar')

    def test_falha_de_evento_reverte_revisao_e_cursor(self):
        self.tie('migrar')
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute("CREATE TRIGGER abortar BEFORE INSERT ON eventos WHEN NEW.tipo='tie.lote_importado' BEGIN SELECT RAISE(ABORT,'teste'); END")
        args = ('tecnologia', 'importar', self.project, 'pypi', 'fixture')
        text = json.dumps({'apos': '', 'proximo': '1', 'itens': []})
        self.assertEqual(self.cli(*args, text=text).returncode, 2)
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute('DROP TRIGGER abortar')
        self.assertEqual(self.tie('fontes', self.project), [])
        self.assertEqual(self.ingest()['cursor'], '1')

    def test_plano_exige_aprovacao_e_nao_aceita_comandos(self):
        self.require_lab_binary()
        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '2', '--itens', '2048')
        bad = self.cli('tecnologia', 'ensaiar', self.project, plan['id'])
        self.assertIn('aprovação', bad.stderr)
        self.assertEqual(self.cli('tecnologia', 'planejar', self.project, '/bin/sh').returncode, 2)

    def test_ensaio_isolado_e_reproduzivel(self):
        self.require_lab_binary()
        self.tie('migrar')
        digests = []
        for _ in range(2):
            plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '2', '--itens', '2048')
            self.tie('aprovar', self.project, plan['id'], plan['sha256'])
            report = self.tie('ensaiar', self.project, plan['id'])
            self.assertEqual(report['estado'], 'concluido')
            self.assertEqual(report['resultado']['amostras_ok'], 2)
            self.assertIsNone(report['resultado']['vram_kib'])
            digests.append(report['resultado']['checksum'])
            self.assertEqual(self.cli('tecnologia', 'ensaiar', self.project, plan['id']).returncode, 2)
        self.assertEqual(*digests)

    def test_descoberta_normaliza_exportacao_nativa_pypi(self):
        self.tie('migrar')
        result = self.tie('descobrir', self.project, 'pypi', 'fixture', payload={
            'apos': '', 'proximo': '1', 'itens': [{'info': {'name': 'Demo.Lib', 'version': '1.3',
                'requires_python': '>=3.11', 'requires_dist': ['dep>=1'], 'license_expression': 'MIT'}}]})
        self.assertEqual(result['adicionados'], 1)
        item, = self.tie('listar', self.project)
        self.assertEqual(item['dados']['chave'], 'demo-lib')
        self.assertEqual(item['dados']['dependencias'], ['dep>=1'])

    def test_melhoria_exige_ordem_e_evidencia_para_aprovar(self):
        self.tie('migrar')
        self.ingest()
        revision, = self.tie('listar', self.project)
        job = self.tie('propor', self.project, revision['ordem'], payload={
            'titulo': 'Melhoria local', 'rollback': 'Restaurar o snapshot anterior'})
        fail = self.cli('tecnologia', 'avancar', self.project, job['id'], 'aprovacao', text='{}')
        self.assertEqual(fail.returncode, 2)
        updated = self.tie('avancar', self.project, job['id'], 'pesquisa',
                           payload={'referencia': revision['referencia'], 'nota': 'fonte revisada manualmente'})
        self.assertEqual(updated['etapa'], 'pesquisa')
        self.assertFalse(updated['executou_mudanca'])

    def test_contexto_retorna_proveniencia_sem_despachar_agente(self):
        self.tie('migrar')
        self.ingest()
        self.cli_ok('memoria', self.project, 'registrar', 'decisao', 'Exemplo', 'fixture',
                    '--estado', 'confirmado', text='exemplo local')
        self.cli_ok('contexto', self.project, 'indexar')
        view = self.tie('contexto', self.project, 'exemplo')
        self.assertEqual(len(view['memorias']), 1)
        self.assertEqual(view['agentes']['estado'], 'nao_configurado')

    def test_encaminhamento_explicito_ao_orquestrador_mantem_aprovacao(self):
        self.tie('migrar')
        self.cli_ok('agentes', 'migrar')
        self.cli_ok('agentes', 'registrar', 'revisor-local', 'local-texto', 'contagem')
        self.ingest()
        rev, = self.tie('listar', self.project)
        evaluation = self.tie('avaliar', self.project, rev['ordem'], payload={
            'medidas': {}, 'contexto': {'usar': 'local', 'evitar': 'produção', 'impacto': 'ensaio', 'riscos': []}})
        self.tie('contexto', self.project, 'exemplo')
        self.assertEqual(self.cli_ok('agentes', 'tarefas', self.project), [])
        result = self.tie('encaminhar', self.project, evaluation['ordem'])
        task, = self.cli_ok('agentes', 'tarefas', self.project)
        self.assertEqual(task['id'], result['tarefa']['id'])
        self.assertEqual(task['estado'], 'aguardando_aprovacao')
        self.assertFalse(result['enviado_externamente'])
        info = self.cli_ok('agentes', 'inspecionar', self.project, task['id'])
        self.assertNotIn('https://', info['texto'])
        self.assertNotIn('produção', info['texto'])
        self.assertIn('inconclusivo', info['texto'])
        other = self.new_project('isolado')
        self.assertEqual(self.cli('tecnologia', 'encaminhar', other, evaluation['ordem']).returncode, 2)
        self.assertEqual(self.cli_ok('agentes', 'tarefas', other), [])

    def test_saida_duravel_do_ensaio_sobrevive_falha_de_commit(self):
        self.require_lab_binary()
        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute("CREATE TRIGGER abortar BEFORE INSERT ON eventos WHEN NEW.tipo='tie.ensaio_encerrado' BEGIN SELECT RAISE(ABORT,'teste'); END")
        self.assertEqual(self.cli('tecnologia', 'ensaiar', self.project, plan['id']).returncode, 2)
        self.assertEqual(self.tie('ensaio', self.project, plan['id'])['estado'], 'executando')
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute('DROP TRIGGER abortar')
        self.assertEqual(self.tie('reconciliar')['reconciliados'], 1)
        self.assertEqual(self.tie('reconciliar')['reconciliados'], 0)
        self.assertEqual(self.tie('ensaio', self.project, plan['id'])['estado'], 'concluido')

    def test_replay_invalido_nao_publica_medicao_nem_libera_vaga(self):
        self.require_lab_binary()
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import tie_lab

        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        storage = Storage(Settings.load(self.area))
        with storage.transaction(write=True) as conn:
            conn.execute("UPDATE tie_ensaios SET estado='executando' WHERE id=?", (plan['id'],))
        spec = self.tie('ensaio', self.project, plan['id'])['plano']
        journal = tie_lab.BenchmarkJournal(storage.settings)
        for state, result in [('concluido', {'codigo_saida': 0}), ('falhou', {'erro': 'desconhecido'}),
                              ('falhou', {'erro': 'saida_invalida', 'codigo_saida': 1}),
                              ('falhou', {'erro': 'sandbox_ou_worker_falhou', 'codigo_saida': 0})]:
            doc = tie_lab.completion(self.project, plan['id'], spec, state, result)
            journal.persist(doc)
            replay = tie_lab.reconcile(storage)
            self.assertEqual(replay, {'reconciliados': 0, 'invalidos': 1, 'sem_vinculo': 0})
            self.assertEqual(tie_lab.status(storage, self.project, plan['id'])['estado'], 'executando')
            self.assertEqual(journal.pending(), ([doc], 0))
            with storage.transaction() as conn:
                self.assertIsNone(conn.execute("SELECT 1 FROM eventos WHERE tipo='tie.ensaio_encerrado' AND entidade_id=?",
                                               (plan['id'],)).fetchone())
            journal.acknowledge(doc)

    def test_avaliacao_referencia_medicao_local_pelo_recibo(self):
        self.require_lab_binary()
        self.tie('migrar')
        self.ingest()
        revision, = self.tie('listar', self.project)
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        self.tie('ensaiar', self.project, plan['id'])
        payload = {'medidas': {'desempenho': {'nota': 80, 'confianca': 70, 'evidencias': ['ensaio:' + plan['id']],
                                              'justificativa': 'calibração manual da fixture sintética'}},
                   'contexto': {'usar': 'comparação local', 'evitar': 'produçao', 'impacto': 'medir', 'riscos': []}}
        evaluation = self.tie('avaliar', self.project, revision['ordem'], payload=payload)
        self.assertEqual(evaluation['medidas']['desempenho']['evidencias'], ['ensaio:' + plan['id']])
        self.assertIn('recibo', evaluation['ensaios'][plan['id']])

    def test_recusa_origem_sensivel_limite_de_receita_e_classificacao_invalida(self):
        self.tie('migrar')
        self.assertEqual(self.cli('tecnologia', 'planejar', self.project, 'ordenacao', '--itens', '65537').returncode, 2)
        for metadata in ({'tipo': 'desconhecido'}, {'referencia': 'https://user:password@example.invalid'}):
            item = {'chave': 'demo', 'nome': 'demo', 'tipo': 'sdk', 'versao': '1',
                    'referencia': 'https://example.invalid/demo', **metadata}
            self.assertEqual(self.cli('tecnologia', 'importar', self.project, 'oficial', 'x', text=json.dumps({
                'apos': '', 'proximo': '1', 'itens': [item]})).returncode, 2)
        self.assertEqual(self.tie('listar', self.project), [])

    def test_trilha_exige_ensaio_vinculado_e_alternativa_distinta(self):
        self.require_lab_binary()
        self.tie('migrar')
        self.ingest()
        self.ingest(name='alternativa', cursor='1', following='2')
        revision, other = self.tie('listar', self.project)
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        self.assertEqual(self.tie('ensaiar', self.project, plan['id'])['estado'], 'concluido')

        def evaluate(item, ref):
            return self.tie('avaliar', self.project, item['ordem'], payload={
                'pesos': {'desempenho': 100}, 'medidas': {'desempenho': {'nota': 90, 'confianca': 80,
                    'justificativa': 'fixture declarada', 'evidencias': [ref]}},
                'contexto': {'usar': 'simulação', 'evitar': 'produção', 'impacto': 'ensaio', 'riscos': []}})['ordem']

        linked = evaluate(revision, 'ensaio:' + plan['id'])
        duplicate = evaluate(revision, revision['referencia'])
        alternative = evaluate(other, other['referencia'])
        declaration = {'referencia': revision['referencia'], 'nota': 'registro manual sintético'}

        def propose(entry):
            job = self.tie('propor', self.project, revision['ordem'], payload={'titulo': 'Mudança', 'rollback': 'Restaurar'})['id']
            self.tie('avancar', self.project, job, 'pesquisa', payload=declaration)
            self.tie('avancar', self.project, job, 'avaliacao', payload={'avaliacao': entry})
            return job

        def forbidden(job, step, data):
            result = self.cli('tecnologia', 'avancar', self.project, job, step, text=json.dumps(data))
            self.assertEqual(result.returncode, 2)

        forbidden(propose(duplicate), 'experimento', {'ensaio': plan['id']})
        job = propose(linked)
        self.tie('avancar', self.project, job, 'experimento', payload={'ensaio': plan['id']})
        forbidden(job, 'comparacao', {'avaliacao': linked, 'alternativa': duplicate})
        self.tie('avancar', self.project, job, 'comparacao', payload={'avaliacao': linked, 'alternativa': alternative})
        self.tie('avancar', self.project, job, 'recomendacao', payload={'avaliacao': linked})
        self.tie('avancar', self.project, job, 'aprovacao', payload={'operador': 'Operador de teste', 'decisao': 'aprovar'})
        for step in ('implementacao', 'validacao', 'rollback'):
            self.assertFalse(self.tie('avancar', self.project, job, step, payload=declaration)['executou_mudanca'])
        view = self.tie('proposta', self.project, job)
        self.assertEqual(view['etapa'], 'rollback')
        self.assertEqual(len(view['historico']), 9)

    def test_replay_preserva_orfao_e_corrompido_sem_impedir_recibo_valido(self):
        from uuid import uuid4
        from engrenagem.engines.tie_catalog import digest, dump

        self.require_lab_binary()
        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute("CREATE TRIGGER abortar BEFORE INSERT ON eventos WHEN NEW.tipo='tie.ensaio_encerrado' BEGIN SELECT RAISE(ABORT,'teste'); END")
        self.assertEqual(self.cli('tecnologia', 'ensaiar', self.project, plan['id']).returncode, 2)
        spool, = (self.area / 'data').glob('.tie-*')
        receipt, = spool.glob('*.json')
        doc = json.loads(receipt.read_text())
        key = '00000000-0000-0000-0000-000000000000'
        orphan = spool / (key + '.json')
        body = dict(doc['corpo'], projeto=str(uuid4()), evento={'evento': key})
        orphan.write_text(dump({'corpo': body, 'sha256': digest(dump(body))}))
        orphan.chmod(0o600)
        invalid = spool / (str(uuid4()) + '.json')
        invalid.write_text(dump({'corpo': dict(body, projeto=['invalido']), 'sha256': '0' * 64}))
        invalid.chmod(0o600)
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as db, db:
            db.execute('DROP TRIGGER abortar')
        self.cli_ok('projetos', 'arquivar', self.project)
        self.assertEqual(self.tie('reconciliar'), {'invalidos': 1, 'sem_vinculo': 1, 'reconciliados': 1})
        self.assertTrue(orphan.is_file())
        self.assertTrue(invalid.is_file())
        self.assertFalse(receipt.is_file())
        discarded = self.tie('ensaio', self.project, plan['id'])
        self.assertEqual(discarded['estado'], 'falhou')
        self.assertEqual(discarded['resultado']['erro'], 'projeto_arquivado')
        self.assertNotIn('comparacao', discarded['resultado'])

    def test_captura_tem_cota_real_e_espera_encerramento(self):
        from engrenagem.engines import tie_lab

        with subprocess.Popen([sys.executable, '-IB', '-c',
                               'import os,time; os.write(1,b"x"*65536); time.sleep(5)'],
                              stdout=subprocess.PIPE, bufsize=0) as child:
            output, error = tie_lab.capture(child)
            self.assertEqual((output, error), (b'', 'saida_acima_da_cota'))
            self.assertIsNotNone(child.returncode)

    def test_supervisor_recusa_saida_incompleta_mesmo_com_exit_zero(self):
        self.require_lab_binary()
        from unittest.mock import patch
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import tie_lab

        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        fixture = [sys.executable, '-IB', '-c', 'print(\'{"isolamento":"namespace_sem_egress"}\')']
        with patch.object(tie_lab, 'command', return_value=fixture):
            report = tie_lab.execute(Storage(Settings.load(self.area)), self.project, plan['id'])
        self.assertEqual(report['estado'], 'falhou')
        self.assertEqual(report['resultado']['erro'], 'saida_invalida')

    def test_worker_montado_preserva_bytes_conferidos_apos_reserva(self):
        from unittest.mock import patch
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import tie_lab

        self.require_lab_binary()
        self.tie('migrar')
        worker = self.area / tie_lab.WORKER.name
        shutil.copyfile(tie_lab.WORKER, worker)
        publish = tie_lab.publish

        def after_reserve(conn, kind, entity, data):
            publish(conn, kind, entity, data)
            if kind == 'tie.ensaio_reservado':
                worker.write_text('raise SystemExit(23)\n', encoding='ascii')

        storage = Storage(Settings.load(self.area))
        with patch.object(tie_lab, 'WORKER', worker), patch.object(tie_lab, 'publish', after_reserve):
            plan = tie_lab.plan(storage, self.project, 'ordenacao', 1, 64, 42)
            tie_lab.approve(storage, self.project, plan['id'], plan['sha256'])
            ran = tie_lab.execute(storage, self.project, plan['id'])
        self.assertEqual(ran['estado'], 'concluido', ran['resultado'])
        self.assertEqual(ran['resultado']['amostras_ok'], 1)

    def test_envelope_grande_retem_recibo_terminal_sem_medicoes(self):
        from uuid import uuid4
        from engrenagem.core.config import Settings
        from engrenagem.engines import tie_lab

        job = str(uuid4())
        doc = tie_lab.completion(self.project, job, {}, 'concluido',
                                 {'codigo_saida': 0, 'medicao_fixture': 'x' * tie_lab.FILE_LIMIT})
        journal = tie_lab.BenchmarkJournal(Settings.load(self.area))
        journal.persist(doc)
        self.assertEqual(journal.pending(), ([doc], 0))
        self.assertEqual(doc['corpo']['estado'], 'falhou')
        self.assertEqual(doc['corpo']['resultado'], {'erro': 'recibo_acima_da_cota', 'codigo_saida': 0})

    def test_desfecho_indeterminado_so_libera_com_boot_anterior_do_mesmo_host(self):
        self.require_lab_binary()
        from unittest.mock import patch
        from engrenagem.core.config import Settings, CoreError
        from engrenagem.core.storage import Storage
        from engrenagem.engines import tie_lab

        self.tie('migrar')
        plan = self.tie('planejar', self.project, 'ordenacao', '--amostras', '1', '--itens', '64')
        self.tie('aprovar', self.project, plan['id'], plan['sha256'])
        storage = Storage(Settings.load(self.area))
        # A falha injetada está antes da partida, depois da reserva real no SQLite.
        with patch.object(tie_lab, 'command', side_effect=RuntimeError('interrupção de fixture')):
            with self.assertRaises(RuntimeError):
                tie_lab.execute(storage, self.project, plan['id'])
        self.assertEqual(self.tie('ensaio', self.project, plan['id'])['estado'], 'executando')
        self.assertEqual(self.cli('tecnologia', 'resolver-indeterminado', self.project, plan['id']).returncode, 2)
        host, boot = tie_lab.local_identity()
        next_boot = '00000000-0000-4000-8000-000000000001'
        self.assertNotEqual(boot, next_boot)
        with patch.object(tie_lab, 'local_identity', return_value=('0' * 64, next_boot)):
            with self.assertRaises(CoreError):
                tie_lab.resolve_unknown(storage, self.project, plan['id'])
        with patch.object(tie_lab, 'local_identity', return_value=(host, next_boot)):
            self.assertEqual(tie_lab.resolve_unknown(storage, self.project, plan['id'])['estado'], 'indeterminado')
            with self.assertRaises(CoreError):
                tie_lab.resolve_unknown(storage, self.project, plan['id'])
        self.assertEqual(self.cli('tecnologia', 'ensaiar', self.project, plan['id']).returncode, 2)
        terminal = self.tie('ensaio', self.project, plan['id'])
        self.assertEqual(terminal['resultado'], {'erro': 'desfecho_desconhecido', 'evidencia': 'boot_anterior'})
        self.assertEqual(sum(e['tipo'] == 'tie.ensaio_indeterminado' for e in self.cli_ok('eventos', 'listar')), 1)
