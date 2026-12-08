"""Contratos do laboratório; nenhum teste abre sessão com provedores."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from time import monotonic
import unittest

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.storage import Storage
from test_knowledge import WorkspaceCase


class GateTests(WorkspaceCase):
    def gate(self, **limits):
        from engrenagem.engines.connector_gate import ConnectorGate, Limits
        return ConnectorGate(Storage(Settings.load(self.area)), Limits(**limits))

    def test_recusa_por_padrao_e_sem_recibo_externo(self):
        with self.assertRaisesRegex(CoreError, 'desabilitado'):
            self.gate().reserve('codex', (), 20, 10)
        with self.assertRaisesRegex(CoreError, 'sem executor externo'):
            self.gate(depth=1).reserve('codex', (), 20, 10, external=True)

    def test_recusa_delegacao_por_folhas_e_ciclos(self):
        gate = self.gate(depth=1, tokens=100, microusd=100)
        for ancestors in (('codex',), ('hermes',), ('claude-code', 'codex')):
            with self.assertRaisesRegex(CoreError, 'delegação'):
                gate.reserve('hermes', ancestors, 20, 10)
        self.assertEqual(gate.reserve('hermes', (), 20, 10)['profundidade'], 1)

    def test_limite_concorrente_duravel_e_sem_reuso_do_mesmo_conector(self):
        def try_reserve(provider):
            try:
                return self.gate(depth=1, concurrency=1, tokens=100, microusd=100).reserve(provider, (), 20, 10)
            except CoreError:
                return None
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(try_reserve, ('codex', 'hermes')))
        winner, = (r['provedor'] for r in results if r)
        gate = self.gate(depth=1, concurrency=1, tokens=100, microusd=100)
        with self.assertRaisesRegex(CoreError, 'concorrência'):
            gate.reserve('claude-code', (), 20, 10)
        gate.finish(winner, 'saida_observada')
        gate.finish(winner, 'saida_observada')
        with self.assertRaisesRegex(CoreError, 'tentativa já reservada'):
            gate.reserve(winner, (), 20, 10)
        self.assertEqual(gate.reserve('claude-code', (), 20, 10)['provedor'], 'claude-code')

    def test_reserva_de_orcamento_nao_estorna_ao_finalizar(self):
        gate = self.gate(depth=1, tokens=39, microusd=30)
        gate.reserve('codex', (), 20, 10)
        gate.finish('codex', 'saida_observada')
        with self.assertRaisesRegex(CoreError, 'orçamento'):
            gate.reserve('hermes', (), 20, 10)
        gate.reserve('hermes', (), 19, 20)
        gate.finish('hermes', 'saida_observada')
        with self.assertRaisesRegex(CoreError, 'orçamento'):
            gate.reserve('claude-code', (), 1, 1)

    def test_sem_confirmacao_nao_libera_vaga(self):
        gate = self.gate(depth=1, tokens=100, microusd=100)
        gate.reserve('codex', (), 20, 10)
        with self.assertRaises(CoreError):
            gate.finish('codex', 'timeout')
        with self.assertRaisesRegex(CoreError, 'concorrência'):
            self.gate(depth=1, tokens=100, microusd=100).reserve('hermes', (), 20, 10)

    def test_primeira_reserva_fixa_a_politica_para_todo_o_banco(self):
        self.gate(depth=1, concurrency=1, tokens=30, microusd=40).reserve('hermes', (), 20, 10)
        alternate = self.gate(depth=1, concurrency=2, tokens=60, microusd=80)
        with self.assertRaisesRegex(CoreError, 'política'):
            alternate.reserve('codex', (), 20, 10)


class AdapterOutputTests(unittest.TestCase):
    def test_cli_plano_nao_cria_banco_e_nao_aceita_recursao(self):
        from tempfile import TemporaryDirectory
        from test_knowledge import ROOT


        with TemporaryDirectory() as area:
            argv = [sys.executable, '-B', '-m', 'engrenagem', '--workspace', area,
                    'agentes', 'plano-conector', 'codex']
            result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((Path(area) / 'data').exists())
            denied = subprocess.run([*argv, '--profundidade', '2'], cwd=ROOT, capture_output=True, timeout=10)
            self.assertEqual(denied.returncode, 2)

    def test_planos_dos_tres_sao_folhas_sem_execucao_e_com_aviso_de_custo(self):
        from engrenagem.engines.connector_gate import manifest

        for provider in ('hermes', 'codex', 'claude-code'):
            plan = manifest(provider, depth=1, concurrency=1, tokens=8000, microusd=50000)
            self.assertEqual(plan['provedor'], provider)
            self.assertEqual(plan['dados'], 'Responda somente com OK.')
            self.assertEqual(plan['retentativas'], 0)
            self.assertEqual(plan['delegacao'], 'proibida')
            self.assertFalse(plan['execucao_habilitada'])
            self.assertFalse(plan['orcamento_remoto_garantido'])
            self.assertNotIn('--yolo', plan['argv_interno'])
            self.assertNotIn('--dangerously-skip-permissions', plan['argv_interno'])

    def test_registro_de_saida_distingue_tokens_ausentes_e_excessivos(self):
        from engrenagem.engines.connector_gate import interpret
        self.assertEqual(interpret('hermes', b'OK\n', 0, 16)['tokens_observados'], None)
        out = b'{"type":"result","subtype":"success","is_error":false,"num_turns":1,"result":"OK","usage":{"input_tokens":2,"cache_read_input_tokens":14,"output_tokens":1}}'
        with self.assertRaisesRegex(CoreError, 'orçamento'):
            interpret('claude-code', out, 0, 16)
        self.assertEqual(interpret('claude-code', out, 0, 17)['tokens_observados'], 17)

    def test_rejeita_evento_de_ferramenta_mesmo_com_resposta_ok(self):
        from engrenagem.engines.connector_gate import interpret
        fixture = (b'{"type":"turn.started"}\n'
                   b'{"type":"item.completed","item":{"type":"command_execution"}}\n'
                   b'{"type":"item.completed","item":{"type":"agent_message","text":"OK"}}\n'
                   b'{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":1}}\n')
        with self.assertRaises(CoreError):
            interpret('codex', fixture, 0, 16)

    def test_recusa_chaves_duplicadas_mesmo_se_ultimo_valor_for_valido(self):
        from engrenagem.engines.connector_gate import interpret

        codex = (b'{"type":"turn.started"}\n'
                 b'{"type":"item.completed","item":{"type":"command_execution","type":"agent_message","text":"OK"}}\n'
                 b'{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":1}}\n')
        claude = (b'{"type":"result","subtype":"success","is_error":true,"is_error":false,'
                  b'"num_turns":1,"result":"OK","usage":{"input_tokens":10,"output_tokens":1}}')
        for provider, raw in (('codex', codex), ('claude-code', claude)):
            with self.subTest(provider=provider), self.assertRaisesRegex(CoreError, 'resposta sintética inválida'):
                interpret(provider, raw, 0, 16)


class ContainmentProbeTests(unittest.TestCase):
    def test_prontidao_parcial_nao_bloqueia_ate_fim_da_linha(self):
        from scripts.validar_confinamento_033 import await_ready

        fixture = 'import os,time; os.write(1,b"pr"); time.sleep(2)'
        with subprocess.Popen([sys.executable, '-IB', '-c', fixture], stdout=subprocess.PIPE) as proc:
            try:
                started = monotonic()
                with self.assertRaisesRegex(RuntimeError, 'prontidão'):
                    await_ready(proc, timeout=.2)
                self.assertLess(monotonic() - started, 1.5)
            finally:
                proc.kill()

    def test_codigo_de_saida_errado_nao_vira_sucesso_com_python_otimizado(self):
        from test_knowledge import ROOT

        fixture = '''
import sys
from scripts import validar_confinamento_033 as probe
child = 'import signal,time; signal.signal(signal.SIGTERM, lambda *_: exit(0)); print("pronto",flush=True); time.sleep(5)'
probe.sandbox = lambda: [sys.executable, '-IB', '-c', child]
probe.check('cancelamento')
'''
        result = subprocess.run([sys.executable, '-OB', '-c', fixture], cwd=ROOT, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'inesperado', result.stderr)
        self.assertEqual(result.stdout, b'')

    def test_limpeza_do_descendente_acontece_antes_de_coletar_lider(self):
        from test_knowledge import ROOT

        fixture = '''
import os, selectors, sys, tempfile
from pathlib import Path
from scripts import validar_confinamento_033 as probe
child = """
import os,signal,sys,time
from pathlib import Path
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
pid = os.fork()
if not pid:
    time.sleep(6)  # Limite da fixture se a limpeza não funcionar.
    sys.exit(0)
Path(sys.argv[1]).write_text(str(pid))
print('pronto', flush=True)
time.sleep(6)
"""
with tempfile.TemporaryDirectory(dir=sys.argv[1]) as temp:
    path = Path(temp) / 'child'
    probe.sandbox = lambda: [sys.executable, '-IB', '-c', child, str(path)]
    kill_group = os.killpg
    def witness(pgid, sig):
        # Sem prova do líder ainda coletável, não use o PGID. A fixture
        # descendente tem prazo próprio e sai sem sinalização nesse caminho.
        info = os.waitid(os.P_PID, pgid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
        if info is None:
            raise RuntimeError('líder não observado')
        fd = os.pidfd_open(int(path.read_text()))
        try:
            kill_group(pgid, sig)
            with selectors.DefaultSelector() as watch:
                watch.register(fd, selectors.EVENT_READ)
                if not watch.select(2):
                    raise RuntimeError('descendente sobreviveu à limpeza')
        finally:
            os.close(fd)
        print('líder reservado; descendente encerrado')
    probe.os.killpg = witness
    try:
        probe.check('cancelamento')
    except RuntimeError as exc:
        if 'inesperado' not in str(exc):
            raise
    else:
        raise RuntimeError('era esperado código de saída inesperado')
'''
        from tempfile import gettempdir

        result = subprocess.run([sys.executable, '-OB', '-c', fixture, gettempdir()], cwd=ROOT,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.decode().strip(), 'líder reservado; descendente encerrado')
