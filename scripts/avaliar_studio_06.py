#!/usr/bin/env python3
"""Fase 06: TIE real e prova HTTP local descartável; JSON em stdout."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import file_digest, sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.util import find_spec
import json
from math import ceil
import os
from pathlib import Path
import platform
import shutil
import socket
import sqlite3
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
MAIN_DB = ROOT / 'data/studio.sqlite3'
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

from engrenagem.core.config import Settings
from engrenagem.core.events import EventStream
from engrenagem.core.projects import Projects
from engrenagem.core.storage import Storage
from engrenagem.engines import tie_catalog, tie_evaluation

# Links são dados para o contrato do catálogo; o script nunca os abre.
CANDIDATES = (
    ('nativo', 'Browser HTML/CSS/JS + Python stdlib', 'metodologia',
     'https://docs.python.org/3/library/http.server.html', 'base',
     'Primeira fatia local sem toolchain nova.', 'Tratar http.server como componente de produção.',
     'Reutiliza o Core Python; a interface assume composição e testes próprios.'),
    ('tauri', 'Tauri / Rust / WebKitGTK', 'framework',
     'https://v2.tauri.app/start/prerequisites/', 'empacotamento',
     'Reavaliar se a distribuição desktop for requisito.', 'Introduzir empacotamento antes do MVP.',
     'Adiciona uma fronteira desktop/IPC e uma matriz de builds, ainda não ensaiadas.'),
    ('react-typescript', 'React / TypeScript', 'framework',
     'https://react.dev/learn/add-react-to-an-existing-project', 'base',
     'Reavaliar com uma fatia equivalente e estado de UI mais complexo.', 'Assumir ganho sem medir o build.',
     'Candidato a componentes e contratos tipados, com pipeline de frontend adicional.'),
    ('tailwind-shadcn-radix-lucide', 'Tailwind / shadcn / Radix / Lucide', 'design',
     'https://ui.shadcn.com/', 'design',
     'Reavaliar por componente se houver lacunas no sistema visual.', 'Adotar o conjunto como requisito inicial.',
     'Estilo, componentes, primitivas e ícones atendem necessidades diferentes; acessibilidade exige teste.'),
    ('react-flow', 'React Flow', 'biblioteca',
     'https://reactflow.dev/', 'grafos',
     'Prototipar se edição de grafos interativos for obrigatória.', 'Usar para uma visualização estática simples.',
     'Candidato a editar nós e conexões com integração ao frontend React.'),
    ('monaco', 'Monaco', 'biblioteca',
     'https://microsoft.github.io/monaco-editor/', 'editor',
     'Prototipar se houver necessidade de recursos de edição semelhantes a IDE.', 'Introduzir antes do contrato do editor.',
     'Medir inicialização, workers e empacotamento num caso real antes da adoção.'),
    ('codemirror', 'CodeMirror', 'biblioteca',
     'https://codemirror.net/', 'editor',
     'Prototipar se o campo nativo não atender a edição extensível.', 'Inferir menor custo sem medir.',
     'Comparar com Monaco na mesma carga, incluindo extensões e teclado.'),
    ('mermaid', 'Mermaid', 'biblioteca',
     'https://mermaid.js.org/', 'diagramas',
     'Prototipar renderização de diagramas declarativos.', 'Usar como substituto de um editor de grafos.',
     'Avaliar política de conteúdo, geração de SVG e representação textual acessível.'),
    ('motion', 'Motion', 'biblioteca',
     'https://motion.dev/', 'animacao',
     'Reavaliar se transições nativas não atenderem às interações.', 'Depender de animação para comunicar estado.',
     'Comparar com CSS e verificar preferência por movimento reduzido.'),
    ('playwright', 'Playwright', 'automacao',
     'https://playwright.dev/python/docs/browsers', 'teste',
     'Executar E2E só com binding e navegador já utilizáveis localmente.', 'Instalar pacote ou baixar navegador nesta fase.',
     'Ferramenta de teste, não dependência da UI; HTTP por stdlib não substitui E2E.'),
)
PARENT_REFERENCES = {'tauri', 'react-typescript', 'playwright'}
SAMPLES = 20
BIND = '127.0.0.1'
ASSETS = {
    '/': ('text/html; charset=utf-8', b'''<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>Fixture Studio</title><link rel="stylesheet" href="/studio.css">
<main><h1>Cat&aacute;logo local</h1><p id="estado" role="status">Carregando</p></main>
<script defer src="/studio.js"></script></html>'''),
    '/studio.css': ('text/css; charset=utf-8', b'main { max-width: 60ch; margin: 2rem auto; }\n'),
    '/studio.js': ('text/javascript; charset=utf-8', b'''const estado = document.querySelector('#estado');
fetch('/api/estado', {redirect: 'error'}).then(response => {
  if (!response.ok) throw Error('HTTP');
  return response.json();
}).then(data => { estado.textContent = `${data.total} tecnologias`; })
  .catch(() => { estado.textContent = 'Falha ao ler o cat\xc3\xa1logo'; });
'''),
}
API = '/api/estado'
CSP = "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest_main():
    try:
        with MAIN_DB.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()
    except FileNotFoundError:
        return None


def inventory():
    cmds = ('node', 'npm', 'rustc', 'cargo', 'pkg-config', 'playwright', 'firefox',
            'chromium', 'chromium-browser', 'google-chrome', 'microsoft-edge')
    binaries = {name: shutil.which(name) for name in cmds}
    webkit = None
    if binaries['pkg-config']:
        probe = subprocess.run([binaries['pkg-config'], '--modversion', 'webkit2gtk-4.1'],
                               capture_output=True, text=True, timeout=5, check=False)
        if probe.returncode == 0:
            webkit = probe.stdout.strip()
    node_bindings = None
    if binaries['node']:
        env = {k: v for k, v in os.environ.items() if k not in ('NODE_OPTIONS', 'NODE_COMPILE_CACHE')}
        probe = subprocess.run([binaries['node'], '-e', '''
const pkgs = ['playwright', 'playwright-core', '@playwright/test'];
console.log(JSON.stringify(Object.fromEntries(pkgs.map(p => {
  try { require.resolve(p); return [p, true]; }
  catch (error) { if (error.code !== 'MODULE_NOT_FOUND') throw error; return [p, false]; }
}))));'''], cwd=ROOT, env=env, capture_output=True, text=True, timeout=5, check=False)
        if probe.returncode == 0:
            node_bindings = json.loads(probe.stdout)
    py_binding = find_spec('playwright') is not None
    cli = bool(binaries['playwright'])
    found = py_binding or cli or bool(node_bindings and any(node_bindings.values()))
    playwright_status = ('detectado_sem_validar_navegador' if found else
                         'nao_detectado' if node_bindings is not None or not binaries['node'] else
                         'sondagem_node_inconclusiva')
    return {
        'sistema': platform.system(), 'kernel': platform.release(), 'arquitetura': platform.machine(),
        'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
        'interfaces_rede': [name for _, name in socket.if_nameindex()],
        'executaveis_path': {name: path is not None for name, path in binaries.items()},
        'webkit2gtk_4_1_pkg_config': webkit,
        'playwright': {'binding_python': py_binding, 'cli_path': cli,
                       'bindings_node_resolviveis_na_raiz': node_bindings, 'estado': playwright_status,
                       'processo_de_browser_iniciado': False, 'e2e_executado': False},
    }


def run_tie(storage, project):
    migration = tie_catalog.migrate(storage)
    origin, channel = 'oficial', 'studio-fase06'
    items = []
    for key, name, kind, url, area, _, _, impact in CANDIDATES:
        provenance = ('Metadados públicos conferidos pelo coordenador; sem nova consulta.'
                      if key in PARENT_REFERENCES else 'Ponteiro bibliográfico não aberto nesta execução.')
        items.append(dict(chave=key, nome=name, tipo=kind, versao='nao-fixada', referencia=url,
                          descricao=impact, alertas=[provenance], requisitos=[f'Papel: {area}']))
    batch = dict(apos='', proximo='fase06-catalogo', itens=items)
    receipt = tie_catalog.ingest(storage, project, origin, channel, batch)
    revisions = {row['dados']['chave']: row for row in tie_catalog.listing(storage, project)}
    require(receipt['adicionados'] == len(CANDIDATES) == len(revisions), 'catálogo incompleto')
    replay = tie_catalog.ingest(storage, project, origin, channel, batch)
    require(replay == receipt, 'recibo de replay divergente')

    candidates = []
    for key, _, _, _, area, use, avoid, impact in CANDIDATES:
        row = revisions[key]
        request = {'medidas': {}, 'contexto': {
            'usar': use, 'evitar': avoid, 'impacto': impact,
            'riscos': ['Sem evidência de produto que satisfaça o contrato de medidas do TIE nesta rodada.'],
        }}
        evaluation = tie_evaluation.evaluate(storage, project, row['ordem'], request)
        candidates.append({'chave': key, 'papel': area,
                           'revisao': {k: row[k] for k in ('ordem', 'id', 'origem', 'canal', 'hash', 'dados')},
                           'avaliacao': evaluation})
    orders = [candidate['avaliacao']['ordem'] for candidate in candidates]
    for candidate, order in zip(candidates, orders, strict=True):
        # Só a base provisória pede alternativas; o engine aceita até 10 IDs.
        alternatives = orders[1:] if candidate['chave'] == 'nativo' else ()
        recommendation = tie_evaluation.recommend(storage, project, order, alternatives)
        require(all(recommendation[k] == v for k, v in candidate['avaliacao'].items()),
                'recomendação não leu a avaliação persistida esperada')
        require((recommendation['pontuacao'], recommendation['confianca'], recommendation['cobertura'],
                 recommendation['veredito'], recommendation['altera_projeto']) ==
                (None, None, 0, 'inconclusivo', False), 'resultado indevido para critérios ausentes')
        require([alt['ordem'] for alt in recommendation['alternativas']] == list(alternatives),
                'alternativas não retornadas pelo TIE')
        candidate['recomendacao'] = recommendation
    reason = ('TIE aceita apenas referências HTTPS ou ensaio concluído do projeto. O spike local não é '
              'um ensaio TIE; a receita de ordenação disponível não mede Studio. Os links de catálogo '
              'não atestam execução. Sem nota atribuída; comparavel=true só reflete conjuntos vazios iguais.')
    return {'migracao': migration, 'ingestao': receipt, 'replay_mesmo_recibo': replay == receipt,
            'candidatos': candidates, 'comparacao_com_medidas': False, 'limite': reason}


def native_probe(storage, project, expected_total):
    expected_host = ''

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get_all('Host') != [expected_host]:
                self.reply(421, 'text/plain', b'host inesperado')
            elif self.path in ASSETS:
                self.reply(200, *ASSETS[self.path])
            elif self.path == API:
                total = len(tie_catalog.listing(storage, project))
                self.reply(200, 'application/json', json.dumps({'total': total}).encode('ascii'))
            else:
                self.reply(404, 'text/plain', b'rota desconhecida')

        def reply(self, status, content_type, body):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Security-Policy', CSP)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    started = perf_counter_ns()
    with HTTPServer((BIND, 0), Handler) as server:
        expected_host = f'{BIND}:{server.server_port}'
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
        thread.start()
        startup_ns = perf_counter_ns() - started

        def request(path, headers=None):
            client = HTTPConnection(BIND, server.server_port, timeout=3)
            try:
                stamp = perf_counter_ns()
                client.request('GET', path, headers=headers or {})
                with client.getresponse() as response:
                    body = response.read()
                    ns = perf_counter_ns() - stamp
                    return response.status, response.getheader('Content-Type'), body, ns
            finally:
                client.close()

        routes = {}
        try:
            for path, (kind, expected) in {**ASSETS, API: ('application/json', None)}.items():
                durations, codes = [], Counter()
                valid = 0
                body = b''
                for _ in range(SAMPLES):
                    status, content_type, body, span = request(path)
                    codes[status] += 1
                    if status == 200 and content_type == kind and (
                        body == expected if expected is not None else json.loads(body) == {'total': expected_total}
                    ):
                        valid += 1
                    durations.append(span)
                require(valid == SAMPLES, f'amostra HTTP divergente em {path}')
                routes[path] = {'http_status': dict(codes), 'amostras_ok': valid,
                                'bytes_corpo': len(body), 'sha256_corpo': sha256(body).hexdigest(),
                                'p50_us': round(median(durations) / 1_000, 1),
                                'p95_us': round(sorted(durations)[ceil(0.95 * SAMPLES) - 1] / 1_000, 1)}
            controls = {'rota_inexistente': request('/fora')[0],
                        'host_inesperado': request('/', {'Host': 'outro.invalid'})[0]}
            require(controls == {'rota_inexistente': 404, 'host_inesperado': 421}, 'controle HTTP divergente')
        finally:
            server.shutdown()
            thread.join()
    return {'bind': BIND, 'porta': 'efemera', 'amostras_por_rota': SAMPLES,
            'inicio_ate_thread_us': round(startup_ns / 1_000, 1), 'rotas': routes,
            'controles_http': controls, 'cliente': 'http.client; conexões novas sequenciais',
            'dependencias_terceiras_do_spike': 0, 'renderizacao_ou_js_no_browser_medidos': False}


def main():
    before = digest_main()
    try:
        environment = inventory()
        with TemporaryDirectory(prefix='genesis-fase06-') as tmp:
            workspace = Path(tmp).resolve()
            (workspace / 'config').mkdir(mode=0o700)
            settings = Settings.load(workspace)
            require(settings.database.is_relative_to(workspace) and not settings.database.exists(),
                    'SQLite descartável não é novo ou está fora do temporário')
            storage = Storage(settings)
            core = storage.init()
            project = Projects(storage).add('Studio Fase 06 descartável', workspace)['id']
            tie = run_tie(storage, project)
            spike = native_probe(storage, project, len(CANDIDATES))
            with storage.transaction() as conn:
                integrity = [row[0] for row in conn.execute('PRAGMA integrity_check')]
            events = dict(Counter(row['tipo'] for row in EventStream(storage).read() if row['tipo'].startswith('tie.')))
            require(integrity == ['ok'] and events == {'tie.migrado': 1, 'tie.lote_importado': 1,
                                                      'tie.avaliado': len(CANDIDATES)}, 'persistência TIE divergente')
            tie['eventos'] = events
            tie['sqlite_descartavel'] = {'core_esquema': core['esquema'], 'integrity_check': integrity,
                                         'bytes_arquivo': settings.database.stat().st_size}
        require(not workspace.exists(), 'workspace descartável não removido')
        tie['sqlite_descartavel']['diretorio_removido'] = True
    finally:
        after = digest_main()
        require(before == after, 'SHA-256 do banco principal divergiu; a evidência não será emitida')
    output = {'fase': '06', 'registrado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'banco_principal': {'arquivo': str(MAIN_DB.relative_to(ROOT)), 'somente_hash': True,
                                  'sha256_antes': before, 'sha256_depois': after},
              'ambiente': environment, 'tie': tie, 'spike_nativo': spike,
              'decisao': {'estado': 'provisoria_do_implementador', 'base': 'nativo',
                          'playwright': 'somente com binding e browser locais, sem instalação',
                          'outras_opcoes_com_medidas_de_produto': []}}
    print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
