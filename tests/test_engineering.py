"""Engenharia local: casos em workspace e banco descartáveis."""
import json
from pathlib import Path
import sqlite3
import subprocess
from contextlib import closing
import unittest

from test_knowledge import WorkspaceCase


class EngineeringTests(WorkspaceCase):
    def eng(self, *args, data=None):
        return self.cli_ok('engenharia', *args, text=None if data is None else json.dumps(data))

    def denied(self, *args, data=None):
        result = self.cli('engenharia', *args, text=None if data is None else json.dumps(data))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_requisitos_versionados_com_dependencia_e_isolamento(self):
        self.eng('migrar')
        criterion = {'id': 'AC1', 'descricao': 'Implementar módulo', 'verificacao': 'python-sintaxe', 'arquivo': 'app.py'}
        base = {'id': 'R1', 'tipo': 'funcional', 'titulo': 'Consulta', 'criterios': [criterion], 'risco': 'baixo'}
        first = self.eng('requisito', self.project, 0, data=base)
        self.assertEqual(first['versao'], 1)
        self.eng('requisito', self.project, 0, data={**base, 'id': 'R2', 'depende': ['R1']})
        self.denied('requisito', self.project, 1, data={**base, 'depende': ['R2']})
        self.denied('requisito', self.project, 0, data=base)
        self.eng('requisito', self.project, 1, data={**base, 'titulo': 'Consulta revisada'})
        self.assertEqual([v['dados']['titulo'] for v in self.eng('historico', self.project, 'requisito', 'R1')],
                         ['Consulta', 'Consulta revisada'])
        other = self.new_project('outro')
        self.assertEqual(self.eng('historico', other, 'requisito', 'R1'), [])
        self.cli_ok('projetos', 'arquivar', self.project)
        self.denied('requisito', self.project, 2, data=base)

    def test_classificacao_e_caminho_critico_exportavel(self):
        self.eng('migrar')
        factors = dict(risco=100, complexidade=100, escopo=100, integracoes=100, incerteza=100, recursos=100)
        result = self.eng('classificar', self.project, data={'fatores': factors})
        self.assertEqual((result['dados']['nivel'], result['dados']['pontuacao']), ('S', 100))
        self.denied('classificar', self.project, data={'fatores': factors, 'pesos': {'risco': 90}})
        self.requirement()
        plan = self.plan()
        self.assertEqual(plan['dados']['caminho_critico'], ['T1', 'T2'])
        self.assertEqual(plan['dados']['duracao_min'], 5)
        mermaid = self.cli('engenharia', 'exportar-plano', self.project, 'mermaid')
        self.assertEqual(mermaid.returncode, 0, mermaid.stderr)
        self.assertIn('nT1 --> nT2', mermaid.stdout)

    def requirement(self):
        return self.eng('requisito', self.project, 0, data={'id': 'R1', 'tipo': 'funcional', 'titulo': 'Consulta',
            'risco': 'baixo', 'criterios': [{'id': 'AC1', 'descricao': 'Sintaxe Python válida',
                                           'verificacao': 'python-sintaxe', 'arquivo': 'app.py'}]})

    def plan(self):
        return self.eng('plano', self.project, 0, data={'tarefas': [
            {'id': 'T1', 'titulo': 'Escrever módulo', 'minutos': 2, 'requisitos': ['R1']},
            {'id': 'T2', 'titulo': 'Revisar módulo', 'minutos': 3, 'requisitos': ['R1'], 'depende': ['T1']}]})

    def test_patch_revisado_materializa_e_rollback_exige_aprovacao_propria(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        patch = self.eng('patch', self.project, data={'tarefa': 'T1', 'arquivos': {'app.py': 'answer = 42\n'}})
        self.denied('aplicar', self.project, patch['id'])
        self.denied('revisar-patch', self.project, patch['id'], '0' * 64, 'aceito')
        diff = self.cli('engenharia', 'diff', self.project, patch['id'])
        self.assertEqual(diff.returncode, 0, diff.stderr)
        subprocess.run(['/usr/bin/git', 'apply', '--check', '-'], cwd=self.area / 'projeto',
                       input=diff.stdout, encoding='utf-8', check=True, timeout=5)
        self.eng('revisar-patch', self.project, patch['id'], patch['sha256'], 'aceito')
        applied = self.eng('aplicar', self.project, patch['id'])
        export = self.eng('materializar', self.project, applied['sha256'])
        self.assertEqual((Path(export['diretorio']) / 'app.py').read_text(), 'answer = 42\n')
        self.assertFalse((self.area / 'projeto/app.py').exists())
        undo = self.eng('rollback', self.project, applied['sha256'])
        self.denied('aplicar', self.project, undo['id'])
        self.eng('revisar-patch', self.project, undo['id'], undo['sha256'], 'aceito')
        reset = self.eng('aplicar', self.project, undo['id'])
        self.assertEqual(reset['dados']['arquivos'], {})
        self.denied('aplicar', self.project, patch['id'])

    def test_patch_recusa_caminhos_sensiveis_e_conflito_transacional(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        for name in ('../app.py', '/app.py', '.git/config.md', 'data/main.py', '.env.txt'):
            self.denied('patch', self.project, data={'tarefa': 'T1', 'arquivos': {name: 'print(42)\n'}})
        proposal = self.eng('patch', self.project, data={'tarefa': 'T1', 'arquivos': {'app.py': 'x = 1\n'}})
        other = self.eng('patch', self.project, data={'tarefa': 'T1', 'arquivos': {'app.py': 'x = 2\n'}})
        for box in (proposal, other):
            self.eng('revisar-patch', self.project, box['id'], box['sha256'], 'aceito')
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as conn, conn:
            conn.execute("CREATE TRIGGER fail BEFORE INSERT ON eventos WHEN NEW.tipo='engenharia.arvore' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        self.denied('aplicar', self.project, proposal['id'])
        self.assertEqual(self.eng('historico', self.project, 'arvore', 'atual'), [])
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as conn, conn:
            conn.execute('DROP TRIGGER fail')
        self.eng('aplicar', self.project, proposal['id'])
        self.denied('aplicar', self.project, other['id'])

    def prepare_build(self):
        self.eng('ideia', self.project, 0, data={'titulo': 'Projeto', 'problema': 'Problema sintético', 'objetivo': 'Solução local'})
        self.eng('classificar', self.project, data={'fatores': dict(risco=10, complexidade=10, escopo=10,
            integracoes=10, incerteza=10, recursos=10)})
        plan = self.plan()
        self.eng('revisar-plano', self.project, plan['sha256'], 'aceito')
        self.eng('contextualizar', self.project, data={'consulta': 'projeto'})
        return plan

    def test_qualidade_observada_reconcilia_sem_executar_programa(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        self.apply_text('T1', 'app.py', 'raise RuntimeError("não executar")\n')
        self.apply_text('T2', 'README.md', '# Projeto\n')
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as conn, conn:
            conn.execute("CREATE TRIGGER fail BEFORE INSERT ON eventos WHEN NEW.tipo='engenharia.evidencia' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        self.denied('verificar', self.project, 'T1', 'R1', 'AC1')
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')
        with closing(sqlite3.connect(self.area / 'data/studio.sqlite3')) as conn, conn:
            conn.execute('DROP TRIGGER fail')
        self.assertEqual(self.eng('reconciliar')['reconciliados'], 1)
        self.assertEqual(self.eng('reconciliar')['reconciliados'], 0)
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'validado_local')
        self.eng('verificar', self.project, 'T2', 'R1', 'AC1')
        self.eng('validar', self.project, 'T2')
        evolution = self.eng('evoluir', self.project, data={'nota': 'Próximo ciclo ainda não iniciado'})
        self.assertFalse(evolution['dados']['pronto_producao'])
        self.assertTrue(all(s['estado'] == 'concluida' for s in self.eng('estado', self.project)['etapas']))
        self.apply_text('T1', 'app.py', 'def broken(:\n')
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')
        failing = self.eng('verificar', self.project, 'T1', 'R1', 'AC1')
        self.assertEqual(failing['dados']['resultado'], 'falhou')
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')

    def apply_text(self, task, path, text):
        item = self.eng('patch', self.project, data={'tarefa': task, 'arquivos': {path: text}})
        self.eng('revisar-patch', self.project, item['id'], item['sha256'], 'aceito')
        return self.eng('aplicar', self.project, item['id'])

    def test_qualidade_consulta_tie_sem_instalar_ou_executar(self):
        self.eng('migrar')
        self.assertEqual(self.eng('ferramentas', self.project, 'Ruff')['tie'], 'nao_configurado')
        self.cli_ok('tecnologia', 'migrar')
        self.cli_ok('tecnologia', 'importar', self.project, 'oficial', 'qualidade', text=json.dumps({
            'apos': '', 'proximo': '1', 'itens': [{'chave': 'ruff', 'nome': 'Ruff', 'tipo': 'desenvolvimento',
                'versao': 'fixture', 'referencia': 'https://example.invalid/ruff'}]}))
        loaded = self.eng('ferramentas', self.project, 'Ruff')
        self.assertEqual(loaded['candidatos'][0]['nome'], 'Ruff')
        self.assertFalse(loaded['instalou_ou_executou'])

    def test_modos_e_rea_sao_declarativos_e_isolados(self):
        self.eng('migrar')
        one = self.eng('modo', self.project, data={'experiencia': 'amador', 'aprendiz': True})
        two = self.eng('modo', self.project, data={'experiencia': 'profissional', 'aprendiz': True})
        self.assertEqual(one['dados']['aprendiz'], two['dados']['aprendiz'])
        self.assertFalse(two['dados']['altera_permissoes'])
        summary = self.eng('explicar', self.project)
        self.assertTrue(summary['modo']['aprendiz'])
        self.assertIn('proximos_passos', summary)
        req = {'origem': 'rea', 'versao': 1, 'referencia': 'sha256:fixture',
               'diagrama': {'nos': [{'id': 'N1', 'rotulo': 'Módulo'}], 'arestas': []}}
        self.denied('importar', self.project, data={**req, 'comando': 'git status'})
        imported = self.eng('importar', self.project, data=req)
        self.assertEqual(imported['dados']['diagrama']['nos'][0]['id'], 'N1')
        self.assertFalse(imported['dados']['executado'])
        self.assertEqual(self.eng('historico', self.new_project('outro'), 'importacao', imported['id']), [])

    def test_encaminhar_para_agente_local_nao_aprova_ou_divulga_conteudo(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        self.cli_ok('agentes', 'migrar')
        self.cli_ok('agentes', 'registrar', 'local', 'local-texto', 'contagem')
        task = self.eng('encaminhar', self.project, 'T1')['tarefa']
        self.assertEqual(task['estado'], 'aguardando_aprovacao')
        text = self.cli_ok('agentes', 'inspecionar', self.project, task['id'])['texto']
        self.assertNotIn('Escrever módulo', text)
        self.assertEqual(json.loads(text)['requisitos'], 1)

    def test_arquivamento_e_revisao_invalida_inibem_nova_construcao(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        proposal = self.eng('patch', self.project, data={'tarefa': 'T1', 'arquivos': {'app.py': 'x = 1\n'}})
        self.eng('revisar-patch', self.project, proposal['id'], proposal['sha256'], 'aceito')
        self.eng('ideia', self.project, 1, data={'titulo': 'Novo', 'problema': 'Novo problema', 'objetivo': 'Outra solução'})
        self.denied('aplicar', self.project, proposal['id'])
        self.cli_ok('projetos', 'arquivar', self.project)
        self.denied('modo', self.project, data={'experiencia': 'amador', 'aprendiz': False})

    def test_recibo_invalido_nao_bloqueia_replay_nem_libera_criterio(self):
        from uuid import uuid4
        from engrenagem.core.config import Settings
        from engrenagem.engines.engineering_quality import EvidenceJournal, record_id
        from engrenagem.engines.engineering import dump, hash_of

        self.eng('migrar')
        self.requirement()
        plan = self.prepare_build()
        snapshot = self.apply_text('T1', 'app.py', 'def broken(:\n')
        incomplete = dict(projeto=self.project, plano=plan['sha256'], arvore=snapshot['sha256'],
                          origem='observada_local', tarefa='T1', requisito='R1', criterio='AC1',
                          metodo='python-sintaxe', resultado='passou', tentativa=str(uuid4()), ordem=1)
        body = dict(evento={'evento': record_id(incomplete)}, projeto=self.project, dados=incomplete)
        journal = EvidenceJournal(Settings.load(self.area))
        self.eng('verificar', self.project, 'T1', 'R1', 'AC1')
        with journal.locked() as fd:
            journal._write(fd, body['evento']['evento'] + '.json', dump(dict(corpo=body, sha256=hash_of(body))).encode())
        self.assertEqual(self.eng('reconciliar'), {'invalidos': 1, 'sem_vinculo': 0, 'reconciliados': 0})
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['criterios'][0]['resultado'], 'falhou')

    def test_evidencia_declarada_nao_substitui_atestacao_manual(self):
        self.eng('migrar')
        self.eng('requisito', self.project, 0, data={'id': 'R1', 'tipo': 'nao-funcional', 'titulo': 'Revisão', 'risco': 'alto',
            'criterios': [{'id': 'AC1', 'descricao': 'Revisão humana', 'verificacao': 'manual'}]})
        self.prepare_build()
        snapshot = self.apply_text('T1', 'app.py', 'not_executed = True\n')
        self.eng('relatorio-qualidade', self.project, data=dict(categoria='seguranca', origem='simulada',
            resultado='passou', comando='fixture sintética', ambiente='fixture', versao='1', artefato='fixture', limitacao='sem execução'))
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')
        self.denied('atestar', self.project, 'T1', 'R1', 'AC1', data={'decisao': 'passou', 'nota': 'Sem hash'})
        new_snapshot = self.apply_text('T1', 'app.py', 'not_executed = False\n')
        self.denied('atestar', self.project, 'T1', 'R1', 'AC1', data={'decisao': 'passou', 'nota': 'Árvore antiga',
                                                                    'arvore': snapshot['sha256']})
        self.eng('atestar', self.project, 'T1', 'R1', 'AC1', data={'decisao': 'passou', 'nota': 'Revisão local declarada',
                                                                 'arvore': new_snapshot['sha256']})
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'validado_local')
        self.eng('atestar', self.project, 'T1', 'R1', 'AC1', data={'decisao': 'falhou', 'nota': 'Revisão revogada',
                                                                 'arvore': new_snapshot['sha256']})
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')


    def test_materializacao_falha_sem_publicar_snapshot_parcial(self):
        from unittest.mock import patch
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import engineering_build

        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        proposal = self.eng('estrutura', self.project, 'T1', 'python')
        self.eng('revisar-patch', self.project, proposal['id'], proposal['sha256'], 'aceito')
        built = self.eng('aplicar', self.project, proposal['id'])
        storage = Storage(Settings.load(self.area))
        with patch.object(engineering_build.os, 'fsync', side_effect=OSError('fixture')):
            with self.assertRaises(OSError):
                engineering_build.materialize(storage, self.project, built['sha256'])
        self.assertEqual(list((self.area / 'data').glob('.eng-snapshot-*')), [])


    def test_exportacao_recusa_arvore_de_contexto_anterior(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        snapshot = self.apply_text('T1', 'app.py', 'x = 1\n')
        self.eng('contextualizar', self.project, data={'consulta': 'nova referência'})
        self.denied('materializar', self.project, snapshot['sha256'])
        self.assertEqual(list((self.area / 'data').glob('.eng-snapshot-*')), [])

    def test_exportacao_recusa_workspace_dentro_de_raiz_cadastrada(self):
        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        snapshot = self.apply_text('T1', 'app.py', 'x = 1\n')
        self.cli_ok('projetos', 'adicionar', 'Raiz sobreposta', self.area)
        self.denied('materializar', self.project, snapshot['sha256'])
        self.assertEqual(list((self.area / 'data').glob('.eng-snapshot-*')), [])

    def test_nova_observacao_identica_nao_reutiliza_tentativa_anterior(self):
        from unittest.mock import patch
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import engineering_quality as quality

        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        self.apply_text('T1', 'app.py', 'x = 1\n')
        storage = Storage(Settings.load(self.area))
        first = quality.verify(storage, self.project, 'T1', 'R1', 'AC1')
        artificial = dict(first['dados'], resultado='falhou', falha='SyntaxError')
        observation = {k: v for k, v in artificial.items() if k not in (*quality.BIND_KEYS, 'tentativa', 'ordem')}
        with patch.object(quality, 'measure', return_value=observation):
            quality.verify(storage, self.project, 'T1', 'R1', 'AC1')
        retry = quality.verify(storage, self.project, 'T1', 'R1', 'AC1')
        self.assertNotEqual(first['id'], retry['id'])
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'validado_local')

    def test_replay_atrasado_nao_sobrescreve_ou_oculta_tentativa_nova(self):
        from unittest.mock import patch
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage
        from engrenagem.engines import engineering_quality as quality

        self.eng('migrar')
        self.requirement()
        self.prepare_build()
        self.apply_text('T1', 'app.py', 'x = 1\n')
        storage = Storage(Settings.load(self.area))
        first = quality.verify(storage, self.project, 'T1', 'R1', 'AC1')
        with patch.object(quality, 'apply', return_value=None):
            self.assertRaisesRegex(Exception, 'recibo preservado', quality.verify,
                                   storage, self.project, 'T1', 'R1', 'AC1')
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados']['estado'], 'pendente')
        current = quality.verify(storage, self.project, 'T1', 'R1', 'AC1')
        self.assertGreater(current['dados']['ordem'], first['dados']['ordem'])
        valid = self.eng('validar', self.project, 'T1')['dados']
        self.assertEqual(self.eng('reconciliar')['reconciliados'], 1)
        self.assertEqual(self.eng('reconciliar')['reconciliados'], 0)
        self.assertEqual(self.eng('validar', self.project, 'T1')['dados'], valid)

    def test_contextualizacao_registra_referencias_sem_copiar_trechos(self):
        self.eng('migrar')
        self.requirement()
        plan = self.prepare_build()
        (self.area / 'projeto/README.md').write_text('Projeto fixture contextual\n', encoding='utf-8')
        self.cli_ok('contexto', self.project, 'indexar')
        data = self.eng('contextualizar', self.project, data={'consulta': 'projeto'})['dados']
        self.assertEqual(data['plano'], plan['sha256'])
        self.assertEqual(data['referencias_contexto'], [{'caminho': 'README.md', 'linha': 1}])
        self.assertNotIn('fixture contextual', json.dumps(data))


if __name__ == '__main__':
    unittest.main()
