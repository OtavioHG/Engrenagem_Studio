"""Prova host-local de timeout, cancelamento e morte do supervisor sem rede."""
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import sys
from time import monotonic


def await_ready(process, timeout=5):
    if process.stdout is None:
        raise RuntimeError('fixture sem pipe de prontidão')
    expected = b'pronto\n'
    received = bytearray()
    fd = process.stdout.fileno()
    os.set_blocking(fd, False)
    deadline = monotonic() + timeout
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_READ)
        while received != expected:
            remaining = deadline - monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise RuntimeError('fixture não sinalizou prontidão no prazo')
            try:
                chunk = os.read(fd, len(expected) - len(received))
            except BlockingIOError:
                continue
            received.extend(chunk)
            if not chunk or not expected.startswith(received):
                raise RuntimeError('fixture sinalizou prontidão inválida')


def sandbox():
    binary = shutil.which('bwrap')
    if not binary:
        raise RuntimeError('bubblewrap não instalado')
    return [binary, '--unshare-all', '--die-with-parent', '--clearenv', '--ro-bind', '/usr', '/usr',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--symlink', 'usr/bin', '/bin',
            '--proc', '/proc', '--dev', '/dev', '--size', '1048576', '--tmpfs', '/lab', '--chdir', '/lab',
            '--', '/usr/bin/python3', '-IB', '-c',
            'import pathlib,socket,sys,time\n'
            'if [name for _,name in socket.if_nameindex()] != ["lo"] or pathlib.Path(sys.argv[1]).exists():\n'
            '    raise RuntimeError("fronteira da fixture inesperada")\n'
            'print("pronto", flush=True); time.sleep(60)', str(Path.home())]


def observe_exit(pidfd, timeout):
    with selectors.DefaultSelector() as selector:
        selector.register(pidfd, selectors.EVENT_READ)
        if not selector.select(timeout):
            return None
    return os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOWAIT)


def check(mode):
    if mode not in {'timeout', 'cancelamento', 'interrupcao'}:
        raise ValueError('modo de confinamento desconhecido')
    argv = sandbox()
    if mode == 'interrupcao':
        # O intermediário é o supervisor real desta fixture, sem outros filhos.
        argv = [sys.executable, '-IB', '-c', 'import subprocess,sys; subprocess.run(sys.argv[1:])', *argv]
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True, env={}) as proc:
        pidfd = None
        try:
            pidfd = os.pidfd_open(proc.pid)
            await_ready(proc)
            if mode == 'timeout' and observe_exit(pidfd, .15) is not None:
                raise RuntimeError('fixture encerrou antes do timeout')
            sig = signal.SIGTERM if mode == 'cancelamento' else signal.SIGKILL
            signal.pidfd_send_signal(pidfd, sig)
            outcome = observe_exit(pidfd, 4)
            if outcome is None:
                raise RuntimeError('saída do processo direto não confirmada no prazo')
            if outcome.si_code != os.CLD_KILLED or outcome.si_status != sig:
                raise RuntimeError('código de saída inesperado na fixture')
            if proc.stdout is None:
                raise RuntimeError('fixture sem pipe de saída')
            # EOF comprova o fechamento dos descritores observados, não de qualquer processo.
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                if not selector.select(4) or os.read(proc.stdout.fileno(), 1) != b'':
                    raise RuntimeError('EOF do pipe não confirmado no prazo')
        except BaseException:
            # WNOWAIT deixa o líder como filho coletável, mantendo o ID do grupo
            # reservado até a limpeza. Nunca sinalize o grupo após o wait final.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
        finally:
            if pidfd is not None:
                os.close(pidfd)
            proc.wait(timeout=4)
    print(f'{mode}: sinal/saída do processo direto e EOF confirmados; namespace só com loopback', flush=True)


if __name__ == '__main__':
    for scenario in ('timeout', 'cancelamento', 'interrupcao'):
        check(scenario)
