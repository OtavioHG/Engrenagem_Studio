"""Contrato HTTP real com servidor sintético local; nunca chama provedores."""
from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
import unittest

from engrenagem.core.config import CoreError
from engrenagem.engines.provider_contracts import (
    PUBLIC_PROMPT, costs, http_plan, inspect_response, prepare, wire,
)


@contextmanager
def server(response, status=200):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            received.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

    with HTTPServer(('127.0.0.1', 0), Handler) as listener:
        thread = Thread(target=listener.serve_forever, kwargs={'poll_interval': .02})
        thread.start()
        try:
            yield listener.server_port, received
        finally:
            listener.shutdown()
            thread.join(timeout=4)


class ProviderTests(unittest.TestCase):
    def test_adaptador_de_ensaio_une_transporte_validacao_e_orcamento(self):
        from engrenagem.engines import provider_contracts as contracts

        payload = {'choices': [{'message': {'content': 'OK'}, 'finish_reason': 'stop'}],
                   'usage': {'prompt_tokens': 10, 'completion_tokens': 1, 'total_tokens': 11}}
        budget = {'entrada': 12, 'tarifa_entrada': 1000000, 'tarifa_saida': 2000000, 'teto': 28}
        with server(payload) as (port, received):
            result = contracts.probe_loopback('openai-api', 'modelo-fixture', port, 8, budget=budget)
            self.assertEqual(len(received), 1)
            self.assertEqual(result['custo_estimado_microusd'], 12)
            self.assertEqual(result['tokens_total'], 11)
            self.assertEqual(result['escopo'], 'ensaio_local')

    def test_cotacao_cli_vincula_limites_ao_payload(self):
        budget = {'entrada': 20, 'tarifa_entrada': 1000000, 'tarifa_saida': 2000000, 'teto': 36}
        quote = prepare('openai-api', 'modelo-fixture', 8, budget=budget)['orcamento']
        self.assertEqual(quote['estimativa_maxima_microusd'], 36)
        self.assertEqual(quote['tokens_total_limite'], 28)
        self.assertFalse(quote['faturamento_garantido'])
        with self.assertRaises(CoreError):
            prepare('openai-api', 'modelo-fixture', 9, budget=budget)

    def test_orcamento_excedido_bloqueia_http_antes_do_envio(self):
        plan = http_plan('openai-api', 'modelo-fixture', 8)
        budget = {'entrada': 20, 'tarifa_entrada': 1000000, 'tarifa_saida': 2000000, 'teto': 35}
        with server({}) as (port, received):
            with self.assertRaisesRegex(CoreError, 'orçamento'):
                wire(http.client.HTTPConnection('127.0.0.1', port, timeout=2), plan, budget=budget)
            self.assertEqual(received, [])

    def test_orcamento_recusa_uso_real_acima_da_entrada_declarada(self):
        plan = http_plan('openai-api', 'modelo-fixture', 8)
        budget = {'entrada': 20, 'tarifa_entrada': 1000000, 'tarifa_saida': 2000000, 'teto': 36}
        payload = {'choices': [{'message': {'content': 'OK'}, 'finish_reason': 'stop'}],
                   'usage': {'prompt_tokens': 20, 'completion_tokens': 2, 'total_tokens': 22}}
        result = inspect_response(plan, payload, budget=budget)
        self.assertEqual(result['custo_estimado_microusd'], 24)
        self.assertIsNone(result['custo_microusd'])
        payload['usage'] = {'prompt_tokens': 21, 'completion_tokens': 1, 'total_tokens': 22}
        with self.assertRaisesRegex(CoreError, 'entrada'):
            inspect_response(plan, payload, budget=budget)

    def test_transporte_nao_aceita_destino_externo_nem_prompt_alterado(self):
        plan = http_plan('openai-api', 'modelo-fixture', 8)
        with self.assertRaisesRegex(CoreError, 'loopback'):
            wire(http.client.HTTPConnection('192.0.2.1', timeout=2), plan)
        with server({}) as (port, received):
            plan['json']['messages'][0]['content'] = 'entrada não aprovada'
            with self.assertRaisesRegex(CoreError, 'plano sintético'):
                wire(http.client.HTTPConnection('127.0.0.1', port, timeout=2), plan)
            self.assertEqual(received, [])

    def test_planos_cli_nao_autorizam_execucao(self):
        for name in ('hermes', 'codex', 'claude-code'):
            with self.subTest(name=name):
                plan = prepare(name, None)
                self.assertFalse(plan['execucao_habilitada'])
                self.assertIsNone(plan['custo_microusd'])
                self.assertEqual(plan['entrada_sintetica'], PUBLIC_PROMPT)

    def test_openai_wire_e_consumo_do_provedor(self):
        payload = {'choices': [{'message': {'content': 'OK'}, 'finish_reason': 'stop'}],
                   'usage': {'prompt_tokens': 11, 'completion_tokens': 1, 'total_tokens': 12}}
        plan = http_plan('openai-api', 'modelo-fixture', 16)
        with server(payload) as (port, received):
            response = wire(http.client.HTTPConnection('127.0.0.1', port, timeout=2), plan)
        self.assertEqual(received, [('/v1/chat/completions', plan['json'])])
        self.assertEqual(inspect_response(plan, response)['tokens_total'], 12)
        self.assertNotIn('tools', plan['json'])

    def test_ollama_wire_e_rejeicao_de_tool_calls(self):
        plan = http_plan('modelo-local', 'fixture:1b', 8)
        response = {'done': True, 'done_reason': 'stop', 'message': {'content': 'OK'}, 'prompt_eval_count': 10, 'eval_count': 1}
        with server(response) as (port, received):
            data = wire(http.client.HTTPConnection('127.0.0.1', port, timeout=2), plan)
        self.assertEqual(received[0][0], '/api/chat')
        self.assertEqual(inspect_response(plan, data)['texto'], 'OK')
        response['message']['tool_calls'] = [{'fixture': True}]
        with self.assertRaises(CoreError):
            inspect_response(plan, response)

    def test_erro_http_e_orcamento_fechado(self):
        plan = http_plan('openai-api', 'modelo-fixture', 8)
        for status in (302, 429, 500):
            with server({'erro': 'não retornar detalhes do servidor'}, status) as (port, received):
                with self.assertRaisesRegex(CoreError, f'HTTP {status}'):
                    wire(http.client.HTTPConnection('127.0.0.1', port, timeout=2), plan)
            self.assertEqual(len(received), 1)
        with self.assertRaises(CoreError):
            costs(2048, 32, 10**6, 10**6, 100)
        self.assertEqual(costs(10, 10, 10**6, 2 * 10**6, 30), 30)
