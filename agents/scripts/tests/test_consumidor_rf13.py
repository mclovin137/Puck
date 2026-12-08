"""Exercita a persistência da aplicação de exemplo sem exigir Docker."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import Mock, patch


EXEMPLO = Path(__file__).resolve().parents[2] / "templates/ci/exemplos/rf13"


def importar(nome):
    spec = importlib.util.spec_from_file_location(nome, EXEMPLO / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ConsumidorRF13Test(unittest.TestCase):
    def test_backup_restaurado_e_compativel_com_versao_anterior(self):
        app = importar("app")
        with tempfile.TemporaryDirectory() as pasta:
            banco = Path(pasta) / "app.sqlite"
            copia = Path(pasta) / "backup.sqlite"
            app.migrar(banco, 1)
            app.escrever(banco, 1, "preservado")
            app.migrar(banco, 2)
            app.migrar(banco, 2)
            with sqlite3.connect(banco) as conexao:
                self.assertIn("origem", {coluna[1] for coluna in conexao.execute("PRAGMA table_info(registros)")})
            app.copiar(banco, copia)
            app.escrever(banco, 2, "perdido")
            self.assertEqual(app.ler(banco), [[1, "preservado"], [2, "perdido"]])
            banco.unlink()
            app.copiar(copia, banco)
            self.assertEqual(app.ler(banco), [[1, "preservado"]])
            app.migrar(banco, 1)
            app.escrever(banco, 3, "gravado-apos-troca")
            self.assertEqual(app.ler(banco), [[1, "preservado"], [3, "gravado-apos-troca"]])

    def test_ensaio_instala_clis_e_cria_revisoes_no_consumidor_temporario(self):
        ensaio = importar("ensaiar")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            externo = raiz / "git-externo"
            repo = raiz / "consumidor"
            with patch.dict(os.environ, {"GIT_DIR": str(externo)}):
                fonte = ensaio.preparar_consumidor(repo, "python@sha256:" + "a" * 64)
                anterior = ensaio.commitar(repo, fonte, 1)
                candidato = ensaio.commitar(repo, fonte, 2)
            self.assertFalse(externo.exists())
            self.assertRegex(anterior, r"^[0-9a-f]{40}$")
            self.assertRegex(candidato, r"^[0-9a-f]{40}$")
            self.assertNotEqual(anterior, candidato)
            for nome in ("ambiente-efemero", "medir-restauracao", "conferir-rollback", "conferir-evidencias"):
                self.assertTrue((repo / f"scripts/ci/{nome}.py").is_file())
            self.assertFalse((fonte / "carga.py").exists())

    def test_carga_opcional_embute_o_medidor_instalado(self):
        ensaio = importar("ensaiar")
        with tempfile.TemporaryDirectory() as pasta:
            repo = Path(pasta) / "consumidor"
            fonte = ensaio.preparar_consumidor(repo, "python@sha256:" + "a" * 64, com_carga=True)
            self.assertEqual((fonte / "carga.py").read_bytes(), (repo / "scripts/ci/carga.py").read_bytes())

    def test_carga_preserva_aprovacao_ou_reprovacao_com_candidato_e_limpeza(self):
        ensaio = importar("ensaiar")
        candidato = {"commit": "a" * 40, "imagem": "sha256:" + "b" * 64}
        for codigo, resultado in ((0, "aprovado"), (1, "reprovado")):
            with self.subTest(codigo=codigo):
                executor = Mock()
                docker = executor.Docker.return_value
                relatorio = {"resultado": resultado}
                docker.rodar.return_value = CompletedProcess([], codigo, json.dumps(relatorio))
                prova = ensaio.ensaiar_carga(executor, "docker", "/config", candidato, 1800)
                self.assertEqual(prova, {"candidato": candidato, "codigo": codigo,
                                         "limpeza": "ok", "relatorio": relatorio})
                docker.subir.assert_called_once_with(candidato["imagem"])
                docker.rodar.assert_called_once_with(
                    "exec", docker.nome, "/usr/local/bin/python", "-IB", "/puck-estabilidade/carga.py",
                    "--porta", "8080", "--caminho", "/registros", "--duracao", "1800", "--taxa", "5",
                    "--p95-ms", "40", "--p99-ms", "80", "--erros-pct", "1", capturar=True, prazo=1830,
                )
                docker.limpar.assert_called_once_with(subida_incerta=False)

    def test_carga_sem_limpeza_confirmada_nao_emite_evidencia(self):
        ensaio = importar("ensaiar")
        executor = Mock()
        docker = executor.Docker.return_value
        docker.rodar.return_value = CompletedProcess([], 0, '{"resultado":"aprovado"}')
        docker.limpar.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Limpeza não confirmada"):
            ensaio.ensaiar_carga(executor, "docker", "/config", {"imagem": "simulada"}, 1)


if __name__ == "__main__":
    unittest.main()
