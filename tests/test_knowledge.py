"""Contratos da memória através de processos e SQLite reais."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import subprocess
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="engrenagem-knowledge-")
        self.addCleanup(area.cleanup)
        self.area = Path(area.name)
        self.cli_ok("init")
        self.cli_ok("migrar-conhecimento")
        self.project = self.new_project("projeto")

    def new_project(self, name):
        folder = self.area / name
        folder.mkdir()
        return self.cli_ok("projetos", "adicionar", name, folder)["id"]

    def cli(self, *args, text=None):
        return subprocess.run([sys.executable, "-B", "-m", "engrenagem", "--workspace", str(self.area),
                               *map(str, args)], cwd=ROOT, input=text, capture_output=True, encoding="utf-8", timeout=15)

    def cli_ok(self, *args, text=None):
        result = self.cli(*args, text=text)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)


class MemoryTests(WorkspaceCase):
    def note(self, *options, title="Decisão", body="índice leve"):
        return self.cli_ok("memoria", self.project, "registrar", "decisao", title, "ADR-42", *options, text=body)

    def test_memoria_versionada_por_agente_tarefa_e_projeto(self):
        first = self.note("--agente", "hermes", "--tarefa", "T-01", "--estado", "confirmado", "--confianca", "80")
        second = self.note("--id", first["id"], "--esperada", 1, "--agente", "hermes", "--tarefa", "T-01", body="índice incremental")
        self.assertEqual(second["versao"], 2)
        self.assertEqual([r["texto"] for r in self.cli_ok("memoria", self.project, "historico", first["id"])],
                         ["índice leve", "índice incremental"])
        matches = self.cli_ok("memoria", self.project, "buscar", "incremental", "--agente", "hermes", "--tarefa", "T-01")
        self.assertEqual([r["id"] for r in matches["resultados"]], [first["id"]])
        self.assertEqual(self.cli_ok("memoria", self.new_project("outro"), "buscar", "incremental")["resultados"], [])
        self.assertEqual(self.cli_ok("memoria", self.project, "buscar", "incremental", "--tarefa", "T-02")["resultados"], [])
        self.assertEqual(first["fonte"], "ADR-42")
        self.assertEqual(first["confianca"], 80)

    def test_markdown_exporta_e_importa_com_proveniencia_sem_elevar_confianca(self):
        record = self.note("--estado", "confirmado", "--confianca", 90, body="Veja [[Outra nota]].\n\n```\nexemplo\n```\n")
        exported = self.cli_ok("memoria", self.project, "exportar", record["id"])["markdown"]
        self.assertIn("[[Outra nota]]", exported)
        imported = self.cli_ok("memoria", self.project, "importar", "transferencia.md", text=exported)
        self.assertNotEqual(imported["id"], record["id"])
        self.assertEqual(imported["texto"], record["texto"])
        self.assertEqual(imported["estado"], "hipotese")
        self.assertIsNone(imported["confianca"])
        self.assertEqual(imported["fonte"], "ADR-42")
        self.assertEqual(imported["arquivo_origem"], "transferencia.md")
        self.assertEqual(len(imported["hash_origem"]), 64)

    def test_memoria_rejeita_segredo_e_edicao_desatualizada(self):
        record = self.note()
        rejected = self.cli("memoria", self.project, "registrar", "erro", "Falha", "origem",
                            text='password = "not-a-real-credential"')
        self.assertEqual(rejected.returncode, 2, rejected.stderr)
        self.note("--id", record["id"], "--esperada", 1)
        stale = self.cli("memoria", self.project, "registrar", "decisao", "Obsoleta", "origem", "--id", record["id"], "--esperada", 1, text="texto")
        self.assertEqual(stale.returncode, 2, stale.stderr)
        self.assertEqual(len(self.cli_ok("memoria", self.project, "historico", record["id"])), 2)

    def test_duas_edicoes_concorrentes_aceitam_uma(self):
        record = self.note()
        args = ("memoria", self.project, "registrar", "tarefa", "Revisão", "teste", "--id", record["id"], "--esperada", 1)
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda text: self.cli(*args, text=text), ("resultado A", "resultado B")))
        self.assertEqual(sorted(r.returncode for r in results), [0, 2])
        self.assertEqual([r["versao"] for r in self.cli_ok("memoria", self.project, "historico", record["id"])], [1, 2])

    def test_busca_fts_normaliza_texto_indexado_sem_alterar_exibicao(self):
        record = self.note(title="Straße", body="Ligatura ﬂuxo")
        for search in ("Straße", "strasse", "fluxo"):
            with self.subTest(search=search):
                result = self.cli_ok("memoria", self.project, "buscar", search)["resultados"]
                self.assertEqual(result, [record])

    def test_markdown_nos_limites_de_serializacao_reimporta(self):
        title, source, text = '<' * 240, '>' * 512, 'a' * 32768
        original = self.cli_ok("memoria", self.project, "registrar", "teste", title, source, text=text)
        markdown = self.cli_ok("memoria", self.project, "exportar", original["id"])["markdown"]
        restored = self.cli_ok("memoria", self.project, "importar", "grande.md", text=markdown)
        for name in ('titulo', 'fonte', 'texto'):
            self.assertEqual(restored[name], original[name])


class MigrationTests(WorkspaceCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="engrenagem-migration-")
        self.addCleanup(area.cleanup)
        self.area = Path(area.name)
        self.path = self.cli_ok("init")["caminho"]
        self.project = self.new_project("projeto")

    def test_migracao_aditiva_concorrente_e_idempotente(self):
        baseline = self.cli_ok("projetos", "listar")
        with ThreadPoolExecutor(max_workers=3) as workers:
            results = list(workers.map(lambda _: self.cli_ok("migrar-conhecimento"), range(6)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(self.cli_ok("diagnostico")["banco"]["esquema"], 1)
        self.assertEqual(self.cli_ok("projetos", "listar"), baseline)
        self.assertEqual([e["tipo"] for e in self.cli_ok("eventos", "listar")], ["projeto.criado", "conhecimento.migrado"])

    def test_rollback_de_migracao_preserva_core_e_retomada_funciona(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE contexto_indice (fixture TEXT)")
        refused = self.cli("migrar-conhecimento")
        self.assertEqual(refused.returncode, 2)
        with closing(sqlite3.connect(self.path)) as db:
            names = {row[0] for row in db.execute("SELECT name FROM sqlite_schema")}
            self.assertTrue({"conhecimento_schema", "memorias"}.isdisjoint(names))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            db.execute("ALTER TABLE contexto_indice RENAME TO conflito_fixture")
        self.assertEqual(self.cli_ok("migrar-conhecimento")["versao"], 1)
        self.assertEqual(self.cli_ok("projetos", "listar")[0]["id"], self.project)

    def test_fallback_textual_em_ambos_os_motores(self):
        self.assertEqual(self.cli_ok("migrar-conhecimento", "--sem-fts")["busca"], "textual")
        self.assertEqual(self.cli_ok("migrar-conhecimento")["busca"], "textual")
        self.cli_ok("memoria", self.project, "registrar", "erro", "Ocorrência", "fixture", text="Falha de conexão")
        matches = self.cli_ok("memoria", self.project, "buscar", "OCORRENCIA conexao")
        self.assertEqual(len(matches["resultados"]), 1)
        (self.area / "projeto/README.md").write_text("# Conexão estabilizada", encoding="utf-8")
        self.cli_ok("contexto", self.project, "indexar")
        context = self.cli_ok("contexto", self.project, "buscar", "CONEXAO")
        self.assertEqual(context["busca"], "textual")
        self.assertEqual(len(context["trechos"]), 1)

    def test_backup_restaurado_recupera_memoria_contexto_e_eventos(self):
        self.cli_ok("migrar-conhecimento")
        note = self.cli_ok("memoria", self.project, "registrar", "evidencia", "Aceite", "fixture", text="registro persistente")
        (self.area / "projeto/notas.md").write_text("# Controle de torque", encoding="utf-8")
        index = self.cli_ok("contexto", self.project, "indexar")
        events = self.cli_ok("eventos", "listar")
        restored = self.area / "restauracao"
        (restored / "data").mkdir(parents=True)
        restored_db = restored / "data/studio.sqlite3"
        with (closing(sqlite3.connect(Path(self.path).as_uri() + "?mode=ro", uri=True)) as src,
              closing(sqlite3.connect(restored_db)) as dst):
            src.backup(dst)
            self.assertEqual(dst.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(dst.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.area = restored
        self.assertEqual(self.cli_ok("memoria", self.project, "historico", note["id"]), [note])
        match = self.cli_ok("contexto", self.project, "buscar", "torque")
        self.assertEqual(match["geracao"], index["geracao"])
        self.assertEqual(match["trechos"][0]["caminho"], "notas.md")
        self.assertEqual(self.cli_ok("eventos", "listar"), events)
