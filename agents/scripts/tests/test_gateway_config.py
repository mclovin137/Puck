"""Gateway de IA (etapa G1): política, config gerada e chave local, sem rede nem modelo."""

import copy
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import tomllib
import unittest


RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "agents" / "scripts" / "gateway-config.py"
SPEC = importlib.util.spec_from_file_location("gateway_config", SCRIPT)
GW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GW)
POLITICA_REPO = RAIZ / "infra" / "gateway" / "gateway.toml"

BASE = {
    "versao": 1,
    "apis_pagas": False,
    "provedores": {
        "ollama": {"tipo": "ollama", "base_url": "http://127.0.0.1:11434"},
        "vllm": {"tipo": "openai-compativel", "base_url": "http://localhost:8000", "chave_env": "VLLM_CHAVE"},
    },
    "modelos": {
        "codigo-local": {"provedor": "ollama", "modelo": "qwen2.5-coder:7b"},
        "outro-local": {"provedor": "vllm", "modelo": "org/modelo-1"},
    },
    "aliases": {"puck/local": ["codigo-local"], "puck/leve": ["outro-local", "codigo-local"]},
}


def com(**mudancas):
    dados = copy.deepcopy(BASE)
    for caminho, valor in mudancas.items():
        alvo = dados
        partes = caminho.split("__")
        for parte in partes[:-1]:
            alvo = alvo[parte]
        alvo[partes[-1]] = valor
    return dados


class PoliticaTest(unittest.TestCase):
    def test_politica_do_repositorio_e_valida_e_so_local(self):
        politica = GW.ler_politica(POLITICA_REPO)
        self.assertIn("puck/local", politica["aliases"])
        for prov in politica["provedores"].values():
            self.assertTrue(GW.eh_loopback(prov["base_url"]))

    def test_politica_do_repositorio_sem_segredo_literal(self):
        dados = tomllib.loads(POLITICA_REPO.read_text(encoding="utf-8"))
        texto = json.dumps(dados).lower()
        self.assertNotIn("sk-", texto)
        self.assertNotIn("api_key", texto)

    def test_base_valida(self):
        politica = GW.validar(copy.deepcopy(BASE))
        self.assertEqual(politica["aliases"]["puck/leve"], ["outro-local", "codigo-local"])

    def test_recusa_provedor_remoto(self):
        for url in ("https://api.anthropic.com", "http://192.168.0.10:11434", "http://localhost.exemplo.com"):
            with self.subTest(url=url), self.assertRaisesRegex(GW.ErroGateway, "loopback"):
                GW.validar(com(provedores__ollama__base_url=url))

    def test_aceita_variantes_de_loopback(self):
        for url in ("http://127.0.0.2:11434", "http://[::1]:11434", "http://localhost:11434"):
            with self.subTest(url=url):
                GW.validar(com(provedores__ollama__base_url=url))

    def test_recusa_apis_pagas(self):
        with self.assertRaisesRegex(GW.ErroGateway, "G5"):
            GW.validar(com(apis_pagas=True))

    def test_recusa_segredo_literal_no_provedor(self):
        with self.assertRaisesRegex(GW.ErroGateway, "chave_env"):
            GW.validar(com(provedores__ollama__api_key="sk-real"))

    def test_chave_env_precisa_ser_nome_de_variavel(self):
        with self.assertRaisesRegex(GW.ErroGateway, "NOME"):
            GW.validar(com(provedores__vllm__chave_env="sk-colado-aqui"))

    def test_recusa_url_com_credencial(self):
        with self.assertRaisesRegex(GW.ErroGateway, "credencial"):
            GW.validar(com(provedores__ollama__base_url="http://user:senha@127.0.0.1:11434"))

    def test_recusa_chave_desconhecida_na_raiz(self):
        with self.assertRaisesRegex(GW.ErroGateway, "desconhecidas"):
            GW.validar(com(roteamento_magico=True))

    def test_exige_puck_local(self):
        with self.assertRaisesRegex(GW.ErroGateway, "puck/local"):
            GW.validar(com(aliases={"puck/leve": ["codigo-local"]}))

    def test_alias_e_modelos_validos(self):
        casos = [
            {"gpt-4": ["codigo-local"], "puck/local": ["codigo-local"]},
            {"puck/local": ["nao-existe"]},
            {"puck/local": []},
            {"puck/local": ["codigo-local", "codigo-local"]},
        ]
        for aliases in casos:
            with self.subTest(aliases=aliases), self.assertRaises(GW.ErroGateway):
                GW.validar(com(aliases=aliases))

    def test_tipo_desconhecido(self):
        with self.assertRaisesRegex(GW.ErroGateway, "tipo"):
            GW.validar(com(provedores__ollama__tipo="anthropic"))


class ConfigGeradaTest(unittest.TestCase):
    def setUp(self):
        self.config = GW.gerar_config(GW.validar(copy.deepcopy(BASE)))

    def test_conteudo_fora_dos_logs_e_chave_por_ambiente(self):
        self.assertIs(self.config["litellm_settings"]["turn_off_message_logging"], True)
        self.assertEqual(self.config["general_settings"]["master_key"], f"os.environ/{GW.CHAVE_ENV}")
        self.assertNotIn("sk-", json.dumps(self.config))

    def test_aliases_e_reserva_em_ordem(self):
        nomes = [m["model_name"] for m in self.config["model_list"]]
        self.assertEqual(nomes, ["puck/local", "puck/leve", "puck/leve--reserva-1"])
        self.assertEqual(self.config["router_settings"]["fallbacks"], [{"puck/leve": ["puck/leve--reserva-1"]}])

    def test_parametros_por_tipo(self):
        por_nome = {m["model_name"]: m["litellm_params"] for m in self.config["model_list"]}
        self.assertEqual(por_nome["puck/local"]["model"], "ollama_chat/qwen2.5-coder:7b")
        self.assertEqual(por_nome["puck/leve"]["api_base"], "http://localhost:8000/v1")
        self.assertEqual(por_nome["puck/leve"]["api_key"], "os.environ/VLLM_CHAVE")

    def test_saida_e_json_valido(self):
        json.loads(json.dumps(self.config))


class ChaveLocalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "gw"

    def test_cria_com_permissao_600_e_nao_sobrescreve(self):
        arquivo, criada = GW.criar_chave(self.dir)
        self.assertTrue(criada)
        self.assertEqual(stat.S_IMODE(arquivo.stat().st_mode), 0o600)
        conteudo = arquivo.read_text()
        self.assertRegex(conteudo, rf"^{GW.CHAVE_ENV}=sk-puck-\S{{40,}}\n$")
        _, criada_de_novo = GW.criar_chave(self.dir)
        self.assertFalse(criada_de_novo)
        self.assertEqual(arquivo.read_text(), conteudo)

    def test_recusa_chave_legivel_por_outros(self):
        arquivo, _ = GW.criar_chave(self.dir)
        os.chmod(arquivo, 0o644)
        with self.assertRaisesRegex(GW.ErroGateway, "chmod 600"):
            GW.criar_chave(self.dir)

    def test_gerar_grava_privado(self):
        saida = self.dir / "config.yaml"
        codigo = GW.main(["gerar", "--politica", str(POLITICA_REPO), "--saida", str(saida)])
        self.assertEqual(codigo, 0)
        self.assertEqual(stat.S_IMODE(saida.stat().st_mode), 0o600)


class SmokeTest(unittest.TestCase):
    def test_smoke_so_contra_loopback(self):
        with self.assertRaisesRegex(GW.ErroGateway, "local"):
            GW.smoke("https://gateway.exemplo.com", "sk-x", "puck/local")


if __name__ == "__main__":
    unittest.main()
