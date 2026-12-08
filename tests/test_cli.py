"""Exercita a CLI real em processos separados e áreas descartáveis."""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="engrenagem-test-")
        self.addCleanup(scratch.cleanup)
        self.workspace = Path(scratch.name)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "engrenagem", "--workspace", str(self.workspace), *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=10,
        )

    def ok(self, *args):
        result = self.cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def config(self, content):
        config = self.workspace / "config" / "studio.toml"
        config.parent.mkdir(exist_ok=True)
        config.write_text(content, encoding="utf-8")

    def test_diagnostico_nao_cria_banco(self):
        report = self.ok("diagnostico")
        self.assertEqual(report["banco"]["estado"], "nao_inicializado")
        self.assertTrue(report["ambiente"]["python"])
        self.assertTrue(report["ambiente"]["sqlite"])
        self.assertFalse((self.workspace / "data").exists())

    def test_configuracao_invalida_nao_cria_banco(self):
        self.config('[studio]\nbanco = "../fora.sqlite3"\n')
        result = self.cli("diagnostico")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("caminho", result.stderr)
        self.assertFalse((self.workspace / "data").exists())

    def test_configuracao_personaliza_banco(self):
        self.config('[studio]\nbanco = "data/outro.sqlite3"\n')
        report = self.ok("diagnostico")
        self.assertEqual(report["banco"]["caminho"], str(self.workspace / "data/outro.sqlite3"))

    def test_inicializacao_idempotente_e_diagnostico(self):
        self.assertEqual(self.ok("init")["esquema"], 1)
        self.assertEqual(self.ok("init")["estado"], "pronto")
        status = self.ok("diagnostico")["banco"]
        self.assertEqual((status["estado"], status["esquema"]), ("pronto", 1))
        with closing(sqlite3.connect(status["caminho"])) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_init_com_umask_sem_permissoes(self):
        from engrenagem.core.config import Settings
        from engrenagem.core.storage import Storage

        store = Storage(Settings.load(self.workspace))
        previous = os.umask(0o777)
        try:
            status = store.init()
        finally:
            os.umask(previous)
        self.assertEqual(status['estado'], 'pronto')
        self.assertEqual(store.settings.database.stat().st_mode & 0o777, 0o600)

    def test_init_recusa_banco_estranho_sem_modificar(self):
        path = self.workspace / "data/studio.sqlite3"
        path.parent.mkdir()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE externo (id INTEGER)")
        before = path.read_bytes()
        result = self.cli("init")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("não pertence", result.stderr)
        self.assertEqual(path.read_bytes(), before)

    def test_init_recusa_banco_vazio_preexistente(self):
        path = self.workspace / "data/studio.sqlite3"
        path.parent.mkdir()
        with closing(sqlite3.connect(path)) as db:
            db.execute("VACUUM")
        before = path.read_bytes()
        result = self.cli("init")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("não pertence", result.stderr)
        self.assertEqual(path.read_bytes(), before)

    def test_init_de_banco_proprio_nao_solicita_bloqueio_de_escrita(self):
        self.config("[studio]\nespera_banco_ms = 30\n")
        path = self.ok("init")["caminho"]
        with closing(sqlite3.connect(path)) as db:
            db.execute("BEGIN IMMEDIATE")
            self.assertEqual(self.ok("init")["estado"], "pronto")

    def test_init_e_diagnostico_recusam_esquema_incompleto(self):
        path = Path(self.ok("init")["caminho"])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE eventos")
        before = path.read_bytes()
        for command in ("init", "diagnostico"):
            with self.subTest(command=command):
                result = self.cli(command)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("esquema", result.stderr)
                self.assertIn("eventos", result.stderr)
        self.assertEqual(path.read_bytes(), before)

    def test_init_concorrente_publica_um_banco_integro(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(self.cli, ("init",) * 8))
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        status = self.ok("diagnostico")["banco"]
        path = Path(status["caminho"])
        self.assertEqual(list(path.parent.iterdir()), [path])
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_diagnostico_recusa_tabela_sem_a_chave_definida_no_esquema(self):
        path = self.ok("init")["caminho"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE eventos")
            db.execute("CREATE TABLE eventos (sequencia INTEGER, tipo TEXT NOT NULL, "
                       "entidade_id TEXT NOT NULL, registrado_em TEXT NOT NULL, dados TEXT NOT NULL)")
        result = self.cli("diagnostico")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("eventos", result.stderr)

    def test_init_preserva_arquivo_auxiliar_orfao(self):
        sidecar = self.workspace / "data/studio.sqlite3-journal"
        sidecar.parent.mkdir()
        sidecar.write_bytes(b"fixture de arquivo auxiliar orfao")
        result = self.cli("init")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("auxiliar", result.stderr)
        self.assertEqual(sidecar.read_bytes(), b"fixture de arquivo auxiliar orfao")
        self.assertFalse((sidecar.parent / "studio.sqlite3").exists())

    def test_recusa_diretorio_data_simbolico(self):
        with tempfile.TemporaryDirectory() as sibling:
            (self.workspace / "data").symlink_to(sibling, target_is_directory=True)
            result = self.cli("init")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("simbólicos", result.stderr)
            self.assertEqual(list(Path(sibling).iterdir()), [])

    def test_recusa_esquema_mais_novo(self):
        path = self.ok("init")["caminho"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA user_version = 2")
        result = self.cli("diagnostico")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("esquema", result.stderr)

    def test_projeto_persiste_e_pode_ser_arquivado(self):
        self.ok("init")
        created = self.ok("projetos", "adicionar", "Demonstração", str(self.workspace))
        self.assertEqual(created["estado"], "ativo")
        self.assertEqual(self.ok("projetos", "listar"), [created])
        archived = self.ok("projetos", "arquivar", created["id"])
        self.assertEqual(archived["estado"], "arquivado")
        self.assertEqual(self.ok("projetos", "listar"), [archived])

    def test_eventos_persistentes_e_cursor(self):
        self.ok("init")
        created = self.ok("projetos", "adicionar", "Demo", str(self.workspace))
        self.ok("projetos", "arquivar", created["id"])
        first, = self.ok("eventos", "listar", "--limite", "1")
        following, = self.ok("eventos", "listar", "--apos", str(first["sequencia"]))
        self.assertEqual(first["tipo"], "projeto.criado")
        self.assertEqual(following["tipo"], "projeto.arquivado")
        self.assertEqual(following["entidade_id"], created["id"])
        self.assertNotIn("caminho", first["dados"])

    def test_duplicata_nao_gera_evento_extra(self):
        self.ok("init")
        self.ok("projetos", "adicionar", "Demo", str(self.workspace))
        result = self.cli("projetos", "adicionar", "Duplicado", str(self.workspace) + "/.")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("já cadastrado", result.stderr)
        self.assertEqual(len(self.ok("eventos", "listar")), 1)

    def test_falha_na_gravacao_de_evento_reverte_projeto(self):
        path = self.ok("init")["caminho"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TRIGGER falha BEFORE INSERT ON eventos "
                       "BEGIN SELECT RAISE(ABORT, 'falha simulada'); END")
        result = self.cli("projetos", "adicionar", "Demo", str(self.workspace))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.ok("projetos", "listar"), [])

    def test_falha_na_gravacao_de_evento_reverte_arquivamento_e_modulo(self):
        path = self.ok("init")["caminho"]
        project = self.ok("projetos", "adicionar", "Demo", str(self.workspace))
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TRIGGER falha BEFORE INSERT ON eventos "
                       "BEGIN SELECT RAISE(ABORT, 'falha simulada'); END")
        self.assertEqual(self.cli("projetos", "arquivar", project["id"]).returncode, 2)
        self.assertEqual(self.cli("modulos", "registrar", "local", "1.0.0").returncode, 2)
        self.assertEqual(self.ok("projetos", "listar"), [project])
        self.assertEqual(self.ok("modulos", "listar"), [])
        self.assertEqual(len(self.ok("eventos", "listar")), 1)

    def test_limites_da_consulta_de_eventos(self):
        self.ok("init")
        for flag, value in (("--limite", "0"), ("--limite", "201"),
                            ("--apos", "-1"), ("--apos", "9223372036854775808")):
            with self.subTest(flag=flag, value=value):
                result = self.cli("eventos", "listar", flag, value)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("limite" if flag == "--limite" else "cursor", result.stderr)

    def test_recusa_link_simbolico_em_arquivo_auxiliar(self):
        path = Path(self.ok("init")["caminho"])
        target = self.workspace / "fixture.txt"
        target.write_bytes(b"inalterado")
        path.with_name(path.name + "-journal").symlink_to(target)
        result = self.cli("diagnostico")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("simbólicos", result.stderr)
        self.assertEqual(target.read_bytes(), b"inalterado")

    def test_registro_modular_persistente_sem_carregar_codigo(self):
        self.ok("init")
        added = self.ok("modulos", "registrar", "contexto-local", "1.2.0", "contexto.leitura")
        self.assertEqual(added["modo"], "somente_metadados")
        self.assertEqual(self.ok("modulos", "listar"), [added])
        event, = self.ok("eventos", "listar")
        self.assertEqual((event["tipo"], event["entidade_id"]), ("modulo.registrado", "contexto-local"))

    def test_modulo_recusa_capacidade_malformada(self):
        self.ok("init")
        result = self.cli("modulos", "registrar", "contexto-local", "1.2.0", "../privado")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("capacidade", result.stderr)
        self.assertEqual(self.ok("modulos", "listar"), [])

    def test_log_de_mutacao_nao_inclui_dados_do_projeto(self):
        self.ok("init")
        result = self.cli("projetos", "adicionar", "NomeLocalPrivado", str(self.workspace))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("projeto.criado", result.stderr)
        self.assertNotIn("NomeLocalPrivado", result.stderr)
        self.assertNotIn(str(self.workspace), result.stderr)
        self.assertEqual(json.loads(result.stdout)["nome"], "NomeLocalPrivado")
