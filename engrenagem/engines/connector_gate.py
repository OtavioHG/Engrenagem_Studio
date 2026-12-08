"""Admissão do laboratório descartável. Nenhum executor de inferência externo."""
from dataclasses import dataclass
import json

from ..core.config import CoreError
from ..core.events import publish
from .knowledge_schema import schema_sql
from .provider_contracts import CLI_NAMES, PUBLIC_PROMPT, RESPONSE_LIMIT


DDL = '''CREATE TABLE conectores_ensaios (
    provedor TEXT PRIMARY KEY NOT NULL, tokens INTEGER NOT NULL,
    microusd INTEGER NOT NULL, estado TEXT NOT NULL
)'''
POLICY_DDL = '''CREATE TABLE conectores_politica (
    id INTEGER PRIMARY KEY CHECK (id=1), profundidade INTEGER NOT NULL,
    concorrencia INTEGER NOT NULL, tokens INTEGER NOT NULL, microusd INTEGER NOT NULL
)'''


@dataclass(frozen=True, slots=True)
class Limits:
    depth: int = 0
    concurrency: int = 1
    tokens: int = 0
    microusd: int = 0

    def __post_init__(self):
        for value, low, high in ((self.depth, 0, 1), (self.concurrency, 1, len(CLI_NAMES)),
                                 (self.tokens, 0, 65536), (self.microusd, 0, 1000000)):
            if type(value) is not int or not low <= value <= high:
                raise CoreError('limites do laboratório inválidos')


def manifest(provider, **kwargs):
    limits = Limits(**kwargs)
    recipes = {
        'hermes': ['hermes', 'chat', '--oneshot', '--safe-mode', '--toolsets', '', '--max-turns', '1',
                   '--run-budget', '20', '--provider', '<provedor-fixo>', '--model', '<modelo-fixo>', '-q', PUBLIC_PROMPT],
        'codex': ['codex', '-a', 'on-request', 'exec', '--skip-git-repo-check', '--ephemeral', '--sandbox', 'read-only',
                  '--ignore-user-config', '-c', 'web_search="disabled"', '--json', '--model', '<modelo-fixo>', '-'],
        'claude-code': ['claude', '--bare', '--print', '--permission-mode', 'default', '--no-session-persistence',
                        '--no-chrome', '--strict-mcp-config', '--tools', '', '--output-format', 'json', '--max-turns', '1',
                        '--max-budget-usd', f'{limits.microusd // 1000000}.{limits.microusd % 1000000:06d}',
                        '--model', '<modelo-fixo>', PUBLIC_PROMPT],
    }
    if provider not in recipes:
        raise CoreError('conector desconhecido')
    return {'provedor': provider, 'argv_interno': recipes[provider], 'dados': PUBLIC_PROMPT,
            'profundidade_maxima': limits.depth, 'concorrencia_maxima': limits.concurrency,
            'tokens_reserva': limits.tokens, 'teto_local_microusd': limits.microusd,
            'prazo_local_s': 30, 'retentativas': 0, 'delegacao': 'proibida', 'execucao_habilitada': False,
            'orcamento_remoto_garantido': False, 'cancelamento_remoto': 'nao_verificado',
            'pendencias': ['credencial dedicada', 'modelo e tarifa', 'egress e bloqueio de ferramentas verificados',
                           'limite remoto verificável', 'autorização individual']}


class ConnectorGate:
    def __init__(self, storage, limits=Limits()):
        self.storage, self.limits = storage, limits

    @staticmethod
    def _check(conn):
        for name, expected in (('conectores_ensaios', DDL), ('conectores_politica', POLICY_DDL)):
            ddl = schema_sql(conn, name)
            if ddl is None:
                conn.execute(expected)
            elif ddl != expected:
                raise CoreError('estrutura do laboratório incompatível')

    @staticmethod
    def _bind_policy(conn, limit):
        proposed = (limit.depth, limit.concurrency, limit.tokens, limit.microusd)
        row = conn.execute('SELECT profundidade, concorrencia, tokens, microusd FROM conectores_politica WHERE id=1').fetchone()
        if row is None:
            if conn.execute('SELECT 1 FROM conectores_ensaios LIMIT 1').fetchone():
                raise CoreError('reservas sem política vinculada; use uma fixture nova')
            conn.execute('INSERT INTO conectores_politica VALUES (1,?,?,?,?)', proposed)
        elif tuple(row) != proposed:
            raise CoreError('política do laboratório diverge da primeira reserva')

    def reserve(self, provider, ancestors, tokens, microusd, *, external=False):
        limit = self.limits
        if provider not in CLI_NAMES:
            raise CoreError('conector desconhecido')
        if not limit.depth:
            raise CoreError('laboratório desabilitado')
        if external:
            raise CoreError('sem executor externo autorizado')
        # A única profundidade não nula transforma conectores em folhas.
        if ancestors != ():
            raise CoreError('delegação por conector não permitida')
        if type(tokens) is not int or type(microusd) is not int or min(tokens, microusd) < 0:
            raise CoreError('orçamento inválido')
        with self.storage.transaction(write=True) as conn:
            self._check(conn)
            self._bind_policy(conn, limit)
            if conn.execute('SELECT 1 FROM conectores_ensaios WHERE provedor=?', (provider,)).fetchone():
                raise CoreError('tentativa já reservada')
            running, reserved_tokens, reserved_cost = conn.execute('''SELECT count(CASE WHEN estado='reservado' THEN 1 END),
                coalesce(sum(tokens),0), coalesce(sum(microusd),0) FROM conectores_ensaios''').fetchone()
            if running >= limit.concurrency:
                raise CoreError('limite de concorrência do laboratório')
            if reserved_tokens + tokens > limit.tokens or reserved_cost + microusd > limit.microusd:
                raise CoreError('limite de orçamento do laboratório')
            conn.execute('INSERT INTO conectores_ensaios VALUES (?,?,?,?)', (provider, tokens, microusd, 'reservado'))
            publish(conn, 'conectores.reservado', provider, {'tokens': tokens, 'microusd': microusd})
        return {'provedor': provider, 'profundidade': 1, 'estado': 'reservado'}

    def finish(self, provider, state):
        # Chamador confiável deve ter reaped o sandbox; timeout sozinho não é prova.
        if state != 'saida_observada':
            raise CoreError('saída não confirmada')
        with self.storage.transaction(write=True) as conn:
            self._check(conn)
            self._bind_policy(conn, self.limits)
            row = conn.execute('SELECT estado FROM conectores_ensaios WHERE provedor=?', (provider,)).fetchone()
            if row is None:
                raise CoreError('sem reserva correspondente')
            if row[0] == 'reservado':
                conn.execute('UPDATE conectores_ensaios SET estado=? WHERE provedor=?', (state, provider))
                publish(conn, 'conectores.encerrado', provider, {'estado': state})


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('chave JSON duplicada')
        value[key] = item
    return value


def interpret(provider, raw, returncode, token_limit):
    """Aceita somente o contrato sintético; saída não vira comando ou tarefa."""
    if returncode != 0 or len(raw) > RESPONSE_LIMIT or type(token_limit) is not int or token_limit < 1:
        raise CoreError('saída de conector inválida')
    try:
        if provider == 'hermes':
            if raw.decode().strip() == 'OK':
                return {'resposta': 'OK', 'tokens_observados': None}
        elif provider == 'codex':
            events = [json.loads(line, object_pairs_hook=_unique_object) for line in raw.splitlines()]
            kinds = [event['type'] for event in events]
            if kinds in (['thread.started', 'turn.started', 'item.completed', 'turn.completed'],
                         ['turn.started', 'item.completed', 'turn.completed']):
                item, usage = events[-2]['item'], events[-1]['usage']
                if item['type'] == 'agent_message' and item['text'].strip() == 'OK':
                    return _bounded_usage(usage['input_tokens'], usage['output_tokens'], token_limit)
        elif provider == 'claude-code':
            reply = json.loads(raw, object_pairs_hook=_unique_object)
            if (reply['type'] == 'result' and reply['subtype'] == 'success' and reply['is_error'] is False
                    and type(reply['num_turns']) is int and reply['num_turns'] == 1
                    and reply['result'].strip() == 'OK'):
                usage = reply['usage']
                inputs = [usage['input_tokens'], usage.get('cache_creation_input_tokens', 0),
                          usage.get('cache_read_input_tokens', 0)]
                if all(type(n) is int and n >= 0 for n in inputs):
                    return _bounded_usage(sum(inputs), usage['output_tokens'], token_limit)
    except CoreError:
        raise
    except (AttributeError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise CoreError('resposta sintética inválida') from exc
    raise CoreError('resposta sintética inválida')


def _bounded_usage(entered, generated, limit):
    if any(type(n) is not int or n < 0 for n in (entered, generated)) or entered + generated > limit:
        raise CoreError('orçamento de tokens excedido ou desconhecido')
    return {'resposta': 'OK', 'tokens_observados': entered + generated}
