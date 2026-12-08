"""Planos passivos de provedores e contrato HTTP textual testável.

O transporte de ensaio usa apenas loopback literal, sem credenciais. Não
abre sessão de CLI nem habilita um provedor na fila de execução.
"""
from http.client import HTTPConnection, HTTPException
import json
import re
from shutil import which

from ..core.config import CoreError

PUBLIC_PROMPT = 'Responda somente com OK.'
CLI_NAMES = {'hermes': 'hermes', 'codex': 'codex', 'claude-code': 'claude'}
MODEL = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,100}')
RESPONSE_LIMIT = 32768


def http_plan(provider, model, output_tokens):
    if provider not in {'openai-api', 'modelo-local'} or not isinstance(model, str) or not MODEL.fullmatch(model):
        raise CoreError('provedor ou modelo inválido')
    if type(output_tokens) is not int or not 1 <= output_tokens <= 128:
        raise CoreError('teste admite limite de saída de 1 a 128 tokens')
    payload = {'model': model, 'messages': [{'role': 'user', 'content': PUBLIC_PROMPT}], 'stream': False}
    if provider == 'openai-api':
        path = '/v1/chat/completions'
        payload['max_completion_tokens'] = output_tokens
    else:
        path = '/api/chat'
        payload['options'] = {'num_predict': output_tokens}
    return {'provedor': provider, 'metodo': 'POST', 'path': path, 'json': payload, 'limite_saida': output_tokens}


def costs(input_tokens, output_tokens, input_rate, output_rate, ceiling):
    """Faturamento estimado em microusd; taxas em microusd por milhão de tokens."""
    if any(type(x) is not int or not 0 <= x <= 10**12
           for x in (input_tokens, output_tokens, input_rate, output_rate, ceiling)):
        raise CoreError('orçamento inválido ou desconhecido')
    cost = (input_tokens * input_rate + output_tokens * output_rate + 999999) // 1000000
    if cost > ceiling:
        raise CoreError('estimativa excede orçamento declarado')
    return cost


def budget_quote(plan, budget):
    if not isinstance(budget, dict) or budget.keys() != {'entrada', 'tarifa_entrada', 'tarifa_saida', 'teto'}:
        raise CoreError('informe os quatro campos do orçamento')
    entered = budget['entrada']
    if type(entered) is not int or not 1 <= entered <= 8192:
        raise CoreError('limite de entrada deve ser de 1 a 8192 tokens')
    output = plan['limite_saida']
    estimate = costs(entered, output, budget['tarifa_entrada'], budget['tarifa_saida'], budget['teto'])
    return {**budget, 'tokens_saida_limite': output, 'tokens_total_limite': entered + output,
            'estimativa_maxima_microusd': estimate, 'faturamento_garantido': False}


def prepare(provider, model=None, output_tokens=16, *, budget=None):
    common = {'provedor': provider, 'entrada_sintetica': PUBLIC_PROMPT, 'arquivos': [],
              'execucao_habilitada': False, 'autorizacao_externa': 'necessaria', 'custo_microusd': None}
    if provider in CLI_NAMES:
        if budget is not None:
            raise CoreError('orçamento estruturado disponível apenas para contratos HTTP')
        # Receitas são material de revisão, não comandos executados pelo produto.
        recipes = {
            'hermes': ['hermes', 'chat', '--oneshot', '--query-file', '<arquivo-sintetico>', '--max-turns', '1'],
            'codex': ['codex', 'exec', '--ephemeral', '--sandbox', 'read-only', '--json', '-'],
            'claude-code': ['claude', '--print', '--no-session-persistence', '--tools', '', '--output-format', 'json',
                            '--max-turns', '1', '--max-budget-usd', '<teto-aprovado>'],
        }
        return {**common, 'argv_proposto': recipes[provider], 'binario_detectado': bool(which(CLI_NAMES[provider])),
                'bloqueio': 'requer perfil descartável, ferramentas desabilitadas e limites verificáveis'}
    plan = http_plan(provider, model, output_tokens)
    return {**common, **plan, 'orcamento': budget_quote(plan, budget) if budget is not None else None,
            'cancelamento_remoto': 'nao_verificado',
            'bloqueio': 'destino/TLS, tarifas e autorização precisam ser verificados; não há executor remoto'}


def wire(connection, plan, *, budget=None):
    """Ensaio do contrato limitado a loopback literal e sem autenticação/redirect."""
    try:
        if connection.host != '127.0.0.1' or plan != http_plan(
                plan['provedor'], plan['json']['model'], plan['limite_saida']):
            raise CoreError('ensaio restrito a loopback e ao plano sintético')
        if budget is not None:
            budget_quote(plan, budget)
        connection.request('POST', plan['path'], json.dumps(plan['json']).encode(),
                           {'Content-Type': 'application/json', 'Accept': 'application/json'})
        with connection.getresponse() as response:
            if response.status != 200:
                raise CoreError(f'HTTP {response.status}')
            payload = response.read(RESPONSE_LIMIT + 1)
            if len(payload) > RESPONSE_LIMIT:
                raise CoreError('resposta acima do limite')
            return json.loads(payload)
    except CoreError:
        raise
    except (OSError, ValueError, TypeError, KeyError, RecursionError, HTTPException) as exc:
        raise CoreError('falha de comunicação ou JSON inválido') from exc
    finally:
        connection.close()


def inspect_response(plan, data, *, budget=None):
    quote = budget_quote(plan, budget) if budget is not None else None
    try:
        if plan['provedor'] == 'openai-api':
            if len(data['choices']) != 1 or data['choices'][0]['finish_reason'] != 'stop':
                raise ValueError('sem conclusão textual')
            message = data['choices'][0]['message']
            usage = data['usage']
            entered, generated = usage['prompt_tokens'], usage['completion_tokens']
            if type(usage['total_tokens']) is not int or usage['total_tokens'] != entered + generated:
                raise ValueError('contadores inconsistentes')
        elif plan['provedor'] == 'modelo-local':
            if data['done'] is not True or data.get('done_reason') != 'stop':
                raise ValueError('resposta incompleta')
            message = data['message']
            entered, generated = data['prompt_eval_count'], data['eval_count']
        else:
            raise ValueError('provedor não reconhecido')
        if (type(entered) is not int or type(generated) is not int or not 0 <= entered <= 8192
                or not 0 <= generated <= plan['limite_saida'] or message.get('tool_calls')
                or message.get('function_call') or not isinstance(message['content'], str)
                or len(message['content'].encode()) > 4096):
            raise ValueError('dados fora dos limites')
        if quote is not None and entered > quote['entrada']:
            raise CoreError('resposta excede limite declarado de tokens de entrada')
        estimated = (costs(entered, generated, quote['tarifa_entrada'], quote['tarifa_saida'], quote['teto'])
                     if quote is not None else None)
        return {'texto': message['content'], 'tokens_entrada': entered,
                'tokens_saida': generated, 'tokens_total': entered + generated, 'custo_microusd': None,
                'custo_estimado_microusd': estimated}
    except CoreError:
        raise
    except (TypeError, IndexError, KeyError, ValueError, AttributeError) as exc:
        raise CoreError('resposta incompatível ou acima do orçamento de tokens') from exc


def probe_loopback(provider, model, port, output_tokens, *, budget):
    """Ensaio integrado com texto fixo e limites; não exposto pela CLI de tarefas."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise CoreError('porta loopback inválida')
    plan = http_plan(provider, model, output_tokens)
    budget_quote(plan, budget)
    response = wire(HTTPConnection('127.0.0.1', port, timeout=2), plan, budget=budget)
    return {**inspect_response(plan, response, budget=budget), 'escopo': 'ensaio_local'}
