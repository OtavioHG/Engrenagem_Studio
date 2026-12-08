"""Laboratório TIE: receita fixa, aprovação vinculada, resultado durável antes do commit."""
from pathlib import Path
from contextlib import ExitStack, contextmanager
import fcntl
from hashlib import file_digest, sha256
import hmac
import json
from math import isfinite
import os
import platform
import re
from selectors import DefaultSelector, EVENT_READ
import stat
import subprocess
from statistics import median
from time import monotonic
from uuid import UUID, uuid4

from ..core.config import CoreError
from ..core.events import publish
from .recovery_journal import Journal
from .text_policy import limit_of
from .tie_catalog import digest, dump, inspect, session

BWRAP = Path('/usr/bin/bwrap')
PYTHON = Path('/usr/bin/python3')
WORKER = Path(__file__).with_name('tie_worker.py')
PROCEDURE = 'ordenacao-v1'
TIMEOUT = 8
FILE_LIMIT = 16_384
WORKER_LIMIT = 65_536
# Linux UAPI (linux/fcntl.h); alguns builds CPython omitem esses nomes.
ADD_SEALS = getattr(fcntl, 'F_ADD_SEALS', 1024 + 9)
GET_SEALS = getattr(fcntl, 'F_GET_SEALS', 1024 + 10)
IMMUTABLE_SEALS = (getattr(fcntl, 'F_SEAL_SEAL', 1) | getattr(fcntl, 'F_SEAL_SHRINK', 2) |
                   getattr(fcntl, 'F_SEAL_GROW', 4) | getattr(fcntl, 'F_SEAL_WRITE', 8))


def natural(value, minimum=0):
    return type(value) is int and minimum <= value <= 2**63 - 1


def valid_report(report, spec):
    fields = {'amostras_ok', 'checksum', 'armazenamento_bytes', 'rss_pico_kib', 'vram_kib',
              'tempo_ns', 'comparacao', 'ambiente', 'dependencias', 'isolamento'}
    if (type(report) is not dict or report.keys() != fields or report['isolamento'] != 'namespace_sem_egress'
            or report['vram_kib'] is not None or not isinstance(report['checksum'], str)
            or not re.fullmatch(r'[0-9a-f]{64}', report['checksum'])
            or report['dependencias'] != ['stdlib Python', 'Bubblewrap externo']
            or not all(natural(report[k], 1) for k in ('armazenamento_bytes', 'rss_pico_kib', 'tempo_ns'))
            or report['armazenamento_bytes'] > spec['scratch_max_bytes']):
        return False
    env, comparisons = report['ambiente'], report['comparacao']
    if (type(env) is not dict or env.keys() != {'kernel', 'arquitetura', 'python', 'cpus_acessiveis'}
            or not natural(env['cpus_acessiveis'], 1)
            or not all(isinstance(env[k], str) and 0 < len(env[k]) <= 128 and env[k].isprintable()
                       for k in ('kernel', 'arquitetura', 'python'))
            or type(comparisons) is not dict or comparisons.keys() != {'sorted', 'list.sort'}):
        return False
    samples = spec['amostras']
    for values in comparisons.values():
        if (type(values) is not dict or values.keys() != {'latencia_ns', 'mediana_ns', 'cpu_ns', 'erros', 'taxa_erros'}
                or not natural(values['erros']) or values['erros'] > samples):
            return False
        for key in ('latencia_ns', 'cpu_ns'):
            series = values[key]
            if type(series) is not list or len(series) != samples or not all(natural(x) for x in series):
                return False
        for key, expected in (('mediana_ns', median(values['latencia_ns'])), ('taxa_erros', values['erros'] / samples)):
            number = values[key]
            if type(number) not in (float, int) or number != expected or not isfinite(number):
                return False
    return natural(report['amostras_ok']) and report['amostras_ok'] == samples - max(
        row['erros'] for row in comparisons.values())


def unique_report(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('chave duplicada no relatório')
    return result


@contextmanager
def runtime():
    """Os descritores conferidos são os mesmos usados na partida."""
    with ExitStack() as resources:
        checked, fds = {}, []
        try:
            for path in (BWRAP, PYTHON, WORKER):
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                file = resources.enter_context(os.fdopen(fd, 'rb'))
                props = os.fstat(fd)
                if not stat.S_ISREG(props.st_mode):
                    raise CoreError('runtime do laboratório exige arquivos regulares')
                if path == WORKER:
                    source = file.read(WORKER_LIMIT + 1)
                    if not source or len(source) > WORKER_LIMIT:
                        raise CoreError('worker excede a cota do laboratório ou está vazio')
                    fixed = os.memfd_create('tie-worker', os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
                    copy = resources.enter_context(os.fdopen(fixed, 'w+b'))
                    copy.write(source)
                    copy.flush()
                    fcntl.fcntl(fixed, ADD_SEALS, IMMUTABLE_SEALS)
                    if fcntl.fcntl(fixed, GET_SEALS) & IMMUTABLE_SEALS != IMMUTABLE_SEALS:
                        raise CoreError('não foi possível selar a cópia do worker')
                    os.lseek(fixed, 0, os.SEEK_SET)
                    fd = fixed
                    checked[path.name] = sha256(source).hexdigest()
                else:
                    if props.st_uid != 0 or props.st_mode & (0o022 | stat.S_ISUID | stat.S_ISGID):
                        raise CoreError('binários do laboratório exigem runtime do sistema sob controle de root')
                    checked[path.name] = file_digest(file, 'sha256').hexdigest()
                fds.append(fd)
        except OSError as exc:
            raise CoreError('laboratório requer Bubblewrap, Python e descritores locais; não há fallback') from exc
        yield checked, tuple(fds)


def manifest():
    with runtime() as (checked, _):
        return checked


def local_identity():
    """Escopo de um host Linux, sem persistir o machine-id bruto."""
    machine = Path('/etc/machine-id').read_text(encoding='ascii').strip()
    boot = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{32}', machine) or machine == '0' * 32 or str(UUID(boot)) != boot:
        raise CoreError('identidade de host/boot inválida; laboratório indisponível')
    return hmac.digest(bytes.fromhex(machine), b'Engrenagem Studio / TIE local host v1', 'sha256').hex(), boot


def plan(storage, project, recipe, samples, items, seed):
    if recipe != 'ordenacao' or type(seed) is not int or not 0 <= seed < 2**32:
        raise CoreError('receita fixa ou semente inválida')
    job = str(uuid4())
    spec = dict(metodo=PROCEDURE, amostras=limit_of(samples, 20), itens=limit_of(items, 65536),
                semente=seed, tempo_max_s=TIMEOUT, cpu_max_s=2, memoria_max_bytes=192 << 20,
                scratch_max_bytes=4 << 20, rede=False, versoes_sha256=manifest(),
                arquivos='runtime /usr somente leitura; worker fixo; tmpfs privado; sem projeto/segredos')
    with session(storage, project, write=True) as conn:
        conn.execute("INSERT INTO tie_ensaios VALUES (?,?,?,'planejado',NULL)", (job, project, dump(spec)))
        publish(conn, 'tie.ensaio_planejado', job, {'projeto': project})
    return dict(id=job, estado='planejado', plano=spec, sha256=digest(dump(spec)))


def lookup(conn, project, job):
    row = conn.execute('SELECT * FROM tie_ensaios WHERE projeto=? AND id=?', (project, job)).fetchone()
    if row is None:
        raise CoreError('ensaio não encontrado neste projeto')
    return row


def approve(storage, project, job, fingerprint):
    with session(storage, project, write=True) as conn:
        row = lookup(conn, project, job)
        if row['estado'] != 'planejado' or digest(row['plano']) != fingerprint:
            raise CoreError('aprovação exige plano atual e digest exato')
        conn.execute("UPDATE tie_ensaios SET estado='aprovado' WHERE id=?", (job,))
        publish(conn, 'tie.ensaio_aprovado', job, {'projeto': project, 'sha256': fingerprint})
    return {'id': job, 'estado': 'aprovado'}


class BenchmarkJournal(Journal):
    """Mesmo confinamento, lock, rename e sincronização da recuperação local."""

    def __init__(self, settings):
        super().__init__(settings)
        self.name = '.tie-' + digest(settings.database.name)

    @staticmethod
    def _read(fd, name):
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), 'rb') as file:
            props = os.fstat(file.fileno())
            if (not stat.S_ISREG(props.st_mode) or props.st_uid != os.geteuid() or props.st_nlink != 1
                    or stat.S_IMODE(props.st_mode) != 0o600 or props.st_size > FILE_LIMIT):
                raise ValueError('recibo TIE inseguro')
            raw = file.read(FILE_LIMIT + 1)
        doc = json.loads(raw)
        body = doc['corpo']
        if (len(raw) > FILE_LIMIT or raw != dump(doc).encode() or set(doc) != {'corpo', 'sha256'} or
                set(body) != {'evento', 'projeto', 'plano', 'estado', 'resultado'} or
                set(body['evento']) != {'evento'} or body['evento']['evento'] + '.json' != name or
                not isinstance(body['projeto'], str) or str(UUID(body['projeto'])) != body['projeto'] or
                not re.fullmatch(r'[0-9a-f]{64}', body['plano']) or
                doc['sha256'] != digest(dump(body)) or body['estado'] not in ('concluido', 'falhou') or
                not isinstance(body['resultado'], dict)):
            raise ValueError('recibo TIE inválido')
        return doc

    def persist(self, doc):
        name = doc['corpo']['evento']['evento'] + '.json'
        if not re.fullmatch(r'[0-9a-f-]{36}\.json', name):
            raise CoreError('identidade do ensaio inválida')
        raw = dump(doc).encode()
        if len(raw) > FILE_LIMIT:
            raise CoreError('recibo de benchmark excede a cota')
        with self.locked() as fd:
            try:
                existing = self._read(fd, name)
            except FileNotFoundError:
                self._write(fd, name, raw)
            else:
                if existing != doc:
                    raise CoreError('recibo do ensaio conflitante')
            os.fsync(fd)


class InvalidBenchmarkResult(ValueError):
    pass


def valid_terminal(state, result, spec):
    if state == 'concluido':
        code = result.get('codigo_saida')
        machine = result.get('plataforma_supervisor')
        return (type(code) is int and code == 0 and isinstance(machine, str) and 0 < len(machine) <= 128
                and machine.isprintable() and valid_report(
                    {k: v for k, v in result.items() if k not in ('codigo_saida', 'plataforma_supervisor')}, spec))
    if state != 'falhou':
        return False
    error = result.get('erro')
    if result.keys() == {'erro'}:
        return error in ('projeto_arquivado', 'partida_recusada')
    code = result.get('codigo_saida')
    if result.keys() != {'erro', 'codigo_saida'} or type(code) is not int or not -255 <= code <= 255:
        return False
    if error in ('saida_invalida', 'recibo_acima_da_cota'):
        return code == 0
    if error == 'sandbox_ou_worker_falhou':
        return code != 0
    # O processo pode sair com sucesso antes de o supervisor observar o excesso/prazo.
    return error in ('timeout', 'saida_acima_da_cota')


def apply(storage, doc):
    body = doc['corpo']
    job, project = body['evento']['evento'], body['projeto']
    with storage.transaction(write=True, recover_hot=True) as conn:
        inspect(conn)
        row = conn.execute('''SELECT e.*, p.estado AS projeto_estado FROM tie_ensaios e
            JOIN projetos p ON p.id=e.projeto WHERE e.projeto=? AND e.id=?''', (project, job)).fetchone()
        if row is None or body['plano'] != digest(row['plano']):
            return False
        if not valid_terminal(body['estado'], body['resultado'], json.loads(row['plano'])):
            raise InvalidBenchmarkResult('recibo incompatível com o plano do ensaio')
        if row['estado'] == 'executando':
            state, result = body['estado'], body['resultado']
            if row['projeto_estado'] != 'ativo':
                state, result = 'falhou', {'erro': 'projeto_arquivado'}
            conn.execute('UPDATE tie_ensaios SET estado=?,resultado=? WHERE id=?',
                         (state, dump(dict(result, recibo=doc['sha256'])), job))
            publish(conn, 'tie.ensaio_encerrado', job, {'projeto': project, 'estado': state})
        elif (row['estado'] not in ('concluido', 'falhou') or not row['resultado'] or
              json.loads(row['resultado']).get('recibo') != doc['sha256']):
            return False
    return True


def reconcile(storage):
    journal = BenchmarkJournal(storage.settings)
    records, invalid = journal.pending()
    applied = unmatched = 0
    for doc in records:
        try:
            matched = apply(storage, doc)
        except InvalidBenchmarkResult:
            invalid += 1
            continue
        if matched:
            journal.acknowledge(doc)
            applied += 1
        else:
            unmatched += 1
    return {'reconciliados': applied, 'invalidos': invalid, 'sem_vinculo': unmatched}


def resolve_unknown(storage, project, job):
    host, boot = local_identity()
    reconcile(storage)
    journal = BenchmarkJournal(storage.settings)
    # A decisão só vale quando não restou recibo nem temporário para triagem.
    with journal.locked() as fd, session(storage, project, write=True, active=False, recover_hot=True) as conn:
        row = lookup(conn, project, job)
        if row['estado'] != 'executando' or os.listdir(fd):
            raise CoreError('nenhuma reserva ambígua sem material de recuperação')
        event = conn.execute("""SELECT dados FROM eventos WHERE tipo='tie.ensaio_reservado' AND entidade_id=?
            ORDER BY sequencia DESC LIMIT 1""", (job,)).fetchone()
        evidence = json.loads(event['dados']) if event else {}
        previous = evidence.get('boot')
        if (evidence.get('projeto') != project or evidence.get('host') != host or not isinstance(previous, str)
                or not re.fullmatch(r'[0-9a-f-]{36}', previous) or previous == boot):
            raise CoreError('a vaga exige evidência de boot anterior no mesmo host')
        result = {'erro': 'desfecho_desconhecido', 'evidencia': 'boot_anterior'}
        conn.execute("UPDATE tie_ensaios SET estado='indeterminado',resultado=? WHERE id=?", (dump(result), job))
        publish(conn, 'tie.ensaio_indeterminado', job, {'projeto': project, 'evidencia': 'boot_anterior'})
    return status(storage, project, job)


def command(spec, descriptors):
    bwrap, python, worker = descriptors
    return [f'/proc/self/fd/{bwrap}', '--unshare-all', '--unshare-user', '--disable-userns', '--die-with-parent',
            '--clearenv', '--cap-drop', 'ALL', '--ro-bind', '/usr', '/usr',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--dev', '/dev',
            '--size', str(spec['scratch_max_bytes']), '--tmpfs', '/lab', '--chdir', '/lab',
            '--ro-bind-data', str(worker), '/worker.py', '--ro-bind-fd', str(python), '/tie-python',
            '--', '/tie-python', '-IB', '/worker.py',
            str(spec['amostras']), str(spec['itens']), str(spec['semente'])]


def stop_child(child):
    if child.poll() is None:
        child.kill()
    child.wait()


def capture(child):
    """Limita a leitura durante a execução, com um único prazo até o wait."""
    deadline = monotonic() + TIMEOUT
    data = bytearray()
    stream = child.stdout
    if stream is None:
        raise CoreError('saída do laboratório indisponível')
    with DefaultSelector() as selector:
        selector.register(stream, EVENT_READ)
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0 or not selector.select(remaining):
                stop_child(child)
                return b'', 'timeout'
            chunk = os.read(stream.fileno(), FILE_LIMIT + 1 - len(data))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > FILE_LIMIT:
                stop_child(child)
                return b'', 'saida_acima_da_cota'
    try:
        child.wait(timeout=max(0, deadline - monotonic()))
    except subprocess.TimeoutExpired:
        stop_child(child)
        return b'', 'timeout'
    return bytes(data), None


def execute(storage, project, job):
    recovery = reconcile(storage)
    if recovery['invalidos'] or recovery['sem_vinculo']:
        raise CoreError('diário TIE exige triagem')
    with runtime() as (current_manifest, descriptors):
        return execute_pinned(storage, project, job, current_manifest, descriptors)


def execute_pinned(storage, project, job, current_manifest, descriptors):
    host, boot = local_identity()
    with session(storage, project, write=True) as conn:
        row = lookup(conn, project, job)
        if row['estado'] != 'aprovado':
            raise CoreError('ensaio exige aprovação e não pode ser repetido')
        spec = json.loads(row['plano'])
        if spec['versoes_sha256'] != current_manifest or spec['metodo'] != PROCEDURE:
            raise CoreError('runtime mudou após aprovação; planeje novamente')
        if conn.execute("SELECT 1 FROM tie_ensaios WHERE estado='executando' LIMIT 1").fetchone():
            raise CoreError('laboratório ocupado ou sem confirmação de saída')
        conn.execute("UPDATE tie_ensaios SET estado='executando' WHERE id=?", (job,))
        publish(conn, 'tie.ensaio_reservado', job, {'projeto': project, 'host': host, 'boot': boot})
    state, result, child = 'falhou', {'erro': 'projeto_arquivado'}, None
    with ExitStack() as cleanup:
        # A última checagem e a criação do processo são serializadas com arquivar.
        with session(storage, project, write=True, active=False) as conn:
            if conn.execute('SELECT estado FROM projetos WHERE id=?', (project,)).fetchone()[0] == 'ativo':
                try:
                    child = cleanup.enter_context(subprocess.Popen(command(spec, descriptors), stdin=subprocess.DEVNULL,
                                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={},
                                                  pass_fds=descriptors))
                    cleanup.callback(stop_child, child)
                except OSError:
                    result = {'erro': 'partida_recusada'}
        if child is not None:
            output, error = capture(child)
            result = {'erro': error or 'sandbox_ou_worker_falhou', 'codigo_saida': child.returncode}
            if not error and child.returncode == 0:
                try:
                    report = json.loads(output, object_pairs_hook=unique_report)
                    if not valid_report(report, spec):
                        raise ValueError('envelope inválido')
                    state = 'concluido'
                    result = dict(report, codigo_saida=0, plataforma_supervisor=platform.machine())
                except (ValueError, RecursionError):
                    result = {'erro': 'saida_invalida', 'codigo_saida': 0}
    doc = completion(project, job, spec, state, result)
    journal = BenchmarkJournal(storage.settings)
    journal.persist(doc)
    if not apply(storage, doc):
        raise CoreError('recibo preservado para reconciliação')
    journal.acknowledge(doc)
    return status(storage, project, job)


def completion(project, job, spec, state, result):
    body = dict(evento={'evento': job}, projeto=project, plano=digest(dump(spec)), estado=state, resultado=result)
    doc = {'corpo': body, 'sha256': digest(dump(body))}
    if len(dump(doc).encode()) <= FILE_LIMIT:
        return doc
    body.update(estado='falhou', resultado={'erro': 'recibo_acima_da_cota', 'codigo_saida': result.get('codigo_saida')})
    return {'corpo': body, 'sha256': digest(dump(body))}


def status(storage, project, job):
    with session(storage, project) as conn:
        row = lookup(conn, project, job)
        return dict(id=job, estado=row['estado'], plano=json.loads(row['plano']),
                    resultado=json.loads(row['resultado']) if row['resultado'] else None)
