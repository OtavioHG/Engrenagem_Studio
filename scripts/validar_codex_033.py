"""Pré-validação offline do Codex e contrato de recibo local, sem inferência."""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import file_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import selectors
import signal
from socket import AF_UNIX, MSG_PEEK
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
from typing import cast

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.events import publish
from engrenagem.core.storage import Storage
from engrenagem.engines.connector_gate import ConnectorGate, Limits, _unique_object

MODEL = 'gpt-5.3-codex'
PROMPT = 'Calcule 17 + 25. Responda somente com um objeto JSON contendo mensagem igual a OK e resultado como inteiro.'
SCHEMA = {'type': 'object', 'properties': {'mensagem': {'type': 'string'}, 'resultado': {'type': 'integer'}},
          'required': ['mensagem', 'resultado'], 'additionalProperties': False}
RESULT = {'mensagem': 'OK', 'resultado': 42}
BINARY_SHA = 'ad83b94c093f0cdd8176a6bc8005a461bdf23a759863e157d40f562b8a9d664d'
LIMITS = Limits(depth=1, concurrency=1, tokens=1152, microusd=4000)
LIMIT = 262144
TIMEOUT = 35


def upstream_payload():
    return {'model': MODEL, 'input': PROMPT, 'store': False, 'tools': [], 'tool_choice': 'none', 'stream': True,
            'max_output_tokens': 128, 'reasoning': {'effort': 'low'},
            'text': {'format': {'type': 'json_schema', 'name': 'genesis_033', 'strict': True, 'schema': SCHEMA}}}


def load_json(raw):
    return json.loads(raw, object_pairs_hook=_unique_object)


def offline_diagnostics(events):
    markers = {'403': 'http_403', '400': 'http_400', 'connection refused': 'conexao_recusada',
               'error sending request': 'erro_de_transporte', 'stream disconnected': 'stream_interrompido',
               'safety': 'politica_da_cli', 'sandbox': 'sandbox', 'unsupported': 'nao_suportado',
               'failed to initialize': 'inicializacao', 'approval': 'aprovacao',
               'unexpected eof': 'eof_inesperado', 'early eof': 'eof_antecipado',
               'connection reset': 'conexao_reiniciada', 'incomplete message': 'http_incompleto'}
    texts = ' '.join(str(event.get('message', '')) + str(event.get('error', '')) for event in events).lower()
    labels: list[str | dict] = [label for marker, label in markers.items() if marker in texts]
    for port, path in re.findall(r'http://127\.0\.0\.1:(\d{1,5})(/[a-z0-9/_-]+)', texts):
        labels.append({'destino_loopback': True, 'rota_responses': path == '/v1/responses', 'porta': int(port)})
    return labels


def matches_prompt(body):
    if not isinstance(body, dict) or body.get('model') != MODEL or not isinstance(body.get('input'), list):
        return False
    user = [item for item in body['input'] if isinstance(item, dict) and item.get('role') == 'user']
    last = user[-1].get('content') if user else None
    return (isinstance(last, list) and len(last) == 1 and isinstance(last[0], dict)
            and last[0].get('type') == 'input_text' and isinstance(last[0].get('text'), str)
            and last[0]['text'].strip() == PROMPT)


def parse_output(raw):
    if len(raw) > LIMIT:
        raise ValueError('saída excedeu o limite')
    events = [load_json(line) for line in raw.splitlines()]
    if [event['type'] for event in events] != ['thread.started', 'turn.started', 'item.completed', 'turn.completed']:
        raise ValueError('eventos do Codex fora do contrato sem ferramentas')
    item, usage = events[2]['item'], events[3]['usage']
    if item['type'] != 'agent_message':
        raise ValueError('resultado não é mensagem')
    result = load_json(item['text'])
    entered, generated = usage['input_tokens'], usage['output_tokens']
    if (result != RESULT or type(result['resultado']) is not int or type(entered) is not int
            or type(generated) is not int or not 0 <= entered <= 1024 or not 0 <= generated <= 128):
        raise ValueError('resultado ou consumo fora do contrato')
    return {**result, 'tokens_entrada': entered, 'tokens_saida': generated}


def init_lab(area):
    storage = Storage(Settings.load(area))
    storage.init()
    ConnectorGate(storage, LIMITS).reserve('codex', (), LIMITS.tokens, LIMITS.microusd)
    return storage


def write_receipt(area, doc):
    path = area / 'recibo.tmp'
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as out:
        out.write(json.dumps(doc, ensure_ascii=True).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(path, area / 'recibo.json')
    fd = os.open(area, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def commit_receipt(storage, doc):
    if not isinstance(doc, dict) or doc.get('estado') not in {'validado', 'falhou', 'indeterminado'}:
        raise CoreError('recibo inválido')
    if doc['estado'] == 'validado' and (doc.get('resposta') != RESULT or doc.get('http') != 200 or doc.get('codigo_saida') != 0):
        raise CoreError('recibo de sucesso incompatível')
    with storage.transaction(write=True) as db:
        row = db.execute('SELECT estado FROM conectores_ensaios WHERE provedor=?', ('codex',)).fetchone()
        if not row:
            raise CoreError('ensaio sem reserva')
        existing = db.execute("SELECT dados FROM eventos WHERE tipo='conectores.resultado_codex'").fetchone()
        if existing:
            if load_json(existing[0]) != doc:
                raise CoreError('recibo conflitante')
            return
        if doc.get('codigo_saida') is not None:
            db.execute('UPDATE conectores_ensaios SET estado=? WHERE provedor=?', ('saida_observada', 'codex'))
        publish(db, 'conectores.resultado_codex', 'codex', doc)


def reconcile(area):
    receipt = area / 'recibo.json'
    if not receipt.is_file() or receipt.is_symlink() or receipt.stat().st_size > 4096:
        raise CoreError('saída não reconciliável; não reenviar')
    doc = load_json(receipt.read_bytes())
    commit_receipt(Storage(Settings.load(area)), doc)
    return doc


class OnceServer(HTTPServer):
    address_family = AF_UNIX
    clients = 0
    prefix = 'sem_conexao'

    def server_bind(self):
        self.socket.bind(self.server_address)
        self.server_name, self.server_port = 'localhost', 0

    def get_request(self):
        conn, address = super().get_request()
        self.clients += 1
        conn.settimeout(2)
        try:
            prefix = conn.recv(24, MSG_PEEK)
            self.prefix = ('http1' if prefix.startswith(b'POST ') else 'http2' if prefix.startswith(b'PRI *')
                           else 'tls' if prefix.startswith(b'\x16\x03') else 'outro' if prefix else 'eof')
        except OSError:
            self.prefix = 'sem_bytes_no_prazo'
        return conn, address


def handler_for(outcome, dispatched):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_POST(self):
            outcome['ponte'] = 'post_recebido'
            try:
                n = int(self.headers.get('Content-Length', '0'))
                if self.path != '/v1/responses':
                    outcome['ponte'] = 'rota_inesperada'
                    self.send_error(400)
                    return
                if not 0 < n <= LIMIT:
                    outcome['ponte'] = 'tamanho_invalido'
                    self.send_error(400)
                    return
                incoming = load_json(self.rfile.read(n))
                if not matches_prompt(incoming):
                    outcome['ponte'] = 'prompt_ou_modelo_divergente'
                    self.send_error(400)
                    return
            except (ValueError, TypeError, AttributeError, OSError, RecursionError):
                outcome['ponte'] = 'pedido_invalido'
                self.send_error(400)
                return
            if dispatched.is_set():
                self.send_error(409)
                return
            dispatched.set()
            outcome['ponte'] = 'pedido_validado'
            self.send_error(403, 'Preflight offline; nothing sent')
    return Handler


# Relé só existe no namespace sem egress. O soquete é o único caminho para a ponte.
INNER = '''
import select, socket, sys, threading
from socketserver import BaseRequestHandler, TCPServer
from subprocess import run
class Relay(BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as upstream:
            upstream.settimeout(3)
            upstream.connect('/ponte/eg.sock')
            self.request.settimeout(3)
            peers = {self.request: upstream, upstream: self.request}
            try:
                while peers:
                    ready, _, _ = select.select(peers, [], [], 18)
                    if not ready:
                        break
                    for src in ready:
                        dst = peers[src]
                        block = src.recv(65536)
                        if block:
                            dst.sendall(block)
                        else:
                            dst.shutdown(socket.SHUT_WR)
                            del peers[src]
            except OSError:
                pass
with TCPServer(('127.0.0.1', 0), Relay) as listener:
    threading.Thread(target=listener.serve_forever, daemon=True).start()
    argv = [arg.replace('@PORT@', str(listener.server_address[1])) for arg in sys.argv[1:]]
    raise SystemExit(run(argv, input=sys.stdin.buffer.read()).returncode)
'''


def inner_argv():
    return ['/codex', '-a', 'on-request', 'exec', '--skip-git-repo-check', '--ephemeral', '--sandbox', 'read-only',
            '--ignore-user-config', '--json', '--model', MODEL, '--output-schema', '/entrada/schema.json',
            '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="low"', '-c', 'model_provider="genesis"',
            '-c', 'model_providers.genesis.name="Genesis"', '-c', 'model_providers.genesis.wire_api="responses"',
            '-c', 'model_providers.genesis.base_url="http://127.0.0.1:@PORT@/v1"',
            '-c', 'model_providers.genesis.request_max_retries=0', '-c', 'model_providers.genesis.stream_max_retries=0',
            '-c', 'model_providers.genesis.supports_websockets=false', '-']


def sandbox_argv(area, binary):
    return ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--clearenv', '--ro-bind', '/usr', '/usr',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--symlink', 'usr/bin', '/bin',
            '--proc', '/proc', '--dev', '/dev', '--size', '16777216', '--tmpfs', '/tmp',
            '--size', '16777216', '--tmpfs', '/isolado', '--dir', '/isolado/home', '--setenv', 'HOME', '/isolado/home',
            '--setenv', 'PATH', '/usr/bin', '--setenv', 'LANG', 'C.UTF-8',
            '--ro-bind', str(binary), '/codex', '--ro-bind', str(area / 'schema.json'), '/entrada/schema.json',
            '--ro-bind', str(area / 'ponte'), '/ponte', '--chdir', '/isolado', '--',
            '/usr/bin/python3', '-IB', '-c', INNER, *inner_argv()]


def run_child(argv):
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={}, start_new_session=True) as child:
        try:
            if child.stdin is None or child.stdout is None:
                raise RuntimeError('pipes do ensaio indisponíveis')
            child.stdin.write(PROMPT.encode() + b'\n')
            child.stdin.close()
            fd = child.stdout.fileno()
            deadline, data = monotonic() + TIMEOUT, bytearray()
            os.set_blocking(fd, False)
            with selectors.DefaultSelector() as selector:
                selector.register(fd, selectors.EVENT_READ)
                while True:
                    remaining = deadline - monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise subprocess.TimeoutExpired('codex', TIMEOUT)
                    block = os.read(fd, min(8192, LIMIT + 1 - len(data)))
                    if not block:
                        break
                    data.extend(block)
                    if len(data) > LIMIT:
                        raise ValueError('saída excedeu o limite')
            return child.wait(timeout=max(.001, deadline - monotonic())), bytes(data)
        except BaseException as exc:
            if child.returncode is None:
                with closing_pidfd(child.pid) as pidfd:
                    try:
                        signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                child.wait(timeout=4)
            if isinstance(exc, KeyboardInterrupt):
                return child.returncode, b''
            if isinstance(exc, (ValueError, subprocess.TimeoutExpired)):
                return child.returncode, b''
            raise


@contextmanager
def closing_pidfd(pid):
    fd = os.pidfd_open(pid)
    try:
        yield fd
    finally:
        os.close(fd)


def execute(live, binary=None):
    if live:
        raise CoreError('caminho pago suspenso; nenhum envio')
    if binary is None:
        raise CoreError('informe o caminho de um binário Codex local revisado')
    binary = Path(binary).resolve(strict=True)
    with binary.open('rb') as file:
        if file_digest(file, 'sha256').hexdigest() != BINARY_SHA:
            raise CoreError('binário Codex diferente do revisado')
    root = os.environ.get('TMPDIR')
    if not root:
        raise CoreError('configure TMPDIR privado')
    scratch = Path(root).resolve(strict=True)
    # Soquete AF_UNIX no diretório privado; o nome precisa caber no limite do kernel.
    with TemporaryDirectory(prefix='c033-', dir=scratch) as folder:
        area = Path(folder)
        (area / 'ponte').mkdir(mode=0o700)
        (area / 'schema.json').write_text(json.dumps(SCHEMA), encoding='utf8')
        init_lab(area)
        outcome, dispatched = {}, Event()
        address = cast(tuple[str, int], str(area / 'ponte' / 'eg.sock'))  # AF_UNIX usa um caminho.
        with OnceServer(address, handler_for(outcome, dispatched)) as server:
            thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
            thread.start()
            try:
                code, raw = run_child(sandbox_argv(area, binary))
            finally:
                server.shutdown()
                thread.join()
        events = [load_json(line) for line in raw.splitlines()][:20]
        return {'escopo': 'preflight_offline', 'chegou_a_ponte': dispatched.is_set(), 'codigo_saida': code,
                'ponte': outcome.get('ponte', 'sem_post'), 'conexoes_unix': server.clients, 'protocolo': server.prefix,
                'tipos_eventos': [event.get('type') for event in events],
                'diagnostico': offline_diagnostics(events), 'chamadas_externas': 0}


if __name__ == '__main__':
    args = ArgumentParser()
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight', action='store_true')
    mode.add_argument('--executar-uma-vez', action='store_true')
    args.add_argument('--binario', type=Path, help='caminho local da CLI revisada')
    parsed = args.parse_args()
    if parsed.executar_uma_vez:
        args.error('caminho pago suspenso; consulte o parecer de autenticação da Fase 03.3')
    try:
        report = execute(parsed.executar_uma_vez, parsed.binario)
        print(json.dumps(report, ensure_ascii=False))
    except (OSError, CoreError, ValueError, RecursionError) as exc:
        print(f'Ensaio recusado ou interrompido: {type(exc).__name__}', file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(0 if report['chegou_a_ponte'] is True else 2)
