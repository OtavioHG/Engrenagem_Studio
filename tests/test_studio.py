"""Contratos HTTP reais em workspaces descartáveis."""
from http.client import HTTPConnection
import errno
import json
from contextlib import closing
import sqlite3
from threading import Thread
from unittest.mock import patch

from test_knowledge import WorkspaceCase


class StudioTests(WorkspaceCase):
    def start(self, writable=False, *, recovery=False):
        from engrenagem.studio import create_server
        server = create_server(self.area, port=0, writable=writable, recovery=recovery)
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def request(self, server, op, data=None, *, headers=None, method='POST'):
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        options = {'Content-Type': 'application/json', 'Origin': server.origin, 'X-Studio-Key': server.key}
        options.update(headers or {})
        try:
            conn.request(method, '/api/' + op, json.dumps(data or {}), options)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_loopback_com_autorizacao_e_sem_dispatch_generico(self):
        server = self.start()
        code, data = self.request(server, 'projetos')
        self.assertEqual(code, 200)
        self.assertEqual(data[0]['id'], self.project)
        self.assertNotIn('caminho', data[0])
        for headers in ({'Host': 'outside.invalid'}, {'Origin': 'https://outside.invalid'}, {'X-Studio-Key': ''}):
            self.assertEqual(self.request(server, 'projetos', headers=headers)[0], 403)
        self.assertEqual(self.request(server, 'executar', {'comando': 'fixture'})[0], 404)
        self.assertEqual(self.request(server, 'reconciliar', {'motor': 'agentes'})[0], 403)

    def test_recusa_raiz_protegida_antes_de_abrir_sqlite(self):
        from engrenagem.core.config import CoreError
        from engrenagem.studio import create_server

        with patch('engrenagem.studio.SOURCE_WORKSPACE', self.area), patch('engrenagem.studio.Storage') as store:
            for writable in (False, True):
                with self.assertRaises(CoreError):
                    create_server(self.area, port=0, writable=writable)
            store.assert_not_called()

    def test_porta_invalida_e_recusada_antes_do_sqlite(self):
        from engrenagem.core.config import CoreError
        from engrenagem.studio import create_server

        with patch('engrenagem.studio.Storage') as store:
            for port in (-1, 65536, True):
                with self.subTest(port=port), self.assertRaisesRegex(CoreError, 'porta'):
                    create_server(self.area, port=port)
            store.assert_not_called()

    def test_aprendiz_visual_nao_depende_do_modo_persistido(self):
        self.cli_ok('engenharia', 'migrar')
        status, data = self.request(self.start(), 'aprender', {'projeto':self.project})
        self.assertEqual(status, 200, data)
        self.assertTrue(data['aprendizado']['conceitos'])
        self.assertFalse(data['inferencia'])

    def test_diagrama_persiste_com_versao_e_invalida_revisao(self):
        self.cli_ok('engenharia', 'migrar')
        def engineering(command, *args, value=None):
            return self.cli_ok('engenharia', command, self.project, *args, text=json.dumps(value) if value else None)
        engineering('ideia', 0, value=dict(titulo='Projeto', problema='Fixture', objetivo='Validar'))
        engineering('classificar', value={'fatores': dict.fromkeys(('risco','complexidade','escopo','integracoes','incerteza','recursos'), 10)})
        engineering('requisito', 0, value={'id':'R1','tipo':'funcional','titulo':'Fixture','risco':'baixo','criterios':[
            {'id':'AC1','descricao':'Revisar','verificacao':'manual'}]})
        plan = engineering('plano', 0, value={'tarefas':[{'id':'T1','titulo':'Validar','minutos':1,'requisitos':['R1']}]})
        engineering('revisar-plano', plan['sha256'], 'aceito')
        engineering('contextualizar', value={'consulta':'projeto'})
        server = self.start(writable=True)
        data = dict(projeto=self.project, versao=1, sha256=plan['sha256'], diagrama={
            'nos':[{'id':'A','rotulo':'Início','x':20,'y':30}], 'arestas':[]})
        code, record = self.request(server, 'salvar-diagrama', data)
        self.assertEqual(code, 200, record)
        self.assertEqual(record['versao'], 2)
        self.assertEqual(self.request(server, 'salvar-diagrama', data)[0], 409)
        _, body = self.request(server, 'arquitetura', {'projeto':self.project})
        self.assertEqual(body['plano']['dados']['arquitetura'], data['diagrama'])
        self.assertEqual(engineering('estado')['etapas'][2]['estado'], 'pendente')
        self.assertEqual(self.request(server, 'salvar-diagrama', {'projeto':self.new_project('outro'), **{k:v for k,v in data.items() if k!='projeto'}})[0], 409)
        engineering('ideia', 1, value=dict(titulo='Projeto', problema='Novo problema', objetivo='Validar'))
        self.assertEqual(self.request(server, 'salvar-diagrama', dict(data, versao=2, sha256=record['sha256']))[0], 409)

    def test_fila_acessa_tarefa_31_e_cancelamento_repetido_nao_duplica_evento(self):
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines.agents import AgentEngine

        self.cli_ok('agentes', 'migrar')
        engine = AgentEngine(Storage(Settings.load(self.area)))
        engine.register('worker', 'local-texto', ['contagem'])
        jobs = [engine.enqueue(self.project, 'contagem', 'fixture')['id'] for _ in range(31)]
        server = self.start(writable=True)
        body = {'projeto': self.project}
        status, a = self.request(server, 'agentes', body)
        self.assertEqual(status, 200)
        self.assertEqual([row['id'] for row in a['tarefas']], jobs[:30])
        status, b = self.request(server, 'agentes', dict(body, apos=a['proximo']))
        self.assertEqual(status, 200)
        self.assertEqual([row['id'] for row in b['tarefas']], jobs[30:])
        self.assertIsNone(b['proximo'])
        cancel = dict(body, id=jobs[-1])
        one = self.request(server, 'cancelar-tarefa', cancel)
        self.assertEqual(one[0], 200, one[1])
        self.assertEqual(one, self.request(server, 'cancelar-tarefa', cancel))
        self.assertEqual(one[1]['processo']['estado'], 'nao_iniciado')
        with closing(sqlite3.connect(engine.storage.settings.database)) as db:
            total = db.execute("SELECT count(*) FROM eventos WHERE tipo='agentes.cancelada'").fetchone()[0]
        self.assertEqual(total, 1)

    def test_assets_nao_expoem_arquivos_do_workspace_e_csp_restritiva(self):
        server = self.start()
        for route, expected in [('/',200), ('/assets/app.mjs',200),('/data/studio.sqlite3',404),('/assets/../core/config.py',404)]:
            conn = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            try:
                conn.request('GET', route)
                response = conn.getresponse()
                self.assertEqual(response.status,expected)
                self.assertIn("frame-ancestors 'none'", response.getheader('Content-Security-Policy'))
                self.assertNotIn(server.key.encode(), response.read())
            finally:
                conn.close()

    def test_recuperacao_http_reaplica_recibo_sem_reexecutar(self):
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines.agent_adapters import LocalText
        from engrenagem.engines.agents import AgentEngine

        self.cli_ok('agentes', 'migrar')
        engine = AgentEngine(Storage(Settings.load(self.area)))
        engine.register('worker', 'local-texto', ['contagem'])
        task = engine.enqueue(self.project, 'contagem', 'entrada sintetica de teste')['id']
        engine.checkpoint(self.project, task, 'aprovar')
        with patch.object(engine, '_apply_completion', side_effect=OSError(errno.EIO, 'fixture')):
            with self.assertRaises(OSError):
                engine.execute(self.project)
        self.assertEqual(engine.inspect_task(self.project, task)['estado'], 'executando')
        self.assertEqual(self.request(self.start(), 'reconciliar', {'motor': 'agentes'})[0], 403)
        self.assertEqual(self.request(self.start(writable=True), 'reconciliar', {'motor': 'agentes'})[0], 403)
        self.assertEqual(engine.inspect_task(self.project, task)['estado'], 'executando')

        server = self.start(recovery=True)
        with patch.object(LocalText, 'start', side_effect=AssertionError('Não relançar')):
            status, first = self.request(server, 'reconciliar', {'motor': 'agentes'})
            self.assertEqual(status, 200, first)
            self.assertEqual(first['reconciliados'], 1)
            status, second = self.request(server, 'reconciliar', {'motor': 'agentes'})
            self.assertEqual(status, 200, second)
            self.assertEqual(second['reconciliados'], 0)
        status, result = self.request(server, 'tarefa', {'projeto': self.project, 'id': task})
        self.assertEqual(status, 200, result)
        self.assertEqual(result['tarefa']['estado'], 'concluida')
        self.assertEqual(result['tarefa']['tentativas'], 1)
        self.assertNotIn('texto', result['tarefa'])
