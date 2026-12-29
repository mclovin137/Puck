"""v1.14.0 fatia 5: cliente, modelo e esforço no trace; retenção de 90 dias por PastaSegura."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402

fluxo = base.carregar("fluxo_sessao", base.FLUXO)
trace = base.carregar("trace_sessao", base.SCRIPTS / "registrar-trace.py")
AGORA = dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc)


class CamposDaSessao(unittest.TestCase):
    def ns(self, **kw):
        return argparse.Namespace(**{"cliente": None, "modelo": None, "esforco": None, **kw})

    def test_ausente_fica_fora_e_presente_validado(self):
        self.assertEqual(fluxo.campos_da_sessao(self.ns()), {})
        self.assertEqual(fluxo.campos_da_sessao(self.ns(cliente="gemini", modelo="gemini-2.5-pro", esforco="medium")),
                         {"cliente": "gemini", "modelo": "gemini-2.5-pro", "esforco": "medium"})

    def test_valores_fora_da_lista_recusam(self):
        for kw in ({"cliente": "outro"}, {"modelo": "modelo com espaço"}, {"modelo": "foo"}, {"esforco": "turbo"}):
            with self.subTest(kw=kw), self.assertRaises(fluxo.ErroFluxo):
                fluxo.campos_da_sessao(self.ns(**kw))

    def test_concluir_valida_sessao_antes_de_abrir_estado(self):
        with self.assertRaises(fluxo.ErroFluxo):
            fluxo.concluir(argparse.Namespace(task="T-1", cliente="claude", modelo="foo", esforco="medium"))

    def test_evento_com_campos_passa_no_esquema(self):
        ev = trace.montar("T-001", "desenvolvimento", "implementar", "avancar", papel="severino",
                          cliente="claude", modelo="claude-sonnet-5-5", esforco="medium")
        trace.validar_evento(dict(ev, seq=1))

    def test_cli_recusa_cliente_desconhecido(self):
        r = subprocess.run([sys.executable, "-I", str(base.FLUXO), "avancar", "--task", "T-1", "--cliente", "outro"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


class Retencao(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.pasta = trace.pasta_traces(self.raiz, criar=True)

    def tearDown(self):
        self.pasta.fechar()
        self._tmp.cleanup()

    def gravar(self, task, eventos, ts):
        linhas = []
        for seq, evento in enumerate(eventos, 1):
            ev = dict(trace.montar(task, "desenvolvimento", "integrar", evento), seq=seq, ts=ts)
            linhas.append(json.dumps(ev, ensure_ascii=False, separators=(",", ":")))
        caminho = self.pasta.caminho / f"{task}.jsonl"
        caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        os.chmod(caminho, 0o600)
        return caminho

    def test_so_concluida_e_antiga_vence(self):
        antiga = (AGORA - dt.timedelta(days=91)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        recente = (AGORA - dt.timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        self.gravar("T-001", ["iniciar", "concluir"], antiga)
        self.gravar("T-002", ["iniciar", "concluir"], recente)
        self.gravar("T-003", ["iniciar"], antiga)  # aberta: nunca apaga
        (self.pasta.caminho / "T-004.jsonl").write_text("quebrado\n", encoding="utf-8")
        lista, ignorados = trace.vencidos(self.pasta, 90, AGORA)
        self.assertEqual(lista, ["T-001.jsonl"])
        self.assertEqual(ignorados, ["T-004.jsonl"])

    def test_cli_lista_sem_apagar_e_apaga_com_aplicar(self):
        antiga = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=200)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        caminho = self.gravar("T-001", ["iniciar", "concluir"], antiga)
        rodar = lambda *a: subprocess.run([sys.executable, "-I", str(base.SCRIPTS / "registrar-trace.py"), "limpar",
                                           "--raiz", str(self.raiz), *a], capture_output=True, text=True)
        r = rodar()
        self.assertEqual(r.returncode, 0)
        self.assertIn("vencido: T-001.jsonl", r.stdout)
        self.assertTrue(caminho.exists())
        r = rodar("--aplicar")
        self.assertIn("apagado: T-001.jsonl", r.stdout)
        self.assertFalse(caminho.exists())
        self.assertEqual(rodar("--dias", "0").returncode, 2)
        self.assertEqual(rodar("--dias", "3651").returncode, 2)

    def test_limpar_recusa_symlink_em_pasta_e_ignora_symlink_e_hardlink_folha(self):
        antiga = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=200)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        externo = self.raiz / "externo.jsonl"
        ev1 = dict(trace.montar("T-009", "desenvolvimento", "integrar", "iniciar"), seq=1, ts=antiga)
        ev2 = dict(trace.montar("T-009", "desenvolvimento", "integrar", "concluir"), seq=2, ts=antiga)
        externo.write_text(json.dumps(ev1) + "\n" + json.dumps(ev2) + "\n", encoding="utf-8")
        os.chmod(externo, 0o600)
        (self.pasta.caminho / "T-009.jsonl").symlink_to(externo)
        hard = self.gravar("T-010", ["iniciar", "concluir"], antiga)
        os.link(hard, self.raiz / "copia-hard.jsonl")
        r = subprocess.run([sys.executable, "-I", str(base.SCRIPTS / "registrar-trace.py"), "limpar",
                            "--raiz", str(self.raiz), "--aplicar"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(externo.exists())
        self.assertTrue(hard.exists())
        self.assertIn("T-009.jsonl", r.stderr)
        self.assertIn("T-010.jsonl", r.stderr)
        # Symlink na própria pasta traces recusa com saída 2
        raiz2 = self.raiz / "repo2"
        (raiz2 / ".puck").mkdir(parents=True)
        (raiz2 / ".puck" / "traces").symlink_to(self.pasta.caminho)
        r2 = subprocess.run([sys.executable, "-I", str(base.SCRIPTS / "registrar-trace.py"), "limpar",
                             "--raiz", str(raiz2), "--aplicar"], capture_output=True, text=True)
        self.assertEqual(r2.returncode, 2)


if __name__ == "__main__":
    unittest.main()
