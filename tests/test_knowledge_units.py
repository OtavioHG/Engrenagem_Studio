"""Testes unitários de segmentação, análise e política textual."""
import json
import unittest

from engrenagem.core.config import CoreError
from engrenagem.engines.context import read_cursor, token_upper_bound
from engrenagem.engines.context_files import PATH_LIMIT, analyze, chunks, denied, subtree
from engrenagem.engines.text_policy import checked, match_text, terms


class TextPolicyTests(unittest.TestCase):
    def test_consulta_literal_normaliza_acentos_e_nao_preserva_operadores(self):
        self.assertEqual(match_text(terms('"Índice" (útil*) índice')), '"indice" AND "util"')

    def test_rejeita_controle_e_credencial(self):
        for text in ('normal\x00truncado', 'api-key: "fixture-nao-real"'):
            with self.subTest(text=text), self.assertRaises(CoreError):
                checked(text, 100, 'texto')

    def test_nao_permite_navegacao_fora_da_subarvore(self):
        for path in ('../src', '/src', 'src/./nested', 'src//nested', '.git/config'):
            with self.subTest(path=path), self.assertRaises(CoreError):
                subtree(path)
        self.assertEqual(subtree('src/lib/'), 'src/lib/')
        self.assertTrue(denied('credenciais.dev.json'))

    def test_trechos_multibyte_limitados_sem_perder_caracteres(self):
        sample = '𐐨' * 900
        blocks = list(chunks(sample))
        self.assertTrue(all(token_upper_bound(text) <= 1024 for _, text in blocks))
        self.assertTrue(all(line == 1 for line, _ in blocks))
        self.assertEqual(''.join(text for _, text in blocks), sample)

    def test_trecho_nao_corta_palavra_curta_na_fronteira(self):
        sample = 'a ' * 238 + 'engrenagem ' + 'b ' * 500
        self.assertTrue(any('engrenagem' in text for _, text in chunks(sample)))

    def test_cursor_aceita_caminho_maximo_com_aspas_e_unicode(self):
        path = '"a' * 2047 + 'é'
        cursor = json.dumps([3, 'identificador', '', path], ensure_ascii=False)
        self.assertEqual(len(path.encode()), PATH_LIMIT)
        self.assertEqual(read_cursor(cursor, 'identificador', '', 3), path)
        with self.assertRaises(CoreError):
            read_cursor(json.dumps([3, 'identificador', '', path + 'x']), 'identificador', '', 3)

    def test_ast_nao_executa_e_recusa_codigo_incompleto(self):
        self.assertEqual(analyze('invalido.py', 'def incompleto('), ([], []))
        symbols, deps = analyze('valido.py', 'import math\nraise RuntimeError()\nasync def operar():\n    pass\n')
        self.assertEqual(deps, ['math'])
        self.assertEqual(symbols[0], {'nome': 'operar', 'tipo': 'funcao', 'linha': 3})
