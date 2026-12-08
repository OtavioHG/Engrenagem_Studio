"""Servidor loopback do Studio. Inicialização nunca cria ou migra bancos."""
from argparse import ArgumentParser
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3

from .core.config import CoreError, Settings
from .core.storage import Storage
from .engines.engineering_quality import strict_json
from .studio_data import Conflict, OPERATIONS, dispatch

ASSETS = Path(__file__).with_name('studio_assets')
SOURCE_WORKSPACE = Path(__file__).resolve().parents[1]
STATIC = {'/': ('index.html', 'text/html'), '/assets/style.css': ('style.css', 'text/css'),
          **{f'/assets/{name}.mjs': (f'{name}.mjs', 'text/javascript') for name in ('app', 'views', 'diagram')}}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"
MAX_BODY = 262144


class Handler(BaseHTTPRequestHandler):
    server_version = 'EngrenagemStudio'
    sys_version = ''

    def log_message(self, *_):
        pass  # Não registrar consultas, caminhos ou credenciais de sessão.

    def respond(self, status, content, kind='application/json'):
        self.send_response(status)
        for key, value in {'Content-Type': kind + '; charset=utf-8', 'Content-Length': str(len(content)),
                           'Content-Security-Policy': CSP, 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
                           'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Connection': 'close',
                           'Cross-Origin-Resource-Policy': 'same-origin'}.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)
        self.close_connection = True

    def json(self, status, data):
        self.respond(status, json.dumps(data, ensure_ascii=True, allow_nan=False).encode('ascii'))

    def error(self, status, message):
        self.json(status, {'erro': message})

    def host(self):
        return self.headers.get_all('Host') == [self.server.authority]

    def do_GET(self):
        if not self.host():
            return self.error(403, 'Host não autorizado.')
        item = STATIC.get(self.path)
        if item is None:
            return self.error(404, 'Rota não encontrada.')
        try:
            payload = (ASSETS / item[0]).read_bytes()
        except OSError:
            return self.error(404, 'Recurso local indisponível.')
        self.respond(200, payload, item[1])

    def do_POST(self):
        keys = self.headers.get_all('X-Studio-Key') or []
        if (not self.host() or self.headers.get_all('Origin') != [self.server.origin] or len(keys) != 1 or
                not compare_digest(keys[0].encode('latin-1'), self.server.key.encode('ascii'))):
            return self.error(403, 'Sessão ausente ou não autorizada. Abra a URL gerada pelo Studio.')
        op = self.path.removeprefix('/api/') if self.path.startswith('/api/') else ''
        if op not in OPERATIONS:
            return self.error(404, 'Operação não publicada.')
        length = self.headers.get_all('Content-Length') or []
        if (self.headers.get_all('Content-Type') != ['application/json'] or self.headers.get_all('Transfer-Encoding') or
                len(length) != 1 or not length[0].isascii() or not length[0].isdigit() or len(length[0]) > 6):
            return self.error(400, 'Use um corpo JSON com tamanho definido.')
        size = int(length[0])
        if not 1 <= size <= MAX_BODY:
            return self.error(413, 'Corpo fora da cota.')
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                return self.error(400, 'Corpo incompleto.')
            request = strict_json(raw.decode('utf-8'))
            if type(request) is not dict:
                return self.error(400, 'Objeto JSON obrigatório.')
        except (ValueError, RecursionError):
            return self.error(400, 'JSON inválido.')
        except OSError:
            return self.error(408, 'Envio interrompido.')
        try:
            result = dispatch(self.server.storage, op, request, self.server.writable, recovery=self.server.recovery)
        except Conflict as exc:
            return self.error(409, str(exc))
        except PermissionError:
            return self.error(403, 'Operação não permitida nesta sessão.')
        except CoreError as exc:
            return self.error(422, str(exc))
        except (ValueError, RecursionError):
            return self.error(422, 'Parâmetros inválidos.')
        except sqlite3.Error:
            return self.error(503, 'SQLite indisponível. Revise a operação antes de repetir.')
        except OSError:
            return self.error(503, 'Recurso local indisponível.')
        self.json(200, result)


class StudioServer(HTTPServer):
    storage: Storage
    writable: bool
    recovery: bool
    authority: str
    origin: str
    key: str

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(3)
        return conn, address

    def handle_error(self, request, client_address):
        pass  # Falhas de transporte não expõem dados da sessão.


def create_server(workspace, *, port=8786, writable=False, recovery=False):
    root = Path(workspace).resolve(strict=True)
    if type(port) is not int or not 0 <= port <= 65535:
        raise CoreError('porta deve ser um inteiro de 0 a 65535')
    if root == SOURCE_WORKSPACE or (root / 'engrenagem/studio.py').is_file():
        raise CoreError('use um workspace separado; a raiz principal não é aberta pelo Studio')
    properties = root.stat()
    if (writable or recovery) and (properties.st_mode & 0o077 or properties.st_uid != os.geteuid()):
        raise CoreError('edição exige workspace privado (0700), sob controle do operador')
    settings = Settings.load(root)
    storage = Storage(settings)
    try:
        with storage.transaction():
            pass
    except sqlite3.OperationalError as exc:
        if getattr(exc, 'sqlite_errorcode', None) == sqlite3.SQLITE_READONLY_ROLLBACK:
            raise CoreError('SQLite exige recuperação; use a CLI autorizada no workspace selecionado') from exc
        raise
    server = StudioServer(('127.0.0.1', port), Handler)
    server.storage = storage
    server.writable = writable
    server.recovery = recovery
    server.authority = f'127.0.0.1:{server.server_port}'
    server.origin = 'http://' + server.authority
    server.key = secrets.token_urlsafe(32)
    return server


def main():
    parser = ArgumentParser(description='Engrenagem Studio: interface exclusivamente em loopback')
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--porta', type=int, default=8786)
    parser.add_argument('--editar', action='store_true', help='autoriza edição visual e cancelamento no workspace privado')
    parser.add_argument('--autorizar-reconciliacao', action='store_true', help='autoriza reconciliação de todos os projetos do banco privado')
    args = parser.parse_args()
    try:
        with create_server(args.workspace, port=args.porta, writable=args.editar,
                           recovery=args.autorizar_reconciliacao) as server:
            print(f'{server.origin}/#chave={server.key}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except CoreError as exc:
        parser.exit(2, f'Studio: {exc}. Nenhuma migração automática.\n')
    except (OSError, sqlite3.Error):
        parser.exit(2, 'Studio: workspace, banco inicializado ou porta indisponível. Nenhuma migração automática.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
