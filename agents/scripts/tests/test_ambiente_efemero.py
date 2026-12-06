"""Contrato do executor RF13 sem daemon, registry ou credenciais."""
from contextlib import redirect_stdout, redirect_stderr
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
EXECUTOR = ROOT / "agents/templates/ci/ambiente-efemero/executar.py"
IMAGEM = "sha256:" + "a" * 64
COMMIT = "b" * 40
CONTEINER = "c" * 64


def carregar():
    spec = importlib.util.spec_from_file_location("ambiente_efemero", EXECUTOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class AmbienteEfemeroTest(unittest.TestCase):
    def setUp(self):
        self.modulo = carregar()
        self.chamadas = []
        self.falhas = {}
        self.ids_limpeza = CONTEINER
        self.ids_apos_remocao = ""
        self.removeu = False
        self.imagem = {"Id": IMAGEM, "Config": {"Labels": {"org.opencontainers.image.revision": COMMIT},
                                                 "Volumes": None}}

    def docker(self, argv, **opcoes):
        self.assertEqual(argv[1:3], ["--host", "unix:///var/run/docker.sock"])
        self.assertEqual(argv[3], "--config")
        self.assertNotIn("DOCKER_HOST", opcoes["env"])
        comando = argv[5:]
        fase = comando[0]
        texto = ""
        if fase == "image":
            cfg = self.imagem["Config"]
            texto = json.dumps([self.imagem["Id"], cfg["Labels"]["org.opencontainers.image.revision"], cfg["Volumes"]])
        elif fase == "run":
            self.removeu = False
        elif fase == "ps":
            if self.removeu:
                fase = "ps-confirmacao"
                texto = self.ids_apos_remocao + "\n"
            else:
                texto = self.ids_limpeza + "\n"
        elif fase == "exec":
            fase = Path(comando[-1]).name
        self.chamadas.append((fase, comando))
        resultado = self.falhas.get(fase, 0)
        if resultado == "timeout":
            raise subprocess.TimeoutExpired(argv, opcoes["timeout"])
        if resultado == "sinal":
            self.modulo.interromper(None, None)
        if fase == "rm" and resultado == 0:
            self.removeu = True
        return subprocess.CompletedProcess(argv, resultado, stdout=texto, stderr="canario")

    def executar(self, imagem=IMAGEM):
        saida = io.StringIO()
        erros = io.StringIO()
        with (patch.object(self.modulo.shutil, "which", return_value="/usr/bin/docker"),
              patch.object(self.modulo.subprocess, "run", side_effect=self.docker),
              redirect_stdout(saida), redirect_stderr(erros)):
            codigo = self.modulo.main(["--imagem", imagem, "--commit", COMMIT, "--prazo", "1"])
        self.assertNotIn("canario", saida.getvalue() + erros.getvalue())
        return codigo, json.loads(saida.getvalue())

    def test_executa_etapas_em_ordem_e_limpa_conteiner_isolado(self):
        codigo, relatorio = self.executar()
        self.assertEqual(codigo, 0)
        self.assertEqual(relatorio["imagem"], IMAGEM)
        self.assertEqual(relatorio["commit"], COMMIT)
        self.assertEqual(relatorio["etapas"], dict.fromkeys(
            ("imagem", "subida", "migracao", "aplicacao", "saude", "e2e", "limpeza"), "ok"))
        fases = [fase for fase, _ in self.chamadas]
        self.assertEqual(fases, ["image", "run", "migrar", "servir", "saude", "e2e", "ps", "rm", "ps-confirmacao"])
        self.assertEqual(dict(self.chamadas)["ps"], dict(self.chamadas)["ps-confirmacao"])
        comando = dict(self.chamadas)["run"]
        self.assertIn("--network=none", comando)
        self.assertIn("--pull=never", comando)
        self.assertIn("--user=65532:65532", comando)
        self.assertIn("--cap-drop=ALL", comando)
        self.assertNotIn("--privileged", comando)
        nome = next(opcao for opcao in comando if opcao.startswith("--name="))
        self.assertRegex(nome, r"--name=puck-estab-[0-9a-f]{32}$")
        self.assertIn(CONTEINER, dict(self.chamadas)["rm"])
        self.chamadas.clear()
        _, repetido = self.executar()
        self.assertEqual(relatorio, repetido)
        self.assertNotIn(nome, dict(self.chamadas)["run"])

    def test_recusa_tag_mutavel_ou_imagem_de_outro_candidato(self):
        codigo, _ = self.executar("app:latest")
        self.assertEqual(codigo, 2)
        self.assertEqual(self.chamadas, [])
        self.imagem["Config"]["Labels"]["org.opencontainers.image.revision"] = "d" * 40
        self.assertEqual(self.executar()[0], 2)
        self.assertEqual([fase for fase, _ in self.chamadas], ["image"])

    def test_recusa_volume_da_imagem(self):
        self.imagem["Config"]["Volumes"] = {"/permanente": {}}
        self.assertEqual(self.executar()[0], 2)
        self.assertEqual(len(self.chamadas), 1)

    def test_falha_da_migracao_interrompe_e_limpa(self):
        self.falhas["migrar"] = 1
        codigo, relatorio = self.executar()
        self.assertEqual(codigo, 1)
        self.assertEqual(relatorio["etapas"]["migracao"], "falhou")
        self.assertEqual(relatorio["etapas"]["e2e"], "nao_executada")
        self.assertEqual(relatorio["etapas"]["limpeza"], "ok")
        self.assertNotIn("servir", dict(self.chamadas))

    def test_timeout_interrupcao_e_cleanup_reprovam(self):
        for falhas, etapa, estado in (({"e2e": "timeout"}, "e2e", "tempo_esgotado"),
                                     ({"e2e": "sinal"}, "e2e", "interrompida"),
                                     ({"rm": 1}, "limpeza", "falhou")):
            with self.subTest(falhas=falhas):
                self.chamadas.clear()
                self.falhas = falhas
                codigo, relatorio = self.executar()
                self.assertEqual(codigo, 2)
                self.assertEqual(relatorio["etapas"][etapa], estado)
                self.assertIn("rm", dict(self.chamadas))

    def test_prazo_de_saude_esgotado_interrompe_antes_do_e2e(self):
        self.falhas["saude"] = 1
        with (patch.object(self.modulo.time, "monotonic", side_effect=(0, 0, 0.5, 1)),
              patch.object(self.modulo.time, "sleep")):
            codigo, relatorio = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(relatorio["etapas"]["saude"], "tempo_esgotado")
        self.assertEqual(relatorio["etapas"]["limpeza"], "ok")
        self.assertNotIn("e2e", dict(self.chamadas))

    def test_cleanup_recusa_resultado_ambiguo_sem_apagar(self):
        self.ids_limpeza = CONTEINER + "\n" + "d" * 64
        codigo, relatorio = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(relatorio["etapas"]["limpeza"], "falhou")
        self.assertNotIn("rm", dict(self.chamadas))

    def test_cleanup_reprova_se_continuar_havendo_conteiner_com_a_label(self):
        self.ids_apos_remocao = CONTEINER
        codigo, relatorio = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(relatorio["etapas"]["limpeza"], "falhou")
        self.assertEqual([fase for fase, _ in self.chamadas].count("rm"), 1)

    def test_cleanup_reprova_se_a_consulta_final_falhar(self):
        for falha, estado in ((1, "falhou"), ("timeout", "tempo_esgotado")):
            with self.subTest(falha=falha):
                self.falhas["ps-confirmacao"] = falha
                codigo, relatorio = self.executar()
                self.assertEqual(codigo, 2)
                self.assertEqual(relatorio["etapas"]["limpeza"], estado)

    def test_template_instala_somente_com_a_opcao(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta)
            alvo = destino / "scripts/ci/ambiente-efemero.py"
            comando = [sys.executable, str(ROOT / "agents/scripts/aplicar-template-projeto.py"),
                       pasta, "--versao", "v0.0.1"]
            subprocess.run(comando, check=True, capture_output=True)
            self.assertFalse(alvo.exists())
            subprocess.run(comando + ["--com-estabilidade"], check=True, capture_output=True)
            self.assertEqual(alvo.read_bytes(), EXECUTOR.read_bytes())


if __name__ == "__main__":
    unittest.main()
