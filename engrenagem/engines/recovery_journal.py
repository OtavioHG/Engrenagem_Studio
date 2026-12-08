"""Spool local de saídas observadas, independente do SQLite (Linux)."""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
import re
import stat
from uuid import uuid4

from ..core.config import CoreError, check_local_tree
from .agent_adapters import natural, valid_result, valid_usage


UUID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
ID = re.compile(UUID)
NAME = re.compile(rf'({UUID})\.json')
LIMIT = 65_536
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
METHODS = {'saida_observada', 'sigterm', 'sigkill'}
ERRORS = {'timeout', 'falha_do_worker', 'saida_invalida', 'capacidade_nao_autorizada',
          'cancelamento_solicitado', 'estado_sqlite_indisponivel'}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode('utf-8')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def completion(row, code, observed, elapsed, method, usage, result, error, cancelled, revoked):
    event = {'versao': 1, 'evento': row['concessao'], 'execucao': row['concessao'],
             'projeto': row['projeto'], 'tarefa': row['id'], 'boot': row['boot'],
             'worker': 'encerrado', 'saida_confirmada': True, 'codigo_saida': code,
             'observado_ms': observed, 'duracao_ms': elapsed, 'metodo': method,
             'consumo': usage, 'erro': error, 'cancelamento_observado': cancelled,
             'revogacao_observada': revoked, 'reconciliacao': 'pendente',
             'resultado_ref': digest(result) if result is not None else None}
    body = {'evento': event, 'resultado': result}
    return {'corpo': body, 'sha256': digest(body)}


def decode(raw, name):
    def require(valid):
        if not valid:
            raise ValueError('registro de recuperação inválido')

    doc = json.loads(raw)
    body = doc['corpo']
    event, result = body['evento'], body['resultado']
    require(type(event['versao']) is int and event['versao'] == 1)
    require(all(ID.fullmatch(event[key]) for key in ('execucao', 'projeto', 'tarefa', 'boot')))
    require(event['evento'] == event['execucao'] and name == event['evento'] + '.json')
    require(event['worker'] == 'encerrado' and event['saida_confirmada'] is True
            and event['reconciliacao'] == 'pendente' and event['metodo'] in METHODS)
    code = event['codigo_saida']
    require(type(code) is int and -255 <= code <= 255)
    require(all(natural(event[key]) for key in ('observado_ms', 'duracao_ms')))
    require(all(event[key] is None or type(event[key]) is bool
                for key in ('cancelamento_observado', 'revogacao_observada')))
    error = event['erro']
    require((code == 0 and type(result) is dict) if error is None else (error in ERRORS and result is None))
    if result is not None:
        require(valid_result('normalizacao', result) or valid_result('contagem', result))
    usage = event['consumo']
    if usage is not None:
        require(valid_usage(usage))
    expected = completion({'concessao': event['execucao'], 'projeto': event['projeto'],
                           'id': event['tarefa'], 'boot': event['boot']}, code, event['observado_ms'],
                          event['duracao_ms'], event['metodo'], usage, result, error,
                          event['cancelamento_observado'], event['revogacao_observada'])
    # Forma canônica também recusa chaves repetidas/adicionais e refs adulteradas.
    require(len(raw) <= LIMIT and raw == canonical(expected))
    return doc


class Journal:
    def __init__(self, settings):
        self.workspace = settings.workspace
        self.name = '.recuperacao-' + settings.database.name
        if len(os.fsencode(self.name)) > 255:
            self.name = '.recuperacao-sha256-' + sha256(os.fsencode(settings.database.name)).hexdigest()

    @contextmanager
    def locked(self):
        check_local_tree(self.workspace, self.workspace / 'data')
        root = os.open(self.workspace, DIR)
        try:
            data = os.open('data', DIR, dir_fd=root)
            try:
                parent = os.fstat(data)
                if parent.st_uid != os.geteuid() or parent.st_mode & 0o022:
                    raise CoreError('área de dados do diário deve ser controlada pelo operador local')
                try:
                    os.mkdir(self.name, 0o700, dir_fd=data)
                except FileExistsError:
                    pass
                props = os.stat(self.name, dir_fd=data, follow_symlinks=False)
                perms = stat.S_IMODE(props.st_mode)
                if not stat.S_ISDIR(props.st_mode) or props.st_uid != os.geteuid() or perms & ~0o700:
                    raise CoreError('diretório de recuperação exige proprietário local e modo 0700')
                if perms != 0o700:  # Retoma mkdir interrompido sob umask mais restritiva.
                    os.chmod(self.name, 0o700, dir_fd=data, follow_symlinks=False)
                fd = os.open(self.name, DIR, dir_fd=data)
                try:
                    props = os.fstat(fd)
                    if props.st_uid != os.geteuid() or stat.S_IMODE(props.st_mode) != 0o700:
                        raise CoreError('diretório de recuperação exige proprietário local e modo 0700')
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    # Também cobre criador interrompido antes de sincronizar o pai.
                    os.fsync(data)
                    os.fsync(root)
                    yield fd
                finally:
                    os.close(fd)
            finally:
                os.close(data)
        finally:
            os.close(root)

    @staticmethod
    def _read(fd, name):
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=fd), 'rb') as file:
            props = os.fstat(file.fileno())
            if (not stat.S_ISREG(props.st_mode) or props.st_nlink != 1 or props.st_uid != os.geteuid()
                    or stat.S_IMODE(props.st_mode) != 0o600):
                raise ValueError('arquivo de recuperação inseguro')
            return decode(file.read(LIMIT + 1), name)

    def persist(self, doc):
        name = doc['corpo']['evento']['evento'] + '.json'
        raw = canonical(doc)
        decode(raw, name)
        with self.locked() as fd:
            try:
                existing = self._read(fd, name)
            except FileNotFoundError:
                self._write(fd, name, raw)
            else:
                if existing != doc:
                    raise CoreError('evento de recuperação conflitante')
            os.fsync(fd)

    @staticmethod
    def _write(fd, name, raw):
        tmp = f'.{name}.{uuid4().hex}.tmp'
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(tmp, flags, 0o600, dir_fd=fd), 'wb') as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        # Se a gravação for interrompida, o temporário fica para triagem; nunca é aplicado.
        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)

    def pending(self):
        records, invalid = [], 0
        with self.locked() as fd:
            os.fsync(fd)  # Uma publicação sobrevivente é sincronizada antes do replay.
            for name in sorted(os.listdir(fd)):
                if NAME.fullmatch(name):
                    try:
                        records.append(self._read(fd, name))
                        continue
                    except (OSError, ValueError, KeyError, TypeError, RecursionError):
                        pass
                invalid += 1
        return records, invalid

    def acknowledge(self, doc):
        name = doc['corpo']['evento']['evento'] + '.json'
        with self.locked() as fd:
            try:
                existing = self._read(fd, name)
            except FileNotFoundError:
                return  # Outro reconciliador já confirmou o mesmo evento.
            if existing != doc:
                raise CoreError('evento de recuperação alterado antes da confirmação')
            os.unlink(name, dir_fd=fd)
            os.fsync(fd)
