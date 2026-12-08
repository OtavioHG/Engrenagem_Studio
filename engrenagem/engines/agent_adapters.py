"""Contrato de adaptadores. Só o worker empacotado aceita tarefas nesta etapa."""
import json
from contextlib import contextmanager
import os
from pathlib import Path
from shutil import which
import subprocess
import signal
from selectors import DefaultSelector, EVENT_READ, EVENT_WRITE
import sys
from tempfile import TemporaryDirectory
from typing import Protocol
from time import CLOCK_BOOTTIME, clock_gettime_ns

LOCAL_CAPABILITIES = frozenset({'contagem', 'normalizacao'})
OUTPUT_LIMIT = 49_152
EXTERNAL = {'hermes': 'hermes', 'codex': 'codex', 'claude-code': 'claude', 'modelo-local': 'ollama'}
ADAPTERS = frozenset((*EXTERNAL, 'openai-api', 'local-texto'))
USAGE = {'cpu_us', 'rss_pico_kib', 'tokens_modelo', 'custo_microusd'}


def natural(value):
    return type(value) is int and 0 <= value < 2**63


def valid_result(kind, result):
    if type(result) is not dict:
        return False
    if kind == 'normalizacao':
        return result.keys() == {'texto'} and type(result['texto']) is str and len(result['texto'].encode()) <= OUTPUT_LIMIT
    return (kind == 'contagem' and result.keys() == {'palavras', 'bytes_utf8', 'linhas'}
            and all(map(natural, result.values())))


def valid_usage(usage):
    return (type(usage) is dict and usage.keys() == USAGE and all(map(natural, usage.values()))
            and usage['tokens_modelo'] == usage['custo_microusd'] == 0)


def lease_ms():
    return clock_gettime_ns(CLOCK_BOOTTIME) // 1_000_000


class Adapter(Protocol):
    def execute(self, kind: str, text: str, timeout_ms: int) -> tuple[dict | None, str | None]: ...


class LocalText:
    @contextmanager
    def start(self):
        """Lança o processo fixo; só recebe dados depois do checkpoint de partida."""
        script = Path(__file__).with_name('agent_worker.py').resolve(strict=True)
        with TemporaryDirectory(prefix='engrenagem-worker-') as area:
            process = subprocess.Popen([sys.executable, '-IB', '-X', 'utf8', str(script), str(os.getpid())], cwd=area,
                                       env={'LC_ALL': 'C.UTF-8'}, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                yield process
            finally:
                try:
                    self.stop(process)
                finally:
                    for pipe in (process.stdin, process.stdout):
                        if pipe is not None:
                            pipe.close()

    @staticmethod
    def stop(process):
        if process.poll() is not None:
            return 'saida_observada'
        try:
            fd = os.pidfd_open(process.pid)
        except ProcessLookupError:
            process.poll()
            return 'saida_observada' if process.returncode is not None else 'sem_confirmacao'
        try:
            for sig, label in ((signal.SIGTERM, 'sigterm'), (signal.SIGKILL, 'sigkill')):
                sent = True
                try:
                    signal.pidfd_send_signal(fd, sig)
                except ProcessLookupError:
                    sent = False
                try:
                    process.wait(timeout=0.15)
                    return label if sent else 'saida_observada'
                except subprocess.TimeoutExpired:
                    pass
            return 'sem_confirmacao'
        finally:
            os.close(fd)

    @staticmethod
    def exchange(process, payload, timeout_ms, stop_requested, write_chunk=None, observe=None, deadline=None):
        if deadline is None:
            deadline = lease_ms() + timeout_ms
        offset, output = 0, bytearray()
        sink, source = process.stdin, process.stdout
        if sink is None or source is None:
            return b'', 'falha_do_worker'
        with DefaultSelector() as io:
            for stream, event in ((sink, EVENT_WRITE), (source, EVENT_READ)):
                os.set_blocking(stream.fileno(), False)
                io.register(stream, event)
            while True:
                if stop_requested():
                    return b'', 'cancelamento_solicitado'
                remaining = deadline - lease_ms()
                if remaining <= 0:
                    return b'', 'timeout'
                if not io.get_map() and process.poll() is not None:
                    stamp = lease_ms()
                    if observe is not None:
                        observe(stamp)
                    return (bytes(output), None) if stamp < deadline else (b'', 'timeout')
                for key, event in io.select(min(0.05, remaining / 1000)):
                    if event == EVENT_WRITE:
                        try:
                            chunk = payload[offset:offset + 8192]
                            sent = os.write(key.fd, chunk) if write_chunk is None else write_chunk(key.fd, chunk)
                            if sent is None:
                                return b'', 'cancelamento_solicitado'
                            if sent == 0:
                                return b'', 'timeout'
                            offset += sent
                        except BlockingIOError:
                            continue
                        except BrokenPipeError:
                            return b'', 'falha_do_worker'
                        if offset == len(payload):
                            io.unregister(sink)
                            sink.close()
                    else:
                        try:
                            data = os.read(key.fd, 8192)
                        except BlockingIOError:
                            continue
                        if not data:
                            io.unregister(source)
                        output.extend(data)
                        if len(output) > OUTPUT_LIMIT:
                            return b'', 'saida_invalida'

    def collect(self, process, kind, text, timeout_ms, stop_requested=lambda: False,
                write_chunk=None, observe=None, deadline=None):
        if kind not in LOCAL_CAPABILITIES:
            return None, 'capacidade_nao_autorizada', None, self.stop(process)
        payload = json.dumps({'tipo': kind, 'texto': text}, ensure_ascii=False).encode()
        output, error = self.exchange(process, payload, timeout_ms, stop_requested, write_chunk, observe, deadline)
        if error:
            return None, error, None, self.stop(process)
        if process.returncode != 0:
            return None, 'falha_do_worker', None, 'saida_observada'
        try:
            response = json.loads(output)
            result, usage = response['resultado'], response['consumo']
            if not valid_result(kind, result) or not valid_usage(usage):
                raise ValueError('envelope inválido')
        except (ValueError, KeyError, TypeError, RecursionError):
            return None, 'saida_invalida', None, 'saida_observada'
        return result, None, usage, 'saida_observada'

    def execute(self, kind, text, timeout_ms):
        try:
            with self.start() as process:
                result, error, _, _ = self.collect(process, kind, text, timeout_ms)
                return result, error
        except subprocess.TimeoutExpired:
            return None, 'timeout'
        except (OSError, ValueError):
            return None, 'falha_do_worker'


def probe(adapter):
    if adapter == 'local-texto':
        return {'execucao': 'local', 'disponivel': True, 'binario_detectado': True,
                'capacidades_verificadas': sorted(LOCAL_CAPABILITIES), 'rede': False}
    return {'execucao': 'bloqueada', 'disponivel': False,
            'binario_detectado': bool(adapter in EXTERNAL and which(EXTERNAL[adapter])),
            'capacidades_verificadas': [], 'rede': False,
            'motivo': 'execução externa não habilitada; autenticação e capacidade não verificadas'}
