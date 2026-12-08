"""Registro, seleção local e fila supervisionada com concessões duráveis."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sqlite3
from subprocess import TimeoutExpired
from time import monotonic_ns, sleep, time_ns
from uuid import uuid4

from ..core.config import CoreError
from ..core.events import publish
from .agent_adapters import ADAPTERS, LOCAL_CAPABILITIES, LocalText, lease_ms, probe, valid_result
from .agent_schema import session
from .context import Context
from .memory import Memory
from .recovery_journal import Journal, completion
from .text_policy import checked, limit_of

LEVELS = ('assistido', 'colaborativo', 'delegado', 'autonomo')
MODES = ('amador', 'profissional', 'aprendiz')
SLOT = 4
AGENT_ID = re.compile(r'[a-z][a-z0-9-]{0,47}')
CLAIM_MARGIN_MS = 2000
FINALIZE_RETRY_DELAYS = (0.025, 0.050, 0.100)


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def now_ms():
    return time_ns() // 1_000_000


@lru_cache(maxsize=1)
def boot_identifier():
    return Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()


def fields(row):
    output = dict(row)
    for name in ('dados', 'concessao', 'expira', 'boot', 'ordem'):
        output.pop(name, None)
    for name in ('resultado', 'decisao'):
        if output.get(name) is not None:
            output[name] = json.loads(output[name])
    return output


def audit(conn, row, state, **extra):
    publish(conn, 'agentes.' + state, row['id'], {'projeto': row['projeto'], **extra})


def process_view(conn, row):
    process = conn.execute('SELECT concessao,estado,metodo,consumo FROM agentes_processos WHERE projeto=? AND tarefa=?',
                           (row['projeto'], row['id'])).fetchone()
    if process and row['concessao'] is not None and process['concessao'] != row['concessao']:
        process = None
    state = process['estado'] if process else ('nao_iniciado' if not row['tentativas'] else 'sem_telemetria')
    return dict(fields(row), processo={'estado': state, 'metodo': process['metodo'] if process else None,
                                      'consumo': json.loads(process['consumo']) if process and process['consumo'] else None,
                                      'resultado_invalidado': row['estado'] == 'cancelada'})


def request_stop(conn, row):
    conn.execute('''UPDATE agentes_processos SET estado='encerramento_solicitado' WHERE projeto=?
                    AND tarefa=? AND concessao=? AND estado='em_execucao' ''',
                 (row['projeto'], row['id'], row['concessao']))


class AgentEngine:
    def __init__(self, storage):
        self.storage = storage

    def register(self, agent, adapter, specialties, *, provider=None, model=None, cost=None):
        if not AGENT_ID.fullmatch(agent) or adapter not in ADAPTERS:
            raise CoreError('id ou adaptador inválido')
        if not 1 <= len(specialties) <= 16:
            raise CoreError('informe de 1 a 16 especialidades')
        for item in specialties:
            checked(item, 64, 'especialidade')
        if cost is not None and not 0 <= cost <= 10**9:
            raise CoreError('custo fora dos limites')
        native = adapter == 'local-texto'
        if native and (provider is not None or model is not None or cost is not None):
            raise CoreError('o worker local não usa provedor de modelo ou custo declarado')
        profile = {'provedor': checked(provider, 80, 'provedor') if provider else ('studio' if native else adapter),
                   'modelo': checked(model, 120, 'modelo') if model else None,
                   'especialidades': sorted(set(specialties)),
                   'custo_estimado_microusd': 0 if native else cost,
                   'ferramentas': [], 'permissoes': ['texto:processar'] if native else [],
                   'limites': {'cpu_s': 1, 'espaco_enderecamento_mib': 96, 'entrada_bytes': 8192, 'tokens_modelo': 0} if native else None}
        with session(self.storage, write=True) as conn:
            if conn.execute('SELECT 1 FROM agentes_registro WHERE id = ?', (agent,)).fetchone():
                raise CoreError('agente já registrado')
            conn.execute('INSERT INTO agentes_registro VALUES (?, ?, ?, 1)', (agent, adapter, compact(profile)))
            publish(conn, 'agentes.registrado', agent, {'adaptador': adapter})
        return self.diagnose(agent)

    def _agent_info(self, conn, row, project):
        history = None
        if project is not None:
            history = dict(conn.execute('''SELECT count(*) AS tarefas,
                count(CASE WHEN estado = 'concluida' THEN 1 END) AS concluidas,
                count(CASE WHEN estado = 'falhou' THEN 1 END) AS falhas,
                CAST(avg(CASE WHEN estado = 'concluida' THEN duracao END) AS INTEGER) AS duracao_media_ms
                FROM agentes_tarefas WHERE projeto = ? AND agente = ?''', (project, row['id'])).fetchone())
        data = probe(row['adaptador'])
        if not row['ativo']:
            data.update(execucao='bloqueada', disponivel=False, motivo='registro desabilitado')
        return {'id': row['id'], 'adaptador': row['adaptador'], 'ativo': bool(row['ativo']),
                **json.loads(row['perfil']), **data, 'historico_projeto': history}

    def diagnose(self, identifier=None, *, project=None, after='', limit=100):
        limit_of(limit)
        if after and not AGENT_ID.fullmatch(after):
            raise CoreError('cursor de agente inválido')
        with session(self.storage, project) as conn:
            if identifier is None:
                return [self._agent_info(conn, row, project) for row in conn.execute(
                    'SELECT * FROM agentes_registro WHERE id > ? ORDER BY id LIMIT ?', (after, limit))]
            row = conn.execute('SELECT * FROM agentes_registro WHERE id = ?', (identifier,)).fetchone()
            if row is None:
                raise CoreError('agente não encontrado')
            return self._agent_info(conn, row, project)

    def enable(self, agent, active):
        with session(self.storage, write=True) as conn:
            if not conn.execute('UPDATE agentes_registro SET ativo = ? WHERE id = ?', (int(active), agent)).rowcount:
                raise CoreError('agente não encontrado')
            publish(conn, 'agentes.estado', agent, {'ativo': active})
            if not active:
                running = conn.execute("SELECT * FROM agentes_tarefas WHERE agente=? AND estado='executando'", (agent,)).fetchall()
                for row in running:
                    conn.execute("UPDATE agentes_tarefas SET estado='cancelada', erro='agente_revogado' WHERE ordem=?", (row['ordem'],))
                    request_stop(conn, row)
                    audit(conn, row, 'cancelada', motivo='agente_revogado')
                for project in {row['projeto'] for row in running}:
                    self._block(conn, project)
        return self.diagnose(agent)

    def policy(self, project, level, mode):
        if level not in LEVELS or mode not in MODES:
            raise CoreError('nível ou modo inválido')
        with session(self.storage, project, write=True) as conn:
            conn.execute('''INSERT INTO agentes_politica VALUES (?, ?, ?) ON CONFLICT(projeto)
                         DO UPDATE SET nivel = excluded.nivel, modo = excluded.modo''', (project, level, mode))
            publish(conn, 'agentes.politica', project, {'nivel': level, 'modo': mode})
        return {'projeto': project, 'nivel': level, 'modo': mode, 'aprovacao_obrigatoria': True}

    def prepare_context(self, project, query, budget):
        """Prévia local para inspeção humana, nunca transmissão nem execução."""
        limit_of(budget, 2048)
        indexed = Context(self.storage, project).search(query, budget=budget // 2 or 1, limit=4)
        remaining = budget - indexed['uso_estimado']
        knowledge = Memory(self.storage, project).search(query, state='confirmado', limit=4)
        snippets = []
        for note in knowledge['resultados']:
            if remaining <= 0:
                break
            snippet = note['texto'].encode()[:remaining].decode('utf-8', 'ignore')
            if not snippet:
                continue
            snippets.append({'id': note['id'], 'versao': note['versao'], 'texto': snippet})
            remaining -= len(snippet.encode())
        return {'projeto': project, 'geracao': indexed['geracao'], 'trechos': indexed['trechos'], 'memorias': snippets,
                'uso_estimado': budget - remaining, 'orcamento': budget, 'transmitido': False}

    def enqueue(self, project, kind, text, *, deps=(), timeout=2000, attempts=2, specialty=None, complexity=1):
        checked(text, 8192, 'texto da tarefa', multiline=True)
        if kind not in LOCAL_CAPABILITIES:
            raise CoreError('operação não executável; somente processamento textual local autorizado')
        if not 1 <= timeout <= 5000 or not 1 <= attempts <= 3 or not 1 <= complexity <= 3 or len(deps) > 8:
            raise CoreError('limites inválidos de prazo, complexidade, tentativas ou dependências')
        identifier = str(uuid4())
        with session(self.storage, project, write=True) as conn:
            records = conn.execute("SELECT * FROM agentes_registro WHERE ativo = 1 AND adaptador = 'local-texto' ORDER BY id")
            candidates = [self._agent_info(conn, row, project) for row in records]
            capable = [a for a in candidates if kind in a['capacidades_verificadas'] and
                       (specialty is None or specialty in a['especialidades'])]
            if not capable:
                raise CoreError('nenhum agente disponível com a capacidade e especialidade solicitadas')
            capable.sort(key=lambda a: (kind not in a['especialidades'], a['historico_projeto']['falhas'],
                                        -a['historico_projeto']['concluidas'], a['id']))
            picked = capable[0]
            for earlier in set(deps):
                self._task(conn, project, earlier)
            policy = conn.execute('SELECT nivel, modo FROM agentes_politica WHERE projeto = ?', (project,)).fetchone()
            decision = {'politica': dict(policy) if policy else {'nivel': 'assistido', 'modo': 'amador'},
                        'candidatos': len(capable), 'especialidade': specialty, 'complexidade_declarada': complexity,
                        'entrada_bytes': len(text.encode()), 'criterio': 'capacidade local, especialidade, histórico do projeto e id',
                        'aprovacao_obrigatoria': True, 'custo_provedor_microusd': 0}
            conn.execute('''INSERT INTO agentes_tarefas(projeto,id,agente,tipo,dados,estado,max_tentativas,prazo_ms,criado,decisao)
                         VALUES (?,?,?,?,?,'aguardando_aprovacao',?,?,?,?)''',
                         (project, identifier, picked['id'], kind, text, attempts, timeout, now_ms(), compact(decision)))
            conn.executemany('INSERT INTO agentes_dependencias VALUES (?,?,?)', [(project, identifier, dep) for dep in sorted(set(deps))])
            row = self._task(conn, project, identifier)
            audit(conn, row, 'enfileirada', agente=picked['id'])
            self._block(conn, project)
            return fields(self._task(conn, project, identifier))

    @staticmethod
    def _task(conn, project, identifier):
        row = conn.execute('SELECT * FROM agentes_tarefas WHERE projeto = ? AND id = ?', (project, identifier)).fetchone()
        if row is None:
            raise CoreError('tarefa não encontrada neste projeto')
        return row

    def tasks(self, project, after=0, limit=50):
        limit_of(limit)
        if not 0 <= after <= 2**63 - 1:
            raise CoreError('cursor inválido')
        with session(self.storage, project) as conn:
            rows = conn.execute('SELECT * FROM agentes_tarefas WHERE projeto = ? AND ordem > ? ORDER BY ordem LIMIT ?',
                                (project, after, limit)).fetchall()
            return [dict(fields(row), cursor=row['ordem']) for row in rows]

    def inspect_task(self, project, identifier):
        with session(self.storage, project) as conn:
            row = self._task(conn, project, identifier)
            return dict(process_view(conn, row), texto=row['dados'])

    @staticmethod
    def _block(conn, project):
        while True:
            rows = conn.execute('''SELECT DISTINCT t.* FROM agentes_tarefas t
                 JOIN agentes_dependencias d ON d.projeto = t.projeto AND d.tarefa = t.id
                 JOIN agentes_tarefas prior ON prior.projeto = d.projeto AND prior.id = d.requisito
                 WHERE t.projeto = ? AND t.estado IN ('aguardando_aprovacao','pronta')
                 AND prior.estado IN ('cancelada','falhou','bloqueada') ORDER BY t.ordem''', (project,)).fetchall()
            if not rows:
                return
            for row in rows:
                conn.execute("UPDATE agentes_tarefas SET estado = 'bloqueada', erro = 'dependencia_terminal' WHERE ordem = ?", (row['ordem'],))
                audit(conn, row, 'bloqueada')

    def checkpoint(self, project, identifier, action, *, idempotent=False):
        if action not in {'aprovar', 'cancelar'}:
            raise CoreError('checkpoint inválido')
        with session(self.storage, project, write=True, active=action == 'aprovar') as conn:
            row = self._task(conn, project, identifier)
            if idempotent and action == 'cancelar' and row['estado'] == 'cancelada':
                return process_view(conn, row)
            allowed, state = ({'aguardando_aprovacao'}, 'pronta') if action == 'aprovar' else (
                {'aguardando_aprovacao', 'pronta', 'executando'}, 'cancelada')
            if row['estado'] not in allowed:
                raise CoreError('transição não permitida no estado atual')
            conn.execute('UPDATE agentes_tarefas SET estado = ? WHERE ordem = ?', (state, row['ordem']))
            if state == 'cancelada':
                request_stop(conn, row)
            audit(conn, row, 'aprovada' if action == 'aprovar' else state)
            self._block(conn, project)
            row = self._task(conn, project, identifier)
            return process_view(conn, row) if state == 'cancelada' else fields(row)

    def review(self, project, identifier, reviewer, verdict, report):
        if not AGENT_ID.fullmatch(reviewer) or verdict not in {'aceito', 'rejeitado'}:
            raise CoreError('revisor ou veredito inválido')
        checked(report, 2048, 'parecer', multiline=True)
        with session(self.storage, project, write=True) as conn:
            row = self._task(conn, project, identifier)
            if row['estado'] != 'concluida' or row['agente'] == reviewer:
                raise CoreError('revisão requer tarefa concluída e outro revisor declarado')
            stamp = now_ms()
            added = conn.execute('INSERT INTO agentes_revisoes(projeto,tarefa,revisor,veredito,parecer,registrado) VALUES (?,?,?,?,?,?)',
                                 (project, identifier, reviewer, verdict, report, stamp))
            audit(conn, row, 'revisada', revisor=reviewer, veredito=verdict)
        return {'tarefa': identifier, 'revisor': reviewer, 'veredito': verdict, 'parecer': report,
                'registrado': stamp, 'cursor': added.lastrowid}

    def reviews(self, project, identifier, after=0, limit=50):
        limit_of(limit)
        if not 0 <= after <= 2**63 - 1:
            raise CoreError('cursor inválido')
        with session(self.storage, project) as conn:
            self._task(conn, project, identifier)
            return [dict(row) for row in conn.execute('''SELECT tarefa,revisor,veredito,parecer,registrado,ordem AS cursor
                         FROM agentes_revisoes WHERE projeto=? AND tarefa=? AND ordem>? ORDER BY ordem LIMIT ?''',
                                                       (project, identifier, after, limit))]

    def _recover(self, conn, project, stamp):
        boot = boot_identifier()
        rows = conn.execute('''SELECT * FROM agentes_tarefas WHERE projeto=? AND concessao IS NOT NULL
                            AND (boot IS NOT ? OR expira<=?)''', (project, boot, stamp)).fetchall()
        for row in rows:
            old_boot = row['boot'] != boot
            worker = conn.execute('''SELECT estado FROM agentes_processos WHERE projeto=? AND tarefa=? AND concessao=?''',
                                  (project, row['id'], row['concessao'])).fetchone()
            if not old_boot:
                if worker is not None and worker['estado'] != 'encerrado':
                    if worker['estado'] != 'sem_confirmacao':
                        conn.execute("UPDATE agentes_processos SET estado='sem_confirmacao' WHERE projeto=? AND tarefa=? AND concessao=?",
                                     (project, row['id'], row['concessao']))
                        audit(conn, row, 'processo_sem_confirmacao')
                    continue  # Não libera a vaga nem repete a tarefa sem confirmar a saída.
            if old_boot and worker is not None and worker['estado'] != 'encerrado':
                conn.execute('''UPDATE agentes_processos SET estado='encerrado',metodo='boot_anterior'
                                WHERE projeto=? AND tarefa=? AND concessao=?''',
                             (project, row['id'], row['concessao']))
            if row['estado'] == 'executando':
                error = ('autorizacao_revogada' if not self._allowed(conn, row) else
                         'saida_nao_registrada' if worker is not None else 'concessao_expirada')
                self._finish(conn, row, None, error, event='recuperada')
            else:
                self._clear(conn, row)
        self._block(conn, project)

    def claim(self, project, maximum):
        limit_of(maximum, SLOT)
        recovery = self._reconcile_events()
        if recovery['pendencias'] or recovery['invalidos']:
            raise CoreError('diário de recuperação exige triagem; execute agentes reconciliar')
        with session(self.storage, project, write=True, recover_hot=True) as conn:
            stamp = lease_ms()
            self._recover_expired(conn, stamp, project)
            boot = boot_identifier()
            occupied = conn.execute('SELECT count(*) FROM agentes_tarefas WHERE concessao IS NOT NULL').fetchone()[0]
            count = max(0, min(maximum, SLOT - occupied))
            rows = conn.execute('''SELECT t.* FROM agentes_tarefas t JOIN agentes_registro a ON a.id = t.agente
                WHERE t.projeto=? AND t.estado='pronta' AND a.ativo=1 AND a.adaptador='local-texto'
                AND NOT EXISTS (SELECT 1 FROM agentes_dependencias d JOIN agentes_tarefas r
                                ON r.projeto=d.projeto AND r.id=d.requisito
                                WHERE d.projeto=t.projeto AND d.tarefa=t.id AND r.estado!='concluida')
                ORDER BY t.ordem LIMIT ?''', (project, count)).fetchall()
            claimed = []
            for row in rows:
                lease = str(uuid4())
                conn.execute("UPDATE agentes_tarefas SET estado='executando', tentativas=tentativas+1, concessao=?, expira=?, boot=? WHERE ordem=?",
                             (lease, stamp + row['prazo_ms'] + CLAIM_MARGIN_MS, boot, row['ordem']))
                audit(conn, row, 'iniciada', tentativa=row['tentativas'] + 1)
                claimed.append(dict(row, concessao=lease))
            return claimed

    def _recover_expired(self, conn, stamp, project=None):
        expired = {row[0] for row in conn.execute('''SELECT DISTINCT projeto FROM agentes_tarefas
                     WHERE concessao IS NOT NULL AND (boot IS NOT ? OR expira<=?)''', (boot_identifier(), stamp))}
        if project is not None:
            expired.add(project)
        for identifier in sorted(expired):
            self._recover(conn, identifier, stamp)

    @staticmethod
    def _clear(conn, row):
        conn.execute('UPDATE agentes_tarefas SET concessao=NULL, expira=NULL, boot=NULL WHERE ordem=?', (row['ordem'],))

    @staticmethod
    def _allowed(conn, row):
        return conn.execute('''SELECT 1 FROM agentes_registro a, projetos p WHERE a.id=? AND a.ativo=1
               AND a.adaptador='local-texto' AND p.id=? AND p.estado='ativo' ''', (row['agente'], row['projeto'])).fetchone()

    def _finish(self, conn, row, result, error, elapsed=None, *, event='resultado'):
        if error == 'autorizacao_revogada':
            state = 'cancelada'
        else:
            retryable = error not in {'saida_nao_registrada', 'estado_sqlite_indisponivel'}
            state = 'concluida' if error is None else (
                'pronta' if retryable and row['tentativas'] < row['max_tentativas'] else 'falhou')
        conn.execute('''UPDATE agentes_tarefas SET estado=?, resultado=?, erro=?, duracao=?,
                     concessao=NULL, expira=NULL, boot=NULL WHERE ordem=?''',
                     (state, compact(result) if result is not None else None, error, elapsed, row['ordem']))
        audit(conn, row, event, estado=state, tentativa=row['tentativas'])

    def _run_one(self, task):
        adapter = LocalText()
        start = monotonic_ns()
        process = None
        usage, stop_method = None, None
        cancelled, revoked = None, None
        started = None
        observed = None

        def should_stop(conn):
            nonlocal cancelled, revoked
            live = self._task(conn, task['projeto'], task['id'])
            cancelled = live['estado'] == 'cancelada'
            revoked = live['erro'] == 'agente_revogado' or not self._allowed(conn, live)
            return live['concessao'] != task['concessao'] or live['estado'] != 'executando' or revoked

        def stop_requested():
            with session(self.storage, task['projeto']) as read:
                return should_stop(read)

        def write_chunk(fd, chunk):
            # Só uma escrita não bloqueante por transação; nenhum wait/select sob o lock.
            with session(self.storage, task['projeto'], write=True, active=False) as conn:
                if should_stop(conn):
                    return None
                return 0 if deadline <= lease_ms() else os.write(fd, chunk)

        def observe(stamp):
            nonlocal observed
            observed = stamp

        try:
            with ExitStack() as worker:
                with session(self.storage, task['projeto'], write=True, active=False) as conn:
                    current = self._task(conn, task['projeto'], task['id'])
                    if current['concessao'] != task['concessao']:
                        return fields(current)
                    if conn.execute('''SELECT 1 FROM agentes_processos WHERE projeto=? AND tarefa=? AND concessao=?''',
                                    (current['projeto'], current['id'], current['concessao'])).fetchone():
                        return process_view(conn, current)
                    if current['estado'] != 'executando':
                        self._clear(conn, current)
                        return fields(current)
                    deadline = current['expira'] - CLAIM_MARGIN_MS
                    reason = None
                    if not self._allowed(conn, current):
                        reason = 'autorizacao_revogada'
                    elif current['boot'] != boot_identifier() or deadline <= lease_ms():
                        reason = 'prazo_de_inicio_expirado'
                    if reason is not None:
                        self._finish(conn, current, None, reason)
                        self._block(conn, current['projeto'])
                        return fields(self._task(conn, task['projeto'], task['id']))
                    process = worker.enter_context(adapter.start())
                    conn.execute('''INSERT INTO agentes_processos(projeto,tarefa,concessao,estado) VALUES (?,?,?,'em_execucao')
                        ON CONFLICT(projeto,tarefa) DO UPDATE SET concessao=excluded.concessao,
                        estado=excluded.estado,metodo=NULL,consumo=NULL''',
                                 (current['projeto'], current['id'], current['concessao']))
                started = current  # Nenhum payload antes do commit da partida.
                remaining = deadline - lease_ms()
                if remaining <= 0:
                    result, error = None, 'timeout'
                    stop_method = adapter.stop(process)
                else:
                    result, error, usage, stop_method = adapter.collect(
                        process, current['tipo'], current['dados'], remaining, stop_requested,
                        write_chunk, observe, deadline)
        except TimeoutExpired:
            result, error = None, 'timeout'
        except sqlite3.Error:
            if started is None:
                raise
            result, error = None, 'estado_sqlite_indisponivel'
        except (OSError, ValueError):
            result, error = None, 'falha_do_worker'
        elapsed = (monotonic_ns() - start) // 1_000_000
        if started is None or process is None or process.returncode is None:
            return self._record_unconfirmed(task, process, error, elapsed)

        journal = Journal(self.storage.settings)
        doc = completion(started, process.returncode, observed if observed is not None else lease_ms(), elapsed,
                         stop_method if stop_method in {'sigterm', 'sigkill'} else 'saida_observada',
                         usage, result, error, cancelled, revoked)
        journal.persist(doc)
        for delay in (*FINALIZE_RETRY_DELAYS, None):
            try:
                outcome, view = self._apply_completion(doc)
                if outcome == 'pendente':
                    raise CoreError('evento de recuperação sem vínculo confirmado; preservado')
                journal.acknowledge(doc)
                return view
            except sqlite3.OperationalError as exc:
                code = getattr(exc, 'sqlite_errorcode', 0)
                if code & 0xff != sqlite3.SQLITE_BUSY or delay is None:
                    raise
                # A sessão anterior já desfez a transação. Releia estado e
                # permissões; não reivindique a tarefa nem reinicie o filho.
                sleep(delay)
        raise AssertionError('política de finalização sem última tentativa')

    def _record_unconfirmed(self, task, process, error, elapsed):
        with session(self.storage, task['projeto'], write=True, active=False) as conn:
            current = self._task(conn, task['projeto'], task['id'])
            if current['concessao'] != task['concessao']:
                return process_view(conn, current)
            if current['estado'] != 'executando':
                pending = conn.execute('''SELECT 1 FROM agentes_processos WHERE projeto=? AND tarefa=?
                                          AND concessao=? AND estado<>'encerrado' ''',
                                       (task['projeto'], task['id'], task['concessao'])).fetchone()
                if not pending:
                    self._clear(conn, current)
                return process_view(conn, current)
            if process is not None:
                conn.execute("UPDATE agentes_processos SET estado='sem_confirmacao' WHERE projeto=? AND tarefa=? AND concessao=?",
                             (task['projeto'], task['id'], task['concessao']))
                return process_view(conn, current)
            if current['boot'] != boot_identifier() or lease_ms() >= current['expira']:
                self._recover(conn, task['projeto'], lease_ms())
                return fields(self._task(conn, task['projeto'], task['id']))
            if not self._allowed(conn, current):
                error = 'autorizacao_revogada'
            self._finish(conn, current, None, error, elapsed)
            self._block(conn, task['projeto'])
            return process_view(conn, self._task(conn, task['projeto'], task['id']))

    def _apply_completion(self, doc):
        entry = doc['corpo']['evento']
        project, task, execution = (entry[k] for k in ('projeto', 'tarefa', 'execucao'))
        with session(self.storage, write=True, recover_hot=True) as conn:
            current = conn.execute('SELECT * FROM agentes_tarefas WHERE projeto=? AND id=?',
                                   (project, task)).fetchone()
            receipt = conn.execute('SELECT sha256 FROM agentes_recuperacao WHERE evento=?', (execution,)).fetchone()
            if receipt is not None:
                if receipt[0] != doc['sha256']:
                    return 'pendente', None
                return 'ja_reconciliado', process_view(conn, current) if current else None
            if current is None or current['concessao'] != execution or current['boot'] != entry['boot']:
                return 'pendente', None
            result, error = doc['corpo']['resultado'], entry['erro']
            if result is not None and not valid_result(current['tipo'], result):
                return 'pendente', None
            updated = conn.execute('''UPDATE agentes_processos SET estado='encerrado',metodo=?,consumo=?
                                      WHERE projeto=? AND tarefa=? AND concessao=?''',
                                   (entry['metodo'], compact(entry['consumo']) if entry['consumo'] is not None else None,
                                    project, task, execution))
            if not updated.rowcount:
                return 'pendente', None
            cancelled = current['estado'] == 'cancelada' or entry['cancelamento_observado'] is True
            revoked = (entry['revogacao_observada'] is True or current['erro'] == 'agente_revogado'
                       or not self._allowed(conn, current))
            audit(conn, current, 'processo_encerrado', metodo=entry['metodo'], codigo_saida=entry['codigo_saida'],
                  evento=execution, cancelamento=cancelled, revogacao=revoked)
            if current['estado'] != 'executando':
                self._clear(conn, current)
            else:
                if cancelled or revoked or error == 'cancelamento_solicitado':
                    result, error = None, 'autorizacao_revogada'
                elif error is None and entry['observado_ms'] >= current['expira'] - CLAIM_MARGIN_MS:
                    result, error = None, 'timeout'
                self._finish(conn, current, result, error, entry['duracao_ms'])
                self._block(conn, project)
            conn.execute('INSERT INTO agentes_recuperacao VALUES (?,?)', (execution, doc['sha256']))
            return 'reconciliado', process_view(conn, self._task(conn, project, task))

    def _reconcile_events(self):
        journal = Journal(self.storage.settings)
        records, invalid = journal.pending()
        report = {'reconciliados': 0, 'ja_reconciliados': 0, 'pendencias': 0, 'invalidos': invalid}
        for doc in records:
            outcome, _ = self._apply_completion(doc)
            if outcome == 'pendente':
                report['pendencias'] += 1
                continue
            journal.acknowledge(doc)
            key = 'reconciliados' if outcome == 'reconciliado' else 'ja_reconciliados'
            report[key] += 1
        return report

    def reconcile(self):
        report = self._reconcile_events()
        if not (report['invalidos'] or report['pendencias']):
            with session(self.storage, write=True, recover_hot=True) as conn:
                self._recover_expired(conn, lease_ms())
        return report

    def execute(self, project, parallel=1):
        work = self.claim(project, parallel)
        if not work:
            return {'processadas': []}
        if len(work) == 1:
            return {'processadas': [self._run_one(work[0])]}
        with ThreadPoolExecutor(max_workers=len(work)) as batch:
            return {'processadas': list(batch.map(self._run_one, work))}
