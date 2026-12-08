"""Regras do ensaio Codex; nenhuma chamada de rede externa."""
import json
import unittest


class CodexSmokeTests(unittest.TestCase):
    def test_payload_externo_fixo_sem_ferramentas_e_com_teto(self):
        from scripts.validar_codex_033 import PROMPT, upstream_payload
        body = upstream_payload()
        self.assertEqual(body['input'], PROMPT)
        self.assertEqual(body['model'], 'gpt-5.3-codex')
        self.assertEqual(body['max_output_tokens'], 128)
        self.assertEqual(body['tools'], [])
        self.assertEqual(body['tool_choice'], 'none')
        self.assertFalse(body['store'])

    def test_so_aceita_json_correto_e_eventos_sem_ferramenta(self):
        from scripts.validar_codex_033 import parse_output
        def stream(item):
            events = [{'type': 'thread.started'}, {'type': 'turn.started'},
                      {'type': 'item.completed', 'item': item},
                      {'type': 'turn.completed', 'usage': {'input_tokens': 99, 'output_tokens': 17}}]
            return '\n'.join(map(json.dumps, events)).encode()
        good = {'type':'agent_message','text':'{"mensagem":"OK","resultado":42}'}
        self.assertEqual(parse_output(stream(good))['resultado'], 42)
        for item in ({**good, 'text':'{"mensagem":"OK","resultado":41,"resultado":42}'},
                     {**good, 'type':'command_execution'}, {**good, 'text':'{"mensagem":"OK","resultado":41}'}):
            with self.assertRaises(ValueError):
                parse_output(stream(item))

    def test_limita_o_pedido_interno_ao_prompt_sintetico(self):
        from scripts.validar_codex_033 import MODEL, PROMPT, matches_prompt
        def request(text):
            return {'model': MODEL, 'input': [{'type': 'message', 'role': 'user',
                     'content': [{'type':'input_text','text':text}]}]}
        self.assertTrue(matches_prompt(request(PROMPT)))
        self.assertFalse(matches_prompt(request('outro texto')))

    def test_aceita_contexto_implicito_antes_do_ultimo_pedido_sintetico(self):
        from scripts.validar_codex_033 import MODEL, PROMPT, matches_prompt

        def user(text):
            return {'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}

        context = user('contexto sintético adicional da CLI, não encaminhado')
        self.assertTrue(matches_prompt({'model': MODEL, 'input': [context, user(PROMPT)]}))
        self.assertFalse(matches_prompt({'model': MODEL, 'input': [user(PROMPT), context]}))

    def test_caminho_pago_recusado_antes_de_acessar_credencial(self):
        from unittest.mock import patch
        from engrenagem.core.config import CoreError
        from scripts import validar_codex_033

        with patch.object(validar_codex_033.os, 'environ', {}):
            with self.assertRaisesRegex(CoreError, 'caminho pago suspenso'):
                validar_codex_033.execute(True)

    def test_replay_idempotente_sem_nova_reserva(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.validar_codex_033 import init_lab, write_receipt, reconcile
        with TemporaryDirectory() as temp:
            area = Path(temp)
            storage = init_lab(area)
            doc = {'estado':'validado','resposta':{'mensagem':'OK','resultado':42},
                   'tokens_entrada':101,'tokens_saida':22,'codigo_saida':0,'http':200}
            write_receipt(area, doc)
            self.assertEqual(reconcile(area), doc)
            self.assertEqual(reconcile(area), doc)
            with storage.transaction() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM eventos WHERE tipo='conectores.resultado_codex'").fetchone()[0],1)
