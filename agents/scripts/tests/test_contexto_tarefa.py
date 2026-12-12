"""Testes do quadro de contexto da tarefa, em diretório temporário."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
import unittest.mock

SCRIPT = Path(__file__).resolve().parents[1] / "contexto-tarefa.py"
SPEC = importlib.util.spec_from_file_location("contexto_tarefa", SCRIPT)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class ContextoTarefaTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)

    def run_cli(self, *args):
        M.main(["--raiz", str(self.raiz), *args])

    def test_novo_cria_quadro_e_gitignore(self):
        self.run_cli("novo", "t1")
        texto = (self.raiz / ".contexto" / "t1.md").read_text(encoding="utf-8")
        for s in M.SECOES:
            self.assertIn(f"## {s}", texto)
        self.assertIn(".contexto/", (self.raiz / ".gitignore").read_text())

    def test_gitignore_sem_duplicar(self):
        (self.raiz / ".gitignore").write_text("x", encoding="utf-8")
        self.run_cli("novo", "a")
        self.run_cli("novo", "b")
        linhas = (self.raiz / ".gitignore").read_text().splitlines()
        self.assertEqual(linhas, ["x", ".contexto/"])

    def test_anotar_na_secao_certa(self):
        self.run_cli("novo", "t1")
        self.run_cli("anotar", "t1", "decis", "usar X porque Y", "--autor", "ag")
        self.run_cli("anotar", "t1", "Decisões", "segunda", "--autor", "ag")
        linhas = (self.raiz / ".contexto" / "t1.md").read_text().splitlines()
        i = linhas.index("## Decisões")
        self.assertIn("usar X porque Y", linhas[i + 1])
        self.assertIn("segunda", linhas[i + 2])
        self.assertTrue(linhas[i + 1].startswith("- ["))
        self.assertIn("## Arquivos", linhas)

    def test_recusa_segredo(self):
        self.run_cli("novo", "t1")
        for ruim in ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a" * 30, "-----BEGIN RSA PRIVATE KEY-----"):
            with self.assertRaises(SystemExit):
                self.run_cli("anotar", "t1", "Estado", ruim)

    def test_secao_e_id_invalidos(self):
        self.run_cli("novo", "t1")
        with self.assertRaises(SystemExit):
            self.run_cli("anotar", "t1", "inexistente", "x")
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "../fora")

    def test_novo_recusa_diretorio_contexto_link_simbolico(self):
        externo = self.raiz.parent / (self.raiz.name + "-externo")
        externo.mkdir()
        self.addCleanup(lambda: __import__("shutil").rmtree(externo, ignore_errors=True))
        (self.raiz / ".contexto").symlink_to(externo, target_is_directory=True)
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "t1")
        self.assertEqual(list(externo.iterdir()), [])

    def test_ler_recusa_fifo_sem_bloquear(self):
        import os, subprocess, sys
        contexto = self.raiz / ".contexto"
        contexto.mkdir()
        os.mkfifo(contexto / "fila.md")
        result = subprocess.run([sys.executable, str(SCRIPT), "--raiz", str(self.raiz), "ler", "fila"],
                                capture_output=True, text=True, timeout=2)
        self.assertNotEqual(result.returncode, 0)

    def test_encerrar_apaga(self):
        self.run_cli("novo", "t1")
        self.run_cli("encerrar", "t1", "--resultado", "aceito")
        self.assertFalse((self.raiz / ".contexto" / "t1.md").exists())
        with self.assertRaises(SystemExit):
            self.run_cli("ler", "t1")

    def test_encerrar_separa_handoff_de_decisao_duravel(self):
        """M1 da v1.16.0: handoff é de uso único; decisão com motivo e armadilha vão para página durável ou ADR."""
        import contextlib
        import io
        self.run_cli("novo", "t1")
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro), contextlib.redirect_stdout(io.StringIO()):
            self.run_cli("encerrar", "t1", "--resultado", "aceito")
        mensagem = erro.getvalue()
        self.assertIn("handoff", mensagem)
        self.assertIn("próximo passo", mensagem)
        self.assertIn("decisions/", mensagem)
        self.assertIn("gotchas/", mensagem)
        self.assertIn("ADR", mensagem)
        self.assertNotIn("só com decisões duráveis", mensagem)

    def test_fontes_nao_mandam_decisao_duravel_so_para_handoff(self):
        raiz = Path(__file__).resolve().parents[3]
        fontes = {
            "agents/rules.md": raiz / "agents/rules.md",
            "agents/AGENTS.md": raiz / "agents/AGENTS.md",
            "skill contexto-tarefa": raiz / "agents/skills/contexto-tarefa/SKILL.md",
            "contexto-tarefa.py": raiz / "agents/scripts/contexto-tarefa.py",
        }
        for nome, caminho in fontes.items():
            texto = caminho.read_text(encoding="utf-8")
            with self.subTest(nome):
                self.assertNotIn("handoff do ai-memory com as decisões duráveis", texto)
                self.assertNotIn("handoff/nota no ai-memory só com decisões duráveis", texto)
                self.assertNotIn("ao encerrar, vira handoff do ai-memory", texto)
                self.assertTrue("decisions/" in texto or "página durável" in texto, nome)

    def test_encerrar_registrar_grava_entrega_com_id_da_tarefa(self):
        import json, subprocess, sys
        db = self.raiz / "uso.sqlite3"
        monitor = Path(__file__).resolve().parents[1] / "monitor-tokens.py"
        self.run_cli("novo", "T-9")
        self.run_cli("encerrar", "T-9", "--registrar", "--cliente", "claude", "--sessao", "sess1",
                     "--resultado", "aceito", "--rodadas-revisao", "1", "--db", str(db), "--monitor", str(monitor))
        self.assertFalse((self.raiz / ".contexto" / "T-9.md").exists())
        saida = subprocess.run([sys.executable, str(monitor), "--db", str(db), "--somente-relatorio", "--json"],
                               capture_output=True, text=True, check=True).stdout
        rel = json.loads(saida)
        self.assertEqual(rel["fluxo"]["amostras_rodadas_revisao"], 1)
        self.assertEqual(rel["qualidade"]["resultados"]["aceito"], 1)

    def test_encerrar_registrar_sem_sessao_nao_falha(self):
        import os
        self.run_cli("novo", "T-8")
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            for var in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
                os.environ.pop(var, None)
            self.run_cli("encerrar", "T-8", "--registrar", "--resultado", "aceito")
        self.assertFalse((self.raiz / ".contexto" / "T-8.md").exists())

    def test_novo_grava_task_id_e_fase(self):
        self.run_cli("novo", "t1", "--task-id", "T-12", "--fase", "implementacao")
        texto = (self.raiz / ".contexto" / "t1.md").read_text(encoding="utf-8")
        self.assertIn("<!-- task-id: T-12 -->", texto)
        self.assertIn("<!-- fase: implementacao -->", texto)

    def test_novo_sem_task_id_e_fase_avisa_sem_quebrar(self):
        import contextlib, io
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            self.run_cli("novo", "t1")
        self.assertIn("--task-id e --fase", erro.getvalue())
        self.assertTrue((self.raiz / ".contexto" / "t1.md").exists())

    def test_novo_com_ambos_nao_avisa(self):
        import contextlib, io
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            self.run_cli("novo", "t1", "--task-id", "T-1", "--fase", "revisao")
        self.assertNotIn("aviso", erro.getvalue())

    def test_novo_rejeita_fase_e_task_id_invalidos(self):
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.run_cli("novo", "t1", "--fase", "inexistente")
            with self.assertRaises(SystemExit):
                self.run_cli("novo", "t1", "--task-id", "../x")

    def test_encerrar_sem_resultado_falha_com_instrucao_e_preserva_quadro(self):
        import contextlib, io
        self.run_cli("novo", "t1")
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            with self.assertRaises(SystemExit):
                self.run_cli("encerrar", "t1")
        self.assertIn("--resultado aceito", erro.getvalue())
        self.assertTrue((self.raiz / ".contexto" / "t1.md").exists())

    def test_registrar_usa_task_id_e_fase_gravados(self):
        import json, subprocess, sys
        db = self.raiz / "uso.sqlite3"
        monitor = Path(__file__).resolve().parents[1] / "monitor-tokens.py"
        self.run_cli("novo", "quadro-x", "--task-id", "T-77", "--fase", "revisao")
        self.run_cli("encerrar", "quadro-x", "--registrar", "--cliente", "claude", "--sessao", "s2",
                     "--resultado", "aceito", "--db", str(db), "--monitor", str(monitor))
        import sqlite3
        linhas = sqlite3.connect(db).execute("SELECT task_id, phase FROM flow_events").fetchall()
        self.assertEqual(linhas, [("T-77", "revisao")])

    def test_novo_grava_orcamento_e_inicio(self):
        self.run_cli("novo", "o1", "--task-id", "T-1", "--fase", "implementacao",
                     "--orcamento-respostas", "80", "--orcamento-contexto", "100000")
        texto = (self.raiz / ".contexto" / "o1.md").read_text(encoding="utf-8")
        self.assertIn("<!-- orcamento-respostas: 80 -->", texto)
        self.assertIn("<!-- orcamento-contexto: 100000 -->", texto)
        self.assertRegex(texto, r"<!-- inicio: \d{4}-\d\d-\d\dT")

    def test_orcamento_invalido_recusado(self):
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "o2", "--orcamento-respostas", "0")

    def test_overhead_exige_categoria_e_categoria_exige_overhead(self):
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "o3", "--fase", "overhead")
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "o4", "--fase", "revisao", "--categoria", "gates")
        with self.assertRaises(SystemExit):
            self.run_cli("novo", "o5", "--fase", "overhead", "--categoria", "inventada")

    def test_encerrar_imprime_fim_e_registra_overhead_com_duracao(self):
        import contextlib, io, json, subprocess, sys, sqlite3
        db = self.raiz / "uso.sqlite3"
        monitor = Path(__file__).resolve().parents[1] / "monitor-tokens.py"
        self.run_cli("novo", "ov", "--task-id", "v1.5.0", "--fase", "overhead", "--categoria", "gates")
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.run_cli("encerrar", "ov", "--registrar", "--cliente", "claude", "--sessao", "s9",
                         "--resultado", "aceito", "--db", str(db), "--monitor", str(monitor))
        self.assertRegex(saida.getvalue(), r"<!-- fim: \d{4}-")
        linha = sqlite3.connect(db).execute("SELECT task_id,phase,category,duration_seconds FROM flow_events").fetchall()
        self.assertEqual(linha[0][:3], ("v1.5.0", "overhead", "gates"))
        self.assertIsNotNone(linha[0][3])


if __name__ == "__main__":
    unittest.main()
