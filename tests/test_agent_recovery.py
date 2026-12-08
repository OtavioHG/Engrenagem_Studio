"""Falhas operacionais confinadas a workspaces e subprocessos descartáveis."""
from contextlib import closing, contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import errno
import json
import os
import sqlite3
import subprocess
import sys
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines.agent_adapters import LocalText
from engrenagem.engines.agents import AgentEngine
from engrenagem.engines.recovery_journal import Journal
from test_knowledge import ROOT, WorkspaceCase


class RecoveryTests(WorkspaceCase):
    def engine(self):
        self.cli_ok('agentes', 'migrar')
        self.storage = Storage(replace(Settings.load(self.area), busy_timeout_ms=20))
        engine = AgentEngine(self.storage)
        engine.register('worker', 'local-texto', ['contagem', 'normalizacao'])
        return engine

    def job(self, engine, kind='contagem', text='entrada de teste'):
        identifier = engine.enqueue(self.project, kind, text, timeout=3000)['id']
        engine.checkpoint(self.project, identifier, 'aprovar')
        return identifier

    @property
    def spool(self):
        return self.storage.settings.database.parent / Journal(self.storage.settings).name

    def count(self, event):
        with closing(sqlite3.connect(self.storage.settings.database)) as db:
            return db.execute('SELECT count(*) FROM eventos WHERE tipo=?', (f'agentes.{event}',)).fetchone()[0]

    def defer(self, engine, parallel=1):
        with patch.object(engine, '_apply_completion', side_effect=OSError(errno.EIO, 'fixture')):
            with self.assertRaises(OSError):
                engine.execute(self.project, parallel)

    def test_bloqueio_alem_das_retencoes_recupera_saida_sem_reexecutar(self):
        engine = self.engine()
        job = self.job(engine)
        collect = LocalText.collect
        with closing(sqlite3.connect(self.storage.settings.database)) as blocker:
            def hold(adapter, process, *args):
                outcome = collect(adapter, process, *args)
                self.assertEqual(process.returncode, 0)
                blocker.execute('BEGIN IMMEDIATE')
                return outcome

            with patch.object(LocalText, 'collect', hold), self.assertRaises(sqlite3.OperationalError):
                engine.execute(self.project)
            self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'executando')
            blocker.rollback()
        with patch.object(LocalText, 'start', side_effect=AssertionError('não relançar')):
            self.assertEqual(AgentEngine(self.storage).execute(self.project)['processadas'], [])
        task = engine.inspect_task(self.project, job)
        self.assertEqual((task['estado'], task['tentativas']), ('concluida', 1))
        self.assertEqual(task['resultado']['palavras'], 3)
        self.assertEqual(task['processo']['estado'], 'encerrado')

    def test_processo_supervisor_interrompido_apos_publicacao_atomica(self):
        engine = self.engine()
        job = self.job(engine, 'normalizacao', '  teste   recuperação  ')
        fixture = '''
import os, signal, sys
from pathlib import Path
from engrenagem.core.config import Settings
from engrenagem.core.storage import Storage
from engrenagem.engines.agents import AgentEngine
from engrenagem.engines.recovery_journal import Journal
original = Journal.persist
def stop(self, doc):
    original(self, doc)
    os.kill(os.getpid(), signal.SIGKILL)
Journal.persist = stop
AgentEngine(Storage(Settings.load(Path(sys.argv[1])))).execute(sys.argv[2])
'''
        process = subprocess.run([sys.executable, '-B', '-c', fixture, str(self.area), self.project], cwd=ROOT,
                                 capture_output=True, timeout=10)
        self.assertEqual(process.returncode, -9, process.stderr)
        pending, = self.spool.glob('*.json')
        self.assertEqual(self.spool.stat().st_mode & 0o777, 0o700)
        self.assertEqual(pending.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.cli_ok('agentes', 'reconciliar')['reconciliados'], 1)
        self.assertEqual(engine.inspect_task(self.project, job)['resultado'], {'texto': 'teste recuperação'})
        self.assertFalse(pending.exists())

    def test_reinicio_simulado_reconcilia_boot_original(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        with patch('engrenagem.engines.agents.boot_identifier', return_value=str(uuid4())):
            self.assertEqual(engine.claim(self.project, 1), [])
        self.assertEqual(engine.inspect_task(self.project, job)['tentativas'], 1)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'concluida')

    def test_reinicio_sem_diario_nao_reexecuta_worker_ja_iniciado(self):
        engine = self.engine()
        job = self.job(engine)
        with patch.object(Journal, 'persist', side_effect=OSError(errno.ENOSPC, 'fixture')):
            with self.assertRaises(OSError):
                engine.execute(self.project)
        with patch('engrenagem.engines.agents.boot_identifier', return_value=str(uuid4())):
            self.assertEqual(engine.claim(self.project, 1), [])
        task = engine.inspect_task(self.project, job)
        self.assertEqual((task['estado'], task['resultado'], task['tentativas']), ('falhou', None, 1))
        self.assertEqual(task['processo']['metodo'], 'boot_anterior')

    def test_reconciliacao_sem_diario_trata_projeto_arquivado_apos_boot(self):
        engine = self.engine()
        job = self.job(engine)
        with patch.object(Journal, 'persist', side_effect=OSError(errno.ENOSPC, 'fixture')):
            with self.assertRaises(OSError):
                engine.execute(self.project)
        Projects(self.storage).archive(self.project)
        with patch('engrenagem.engines.agents.boot_identifier', return_value=str(uuid4())):
            engine.reconcile()
        task = engine.inspect_task(self.project, job)
        self.assertEqual((task['estado'], task['resultado'], task['processo']['metodo']),
                         ('cancelada', None, 'boot_anterior'))

    def test_atraso_apos_saida_observada_nao_transforma_sucesso_em_retry(self):
        from engrenagem.engines import agents

        engine = self.engine()
        job = self.job(engine)
        collect = LocalText.collect
        delayed = False
        clock = agents.lease_ms

        def collecting(adapter, *args):
            nonlocal delayed
            outcome = collect(adapter, *args)
            self.assertIsNone(outcome[1])
            delayed = True
            return outcome

        with (patch.object(LocalText, 'collect', collecting),
              patch.object(agents, 'lease_ms', side_effect=lambda: clock() + (60000 if delayed else 0))):
            task, = engine.execute(self.project)['processadas']
        self.assertEqual((task['id'], task['estado'], task['tentativas']), (job, 'concluida', 1))

    def test_saida_de_outra_operacao_conserva_prova_sem_resultado(self):
        engine = self.engine()
        job = self.job(engine)
        exchange = LocalText.exchange

        def wrong_kind(*args):
            raw, error = exchange(*args)
            self.assertIsNone(error)
            outcome = json.loads(raw)
            outcome['resultado'] = {'texto': 'fixture'}
            return json.dumps(outcome).encode(), None

        with patch.object(LocalText, 'exchange', staticmethod(wrong_kind)):
            task, = engine.execute(self.project)['processadas']
        self.assertEqual((task['id'], task['erro'], task['resultado']), (job, 'saida_invalida', None))
        self.assertEqual(task['processo']['estado'], 'encerrado')
        self.assertEqual(self.count('processo_encerrado'), 1)

    def test_revogacao_entre_poll_e_escrita_impede_entrega(self):
        from selectors import DefaultSelector

        engine = self.engine()
        job = self.job(engine)
        select = DefaultSelector.select
        revoked = False

        def gate(selector, *args):
            nonlocal revoked
            events = select(selector, *args)
            if not revoked and events:
                engine.enable('worker', False)
                revoked = True
            return events

        with (patch.object(DefaultSelector, 'select', gate),
              patch('engrenagem.engines.agent_adapters.os.write', side_effect=AssertionError('envio após revogação'))):
            task, = engine.execute(self.project)['processadas']
        self.assertTrue(revoked)
        self.assertEqual((task['id'], task['estado'], task['resultado']), (job, 'cancelada', None))

    def test_recusa_banco_gravavel_por_terceiros(self):
        engine = self.engine()
        job = self.job(engine)
        database = self.storage.settings.database
        database.chmod(0o666)
        before = database.read_bytes()
        with self.assertRaises(CoreError):
            engine.checkpoint(self.project, job, 'cancelar')
        self.assertEqual(database.read_bytes(), before)

    def test_init_repetido_sincroniza_publicacao_de_outro_supervisor(self):
        engine = self.engine()
        targets = []
        from engrenagem.core import storage

        original = storage._sync_dir

        def track(path):
            targets.append(path)
            original(path)

        with patch.object(storage, '_sync_dir', track):
            engine.storage.init()
        self.assertEqual(targets, [self.storage.settings.database.parent, self.area])

    def test_configuracao_gravavel_por_outro_usuario_nao_redireciona_replay(self):
        self.engine()
        cfg = self.area / 'config' / 'studio.toml'
        cfg.parent.mkdir()
        cfg.write_text('[studio]\nbanco="data/outro.sqlite3"\n', encoding='utf-8')
        cfg.chmod(0o666)
        with self.assertRaises(CoreError):
            Settings.load(self.area)
        cfg.chmod(0o600)
        cfg.parent.chmod(0o777)
        with self.assertRaises(CoreError):
            Settings.load(self.area)

    def test_retomada_de_criacao_interrompida_do_diretorio_do_diario(self):
        engine = self.engine()
        self.spool.mkdir(mode=0)  # Estado deixado após mkdir sob umask 0777 e antes de chmod.
        self.assertEqual(engine.reconcile()['invalidos'], 0)
        self.assertEqual(self.spool.stat().st_mode & 0o777, 0o700)

    def test_preflight_de_rollback_nao_solte_lock_de_outra_conexao_local(self):
        engine = self.engine()
        storage = engine.storage
        path = storage.settings.database
        connect = storage._connect
        simulated = sqlite3.OperationalError('fixture: preflight detectou rollback quente')
        simulated.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
        check = '''
import sqlite3, sys
from contextlib import closing
with closing(sqlite3.connect(sys.argv[1], timeout=.05)) as conn:
    try:
        conn.execute('BEGIN IMMEDIATE')
    except sqlite3.OperationalError as exc:
        print(exc.sqlite_errorname)
    else:
        print('TRAVA PERDIDA')
'''
        with closing(sqlite3.connect(path)) as competing:
            competing.execute('BEGIN IMMEDIATE')

            @contextmanager
            def transition(db, *, write=False):
                if not write:
                    raise simulated
                try:
                    child = subprocess.run([sys.executable, '-IB', '-c', check, str(path)], cwd=self.area,
                                           capture_output=True, text=True, timeout=5, check=True)
                    self.assertEqual(child.stdout.strip(), 'SQLITE_BUSY')
                finally:
                    competing.rollback()
                with connect(db, write=True) as conn:
                    yield conn

            with patch.object(storage, '_connect', transition), storage.transaction(write=True, recover_hot=True):
                pass

    def test_umask_restritiva_nao_invalida_arquivo_de_saida(self):
        engine = self.engine()
        self.job(engine)
        persist = Journal.persist

        def restrictive(journal, doc):
            previous = os.umask(0o777)
            try:
                return persist(journal, doc)
            finally:
                os.umask(previous)

        with patch.object(Journal, 'persist', restrictive):
            self.defer(engine)
        path, = self.spool.glob('*.json')
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(engine.reconcile()['reconciliados'], 1)

    def test_enospc_na_gravacao_preserva_temporario_e_nao_certifica_saida(self):
        engine = self.engine()
        job = self.job(engine)
        original_fsync = os.fsync

        def full(fd):
            import stat
            if stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.ENOSPC, 'fixture')
            return original_fsync(fd)

        with patch('engrenagem.engines.recovery_journal.os.fsync', full):
            with self.assertRaises(OSError) as failure:
                engine.execute(self.project)
        self.assertEqual(failure.exception.errno, errno.ENOSPC)
        self.assertEqual(engine.reconcile()['invalidos'], 1)
        self.assertEqual(len(list(self.spool.glob('*.tmp'))), 1)
        self.assertEqual(self.count('processo_encerrado'), 0)
        with self.assertRaises(CoreError):
            engine.claim(self.project, 1)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'executando')

    def test_erro_na_transacao_reverte_recibo_evento_e_resultado(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        with closing(sqlite3.connect(self.storage.settings.database)) as db, db:
            db.execute("""CREATE TRIGGER fixture_abort BEFORE INSERT ON agentes_recuperacao
                          BEGIN SELECT RAISE(ABORT, 'fixture'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            engine.reconcile()
        self.assertEqual(self.count('processo_encerrado'), 0)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'executando')
        self.assertEqual(len(list(self.spool.glob('*.json'))), 1)
        with closing(sqlite3.connect(self.storage.settings.database)) as db, db:
            db.execute('DROP TRIGGER fixture_abort')
        self.assertEqual(engine.reconcile()['reconciliados'], 1)

    def test_commit_seguido_de_falha_na_limpeza_e_evento_duplicado(self):
        engine = self.engine()
        job = self.job(engine)
        with patch.object(Journal, 'acknowledge', side_effect=OSError(errno.EIO, 'fixture')):
            with self.assertRaises(OSError):
                engine.execute(self.project)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'concluida')
        self.assertEqual(engine.reconcile()['ja_reconciliados'], 1)
        self.assertEqual(self.count('processo_encerrado'), 1)
        self.assertEqual(self.count('resultado'), 1)

    def test_sigkill_durante_reconciliacao_com_rollback_journal_real(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        db_path = self.storage.settings.database
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute('CREATE TABLE fixture_spill (sample BLOB NOT NULL)')
            db.executemany('INSERT INTO fixture_spill VALUES (zeroblob(16000))', [()] * 80)
        fixture = '''
import os, signal, sys
from pathlib import Path
from engrenagem.core.config import Settings
from engrenagem.core.storage import Storage
from engrenagem.engines.agents import AgentEngine
engine = AgentEngine(Storage(Settings.load(Path(sys.argv[1]))))
original = engine._block
def stop(conn, project):
    original(conn, project)
    conn.execute('PRAGMA cache_size = 2')
    conn.execute('UPDATE fixture_spill SET sample=randomblob(16000)')
    os.kill(os.getpid(), signal.SIGKILL)
engine._block = stop
engine.reconcile()
'''
        process = subprocess.run([sys.executable, '-B', '-c', fixture, str(self.area)], cwd=ROOT,
                                 capture_output=True, timeout=10)
        self.assertEqual(process.returncode, -9, process.stderr)
        self.assertTrue(db_path.with_name(db_path.name + '-journal').is_file())
        self.assertEqual(self.cli_ok('agentes', 'reconciliar')['reconciliados'], 1)
        self.assertEqual(self.count('processo_encerrado'), 1)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'concluida')
        with closing(sqlite3.connect(db_path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM fixture_spill WHERE sample!=zeroblob(16000)').fetchone()[0], 0)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_cancelamento_enquanto_diario_aguarda_sqlite(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        self.cli_ok('agentes', 'cancelar', self.project, job)
        self.assertEqual(engine.reconcile()['reconciliados'], 1)
        task = engine.inspect_task(self.project, job)
        self.assertEqual((task['estado'], task['resultado'], task['processo']['estado']), ('cancelada', None, 'encerrado'))

    def test_revogacao_e_reabilitacao_enquanto_diario_aguarda_sqlite(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        self.cli_ok('agentes', 'desabilitar', 'worker')
        self.cli_ok('agentes', 'habilitar', 'worker')
        self.assertEqual(engine.reconcile()['reconciliados'], 1)
        task = engine.inspect_task(self.project, job)
        self.assertEqual((task['estado'], task['resultado'], task['erro']), ('cancelada', None, 'agente_revogado'))

    def test_corrupcao_preserva_registro_sem_liberar_concessao(self):
        engine = self.engine()
        job = self.job(engine)
        self.defer(engine)
        path, = self.spool.glob('*.json')
        invalid = path.read_bytes().replace(b'"codigo_saida":0', b'"codigo_saida":1')
        path.write_bytes(invalid)
        self.assertEqual(engine.reconcile()['invalidos'], 1)
        with self.assertRaises(CoreError):
            engine.claim(self.project, 1)
        self.assertEqual(path.read_bytes(), invalid)
        self.assertEqual(self.count('processo_encerrado'), 0)
        self.assertEqual(engine.inspect_task(self.project, job)['estado'], 'executando')

    def test_quatro_workers_e_dois_reconciliadores_nao_duplicam(self):
        engine = self.engine()
        engine.storage = Storage(replace(self.storage.settings, busy_timeout_ms=2500))
        jobs = [self.job(engine) for _ in range(4)]
        collecting = Barrier(4, timeout=5)
        collect = LocalText.collect

        def overlap(adapter, *args):
            collecting.wait()
            return collect(adapter, *args)

        with patch.object(LocalText, 'collect', overlap):
            self.defer(engine, parallel=4)
        gate = Barrier(2, timeout=5)

        def recover():
            gate.wait()
            return AgentEngine(Storage(replace(self.storage.settings, busy_timeout_ms=2500))).reconcile()

        with ThreadPoolExecutor(2) as pool:
            reports = [future.result() for future in [pool.submit(recover), pool.submit(recover)]]
        self.assertEqual(sum(report['reconciliados'] for report in reports), 4)
        self.assertEqual(self.count('processo_encerrado'), 4)
        self.assertEqual(self.count('resultado'), 4)
        self.assertEqual(list(self.spool.iterdir()), [])
        self.assertEqual([engine.inspect_task(self.project, job)['tentativas'] for job in jobs], [1] * 4)
