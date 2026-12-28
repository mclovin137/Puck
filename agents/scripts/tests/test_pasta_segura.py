"""Pastas .puck/estado e .puck/traces abertas por descritor (INC-01, N5 do Neo): sem TOCTOU nos componentes."""

import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402

SEGURA = base.carregar("pasta_segura", base.SCRIPTS / "pasta_segura.py")


def modo(caminho):
    return stat.S_IMODE(os.lstat(caminho).st_mode)


def evento_trace(task="T-1"):
    return {"versao_esquema": 1, "seq": None, "ts": "2026-12-11T12:00:00+00:00", "task_id": task,
            "card_id": None, "fluxo": "desenvolvimento", "etapa": "refinar", "evento": "iniciar",
            "papel": None, "cliente": None, "modelo": None, "esforco": None, "skills": None,
            "arquivos": None, "tokens_in": None, "tokens_out": None, "gate": None,
            "gate_resultado": None, "head": None}


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        self.raiz = self.tmp / "repo"
        self.fora = self.tmp / "fora"
        self.raiz.mkdir()
        self.fora.mkdir()

    def trocar_por_link(self, pasta):
        """Simula a corrida: depois de aberta, a pasta vira symlink para fora do repositório."""
        pasta.rename(pasta.with_name(pasta.name + "-real"))
        pasta.symlink_to(self.fora, target_is_directory=True)
        return pasta.with_name(pasta.name + "-real")


class PastaSeguraTest(Base):
    def test_cria_componentes_e_ajusta_so_o_ultimo(self):
        pasta = SEGURA.abrir(self.raiz, [(".puck", 0o755), ("estado", 0o700)], criar=True)
        self.assertEqual(Path(os.fspath(pasta)), self.raiz / ".puck" / "estado")
        self.assertEqual(modo(self.raiz / ".puck" / "estado"), 0o700)

    def test_nao_muda_o_modo_de_puck_existente(self):
        (self.raiz / ".puck").mkdir(mode=0o700)
        os.chmod(self.raiz / ".puck", 0o700)
        SEGURA.abrir(self.raiz, [(".puck", 0o755), ("estado", 0o700)], criar=True)
        self.assertEqual(modo(self.raiz / ".puck"), 0o700)

    def test_ausente_sem_criar_devolve_none(self):
        self.assertIsNone(SEGURA.abrir(self.raiz, [(".puck", 0o755), ("estado", 0o700)]))

    def test_componente_symlink_e_recusado(self):
        (self.raiz / ".puck").symlink_to(self.fora, target_is_directory=True)
        with self.assertRaises(SEGURA.PastaInsegura):
            SEGURA.abrir(self.raiz, [(".puck", 0o755), ("estado", 0o700)], criar=True)
        self.assertEqual(list(self.fora.iterdir()), [])

    def test_componente_arquivo_e_recusado(self):
        (self.raiz / ".puck").write_text("x")
        with self.assertRaises(SEGURA.PastaInsegura):
            SEGURA.abrir(self.raiz, [(".puck", 0o755)])

    def test_gravacao_depois_da_troca_fica_na_pasta_original(self):
        pasta = SEGURA.abrir(self.raiz, [(".puck", 0o755), ("estado", 0o700)], criar=True)
        real = self.trocar_por_link(self.raiz / ".puck")
        pasta.gravar_atomico("T-1.json", b"{}")
        self.assertEqual((real / "estado" / "T-1.json").read_bytes(), b"{}")
        self.assertEqual(list(self.fora.iterdir()), [])
        self.assertEqual(modo(real / "estado" / "T-1.json"), 0o600)
        self.assertEqual([n for n in os.listdir(real / "estado") if n.startswith(".tmp-")], [])

    def test_abrir_nao_segue_link_no_arquivo(self):
        pasta = SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True)
        (self.raiz / ".puck" / "x.json").symlink_to(self.fora / "alvo")
        with self.assertRaises(OSError):
            pasta.abrir("x.json", os.O_RDWR | os.O_CREAT)
        self.assertFalse((self.fora / "alvo").exists())

    def test_nomes_com_barra_ou_ponto_ponto_sao_recusados(self):
        pasta = SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True)
        for nome in ("../x", "a/b", "..", ".", "", "a\0b"):
            with self.subTest(nome), self.assertRaises(SEGURA.PastaInsegura):
                pasta.abrir(nome, os.O_RDONLY)

    def test_fechar_invalida_fd_e_gerenciador_contexto(self):
        with SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True) as pasta:
            self.assertGreaterEqual(pasta.fd, 0)
        self.assertEqual(pasta.fd, -1)

    def test_subpasta_fecha_fd_quando_fchmod_falha(self):
        from unittest import mock
        fechados = []
        close_real = os.close

        def rastrear_close(fd):
            fechados.append(fd)
            return close_real(fd)

        with SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True) as pasta:
            with mock.patch.object(os, "fchmod", side_effect=PermissionError("negado")), \
                    mock.patch.object(os, "close", side_effect=rastrear_close):
                with self.assertRaises(PermissionError):
                    pasta.subpasta("estado", criar=True, modo=0o700)
        self.assertTrue(fechados, "fd da subpasta vazou ao falhar os.fchmod")

    def test_gravar_atomico_limpa_temporario_quando_replace_falha(self):
        with SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True) as pasta:
            (self.raiz / ".puck" / "destino").mkdir()
            with self.assertRaises(OSError):
                pasta.gravar_atomico("destino", b"novo")
            self.assertEqual([n for n in os.listdir(self.raiz / ".puck") if n.startswith(".tmp-")], [])
            self.assertTrue((self.raiz / ".puck" / "destino").is_dir())

    def test_abrir_log_fica_na_pasta_aberta_apos_troca_por_symlink(self):
        fluxo = base.carregar("fluxo_log_n5", base.SCRIPTS / "fluxo.py")
        gate = base.carregar("gate_log_n5", base.SCRIPTS / "registrar-gate.py")
        pasta = fluxo.pasta_estado(self.raiz, criar=True)
        real = self.trocar_por_link(self.raiz / ".puck")
        caminho, arquivo = gate.abrir_log(pasta, "T-1", "testes")
        with arquivo:
            arquivo.write(b"ok\n")
        logs_real = list((real / "estado" / "logs").glob("T-1-testes-*.log"))
        self.assertEqual(len(logs_real), 1)
        self.assertEqual(logs_real[0].read_bytes(), b"ok\n")
        self.assertEqual(list(self.fora.iterdir()), [])
        self.assertTrue(caminho.name.startswith("T-1-testes-"))

    def test_glob_e_existe_pelo_descritor(self):
        pasta = SEGURA.abrir(self.raiz, [(".puck", 0o755)], criar=True)
        (self.raiz / ".puck" / "a.json").write_text("{}")
        (self.raiz / ".puck" / "b.txt").write_text("")
        self.assertEqual([p.name for p in pasta.glob("*.json")], ["a.json"])
        self.assertTrue(pasta.existe("a.json"))
        self.assertFalse(pasta.existe("c.json"))


class TraceDepoisDaTrocaTest(Base):
    def test_gravar_trace_fica_na_pasta_aberta(self):
        trace = base.carregar("registrar_trace_n5", base.SCRIPTS / "registrar-trace.py")
        pasta = trace.pasta_traces(self.raiz, criar=True)
        real = self.trocar_por_link(self.raiz / ".puck")
        self.assertEqual(trace.gravar(pasta, evento_trace()), 1)
        self.assertEqual(len((real / "traces" / "T-1.jsonl").read_text().splitlines()), 1)
        self.assertEqual(list(self.fora.iterdir()), [])

    def test_pasta_traces_symlink_continua_recusada(self):
        trace = base.carregar("registrar_trace_n5b", base.SCRIPTS / "registrar-trace.py")
        (self.raiz / ".puck").mkdir()
        (self.raiz / ".puck" / "traces").symlink_to(self.fora, target_is_directory=True)
        with self.assertRaises(trace.TraceInvalido):
            trace.pasta_traces(self.raiz)


class EstadoDepoisDaTrocaTest(Base):
    def test_carregar_le_da_pasta_aberta_e_nao_do_link(self):
        fluxo = base.carregar("fluxo_n5", base.SCRIPTS / "fluxo.py")
        pasta = fluxo.pasta_estado(self.raiz, criar=True)
        self.trocar_por_link(self.raiz / ".puck")
        (self.fora / "estado").mkdir()
        (self.fora / "estado" / "T-1.json").write_text(json.dumps({"forjado": True}))
        with self.assertRaises(fluxo.Recusa):  # a pasta original está vazia
            fluxo.carregar(pasta, "T-1")

    def test_pasta_estado_symlink_continua_recusada(self):
        fluxo = base.carregar("fluxo_n5b", base.SCRIPTS / "fluxo.py")
        (self.raiz / ".puck").mkdir()
        (self.raiz / ".puck" / "estado").symlink_to(self.fora, target_is_directory=True)
        with self.assertRaises(fluxo.ErroFluxo):
            fluxo.pasta_estado(self.raiz)


class ClassificacaoTest(unittest.TestCase):
    def test_modulo_e_critico(self):
        politica = json.loads((base.SCRIPTS.parents[1] / "manutencao/politica-classificacao.json").read_text())["regras"]
        modulo = base.carregar("classificador_n5", base.SCRIPTS / "classificar-mudanca.py")
        self.assertEqual(modulo.classificar(["agents/scripts/pasta_segura.py"], "leve", politica)["nivel_efetivo"],
                         "critica")


if __name__ == "__main__":
    unittest.main()
