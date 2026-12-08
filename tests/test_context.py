"""Indexação real de árvores sintéticas, sem leitura de projetos privados."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import sqlite3
import tempfile
from threading import Barrier
from unittest.mock import patch

from engrenagem.core.config import CoreError, Settings
from engrenagem.core.storage import Storage
from engrenagem.engines.context import Context, open_root

from test_knowledge import WorkspaceCase


class ContextTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.root = self.area / "projeto"
        (self.root / "src").mkdir()

    def ctx(self, *args):
        return self.cli_ok("contexto", self.project, *args)

    def test_indexa_incremental_mapeia_e_remove_arquivos(self):
        source = self.root / "src/app.py"
        source.write_text("import math\nfrom .util import somar\nclass Motor:\n    def giro(self):\n        return somar(3)\n")
        (self.root / "README.md").write_text("# Visão\n\nManual do motor.")
        start = self.ctx("indexar")
        self.assertEqual(start["atualizados"], 2)
        cached = self.ctx("indexar")
        self.assertEqual(cached["inalterados"], 2)
        self.assertEqual(cached["atualizados"], 0)
        mapped = self.ctx("mapa", "--pasta", "src")["arquivos"]
        self.assertEqual([f["caminho"] for f in mapped], ["src/app.py"])
        self.assertEqual(mapped[0]["dependencias"], [".util", "math"])
        self.assertIn("Motor.giro", [s["nome"] for s in mapped[0]["simbolos"]])
        source.unlink()
        self.assertEqual(self.ctx("indexar")["removidos"], 1)
        self.assertEqual(self.ctx("buscar", "somar")["trechos"], [])

    def test_busca_orcamento_hierarquia_e_isolamento(self):
        (self.root / "README.md").write_text("motor só na raiz")
        (self.root / "src/app.py").write_text("# motor visível nesta pasta\n", encoding="utf-8")
        self.ctx("indexar")
        result = self.ctx("buscar", "motor", "--pasta", "src", "--tokens", "20")
        self.assertEqual([row["caminho"] for row in result["trechos"]], ["src/app.py"])
        self.assertLessEqual(sum(len(row["texto"].encode()) for row in result["trechos"]), 20)
        self.assertLessEqual(result["uso_estimado"], 20)
        other = self.new_project("segundo")
        self.cli_ok("contexto", other, "indexar")
        self.assertEqual(self.cli_ok("contexto", other, "buscar", "motor")["trechos"], [])

    def test_recusa_paths_sensiveis_links_e_conteudo_identificavel(self):
        (self.root / ".env").write_text("token = valorsintetico")
        (self.root / "src/credentials.json").write_text('{"marcador": "inadmissivel"}')
        (self.root / "src/normal.py").write_text('# password = "fixture-sintetica"\n# inadmissivel')
        with tempfile.TemporaryDirectory() as outside:
            external = Path(outside) / "externo.md"
            external.write_text("inadmissivel por link")
            (self.root / "src/fora.md").symlink_to(external)
            (self.root / "fora").symlink_to(outside, target_is_directory=True)
            self.ctx("indexar")
        self.assertEqual(self.ctx("mapa")["arquivos"], [])
        self.assertEqual(self.ctx("buscar", "inadmissivel")["trechos"], [])
        self.assertEqual(self.cli("contexto", self.project, "mapa", "--pasta", "../fora").returncode, 2)

    def test_falha_de_limite_nao_publica_snapshot_parcial(self):
        target = self.root / "src/base.md"
        target.write_text("versao velha")
        self.ctx("indexar")
        target.write_text("versao nova")
        (self.root / "segundo.md").write_text("excedente")
        failed = self.cli("contexto", self.project, "indexar", "--max-arquivos", 1)
        self.assertEqual(failed.returncode, 2, failed.stderr)
        self.assertTrue(self.ctx("buscar", "velha")["trechos"])
        self.assertFalse(self.ctx("buscar", "nova")["trechos"])

    def test_recusa_registrar_pasta_sensivel_como_raiz_de_indice(self):
        private = self.root / "credentials"
        private.mkdir()
        (private / "notas.md").write_text("inadmissivel")
        project = self.cli_ok("projetos", "adicionar", "pasta sensível", private)["id"]
        failed = self.cli("contexto", project, "indexar")
        self.assertEqual(failed.returncode, 2, failed.stderr)
        self.assertEqual(self.cli_ok("contexto", project, "mapa")["arquivos"], [])

    def test_falha_de_evento_reverte_cache_e_indice_de_busca(self):
        target = self.root / "src/base.md"
        target.write_text("conteúdo anterior", encoding="utf-8")
        first = self.ctx("indexar")
        dbfile = self.area / "data/studio.sqlite3"
        with closing(sqlite3.connect(dbfile)) as db:
            db.execute("CREATE TRIGGER falha BEFORE INSERT ON eventos WHEN NEW.tipo = 'contexto.indexado' "
                       "BEGIN SELECT RAISE(ABORT, 'falha simulada'); END")
        target.write_text("conteúdo posterior", encoding="utf-8")
        self.assertEqual(self.cli("contexto", self.project, "indexar").returncode, 2)
        after = self.ctx("buscar", "anterior")
        self.assertEqual(after["geracao"], first["geracao"])
        self.assertTrue(after["trechos"])
        self.assertFalse(self.ctx("buscar", "posterior")["trechos"])

    def test_trecho_com_orcamento_curto_preserva_o_termo(self):
        path = self.root / "src/documento.md"
        path.write_text("texto introdutório " * 18 + "válvula hidráulica", encoding="utf-8")
        self.ctx("indexar")
        result = self.ctx("buscar", "valvula", "--tokens", 16)
        self.assertLessEqual(result["uso_estimado"], 16)
        self.assertIn("válvula", result["trechos"][0]["texto"])

    def test_projeto_arquivado_nao_aceita_reindexacao(self):
        target = self.root / "src/base.md"
        target.write_text("conteúdo anterior", encoding="utf-8")
        self.ctx("indexar")
        self.cli_ok("projetos", "arquivar", self.project)
        target.write_text("conteúdo posterior", encoding="utf-8")
        self.assertEqual(self.cli("contexto", self.project, "indexar").returncode, 2)
        self.assertTrue(self.ctx("buscar", "anterior")["trechos"])

    def test_indexacoes_concorrentes_publicam_uma_geracao(self):
        (self.root / "src/base.md").write_text("rotação sintética", encoding="utf-8")
        starts = Barrier(2)

        @contextmanager
        def synchronize(*args):
            with open_root(*args) as fd:
                starts.wait(timeout=5)
                yield fd

        engine = Context(Storage(Settings.load(self.area)), self.project)

        def index(_):
            try:
                return engine.index()["geracao"]
            except CoreError as exc:
                self.assertIn("outro processo", str(exc))
                return 0

        with patch("engrenagem.engines.context.open_root", synchronize), ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(index, range(2))), [0, 1])
        self.assertEqual(len(self.ctx("buscar", "rotacao")["trechos"]), 1)

    def test_cursor_exige_mesma_geracao_e_mesma_pasta(self):
        (self.root / "src/b.md").write_text("termo um")
        (self.root / "src/c.md").write_text("termo dois")
        self.ctx("indexar")
        first = self.ctx("mapa", "--pasta", "src", "--limite", 1)
        cursor = first["proximo"]
        self.assertEqual(self.ctx("mapa", "--pasta", "src", "--apos", cursor)["arquivos"][0]["caminho"], "src/c.md")
        self.assertEqual(self.cli("contexto", self.project, "mapa", "--apos", cursor).returncode, 2)
        (self.root / "src/a.md").write_text("termo novo")
        self.ctx("indexar")
        stale = self.cli("contexto", self.project, "mapa", "--pasta", "src", "--apos", cursor)
        self.assertEqual(stale.returncode, 2, stale.stderr)
        self.assertIn("geração", stale.stderr)

    def test_busca_fts_normaliza_arquivo_sem_alterar_exibicao(self):
        (self.root / "src/Rua.md").write_text("A Straße está aberta.", encoding="utf-8")
        self.ctx("indexar")
        rows = self.ctx("buscar", "strasse")["trechos"]
        self.assertEqual([r["texto"] for r in rows], ["A Straße está aberta."])

    def test_busca_fts_nao_muda_ordem_por_frequencias_de_outro_projeto(self):
        (self.root / "src/a.md").write_text("motor roda roda")
        (self.root / "src/b.md").write_text("roda motor motor")
        self.ctx("indexar")
        other = self.new_project("segundo")
        for number in range(20):
            (self.area / "segundo" / f"n{number}.md").write_text("roda roda roda roda")
        self.cli_ok("contexto", other, "indexar")
        first = self.ctx("buscar", "motor roda", "--limite", 1)["trechos"]
        for number in range(20):
            (self.area / "segundo" / f"n{number}.md").write_text("motor motor motor motor")
        self.cli_ok("contexto", other, "indexar")
        self.assertEqual(self.ctx("buscar", "motor roda", "--limite", 1)["trechos"], first)
