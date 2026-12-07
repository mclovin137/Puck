import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


RAIZ_PROJETO = Path(__file__).resolve().parents[3]
CLI = RAIZ_PROJETO / "agents/scripts/verificar-paridade-clientes.py"
INICIO = "<!-- paridade:inicio -->"
FIM = "<!-- paridade:fim -->"


class ParidadeClientesTest(unittest.TestCase):
    def executar(self, raiz, *args):
        return subprocess.run(
            [sys.executable, "-I", str(CLI), "--raiz", str(raiz), *args],
            cwd=RAIZ_PROJETO, text=True, capture_output=True, check=False,
        )

    def copiar_projeto(self, pasta):
        destino = Path(pasta) / "projeto"
        shutil.copytree(RAIZ_PROJETO / "clientes", destino / "clientes")
        documento = "docs/guias/paridade-clientes.md"
        (destino / documento).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ_PROJETO / documento, destino / documento)
        return destino

    def escrever_marcadores(self, raiz, bloco="matriz antiga"):
        documento = raiz / "docs/guias/paridade-clientes.md"
        documento.parent.mkdir(parents=True, exist_ok=True)
        documento.write_text(f"# Matriz\n\n{INICIO}\n{bloco}\n{FIM}\n", encoding="utf-8")
        return documento

    def json_cli(self, raiz, *args):
        proc = self.executar(raiz, "--json", *args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    def test_baseline_real_tem_json_normalizado_e_matriz_conferivel(self):
        raiz = RAIZ_PROJETO
        proc = self.executar(raiz)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("| Capacidade | Claude | Codex |", proc.stdout)
        self.assertIn("| Inventário | Claude | Codex |", proc.stdout)
        self.assertIn("| escrita por papel | registrado", proc.stdout)
        dados = self.json_cli(raiz)
        self.assertEqual(dados["schema"], 1)
        self.assertEqual(dados["escopo"], "registro-estatico")
        self.assertIn("claude", dados["clientes"])
        self.assertIn("codex", dados["clientes"])
        self.assertEqual(self.executar(raiz, "--conferir").returncode, 0)

    def test_mutacao_de_hook_muda_matriz(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            antes = self.json_cli(raiz)
            hooks = raiz / "clientes/codex/hooks.json"
            dados = json.loads(hooks.read_text(encoding="utf-8"))
            dados["hooks"].pop("PreToolUse")
            hooks.write_text(json.dumps(dados), encoding="utf-8")
            depois = self.json_cli(raiz)
        self.assertNotEqual(antes["capacidades"], depois["capacidades"])

    def test_nome_em_echo_nao_comprova_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            hooks = raiz / "clientes/claude/settings.json"
            dados = json.loads(hooks.read_text(encoding="utf-8"))
            dados["hooks"]["PreToolUse"] = [{"matcher": "", "hooks": [
                {"type": "command", "command": "echo guarda-gate.py"}
            ]}]
            hooks.write_text(json.dumps(dados), encoding="utf-8")
            resultado = self.json_cli(raiz)
        capacidade = resultado["capacidades"]["guarda-gate"]
        self.assertEqual(capacidade["claude"]["estado"], "ausente")

    def test_evento_incorreto_nao_conta_como_cobertura(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            hooks = raiz / "clientes/claude/settings.json"
            dados = json.loads(hooks.read_text(encoding="utf-8"))
            dados["hooks"]["Stop"] = dados["hooks"].pop("PreToolUse")
            hooks.write_text(json.dumps(dados), encoding="utf-8")
            resultado = self.json_cli(raiz)
        self.assertEqual(resultado["capacidades"]["guarda-gate"]["claude"]["estado"], "ausente")

    def test_alias_codex_invalido_fora_da_pasta_e_symlink_retornam_2(self):
        for alias in ("../severino.toml", str(RAIZ_PROJETO / "clientes/codex/agents/severino.toml")):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as tmp:
                raiz = self.copiar_projeto(tmp)
                config = raiz / "clientes/codex/config.toml"
                texto = config.read_text(encoding="utf-8").replace(
                    'config_file = "agents/severino.toml"', f'config_file = "{alias}"'
                )
                texto += '\n[agents.alias_invalido]\nconfig_file = "' + alias + '"\n'
                config.write_text(texto, encoding="utf-8")
                proc = self.executar(raiz, "--json")
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertNotIn(alias, proc.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            agents = raiz / "clientes/codex/agents"
            (agents / "alvo.toml").write_text("name='alvo'", encoding="utf-8")
            (agents / "atalho.toml").symlink_to(agents / "alvo.toml")
            config = raiz / "clientes/codex/config.toml"
            config.write_text(config.read_text(encoding="utf-8") +
                              '\n[agents.atalho]\nconfig_file="agents/atalho.toml"\n', encoding="utf-8")
            proc = self.executar(raiz, "--json")
            self.assertEqual(proc.returncode, 2)

    def test_json_toml_estrutura_e_arquivo_ausente_retorna_2_sem_vazar_entrada(self):
        casos = (
            ("clientes/claude/settings.json", "{ segredo=bidi\\u202e"),
            ("clientes/codex/config.toml", "[agents\n segredo='NAO-IMPRIMIR'"),
            ("clientes/claude/settings.json", "[]"),
            ("clientes/codex/hooks.json", '{"hooks":{"PreToolUse":"NAO-IMPRIMIR"}}'),
        )
        for relativo, conteudo in casos:
            with self.subTest(relativo=relativo, conteudo=conteudo), tempfile.TemporaryDirectory() as tmp:
                raiz = self.copiar_projeto(tmp)
                (raiz / relativo).write_text(conteudo, encoding="utf-8")
                proc = self.executar(raiz, "--json")
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertNotIn("NAO-IMPRIMIR", proc.stderr)
                self.assertNotIn("segredo", proc.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            (raiz / "clientes/codex/hooks.json").unlink()
            proc = self.executar(raiz, "--json")
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("hooks.json", proc.stderr)

    def test_tipos_errados_nao_sao_tratados_como_ausentes(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            arquivo = raiz / "clientes/claude/settings.json"
            arquivo.write_text('{"hooks":{"Stop":[{"matcher":3,"hooks":[]}]}}', encoding="utf-8")
            proc = self.executar(raiz, "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("3", proc.stderr)

    def test_assimetrias_codex_sao_exibidas_sem_conclusao_de_paridade(self):
        resultado = self.json_cli(RAIZ_PROJETO)
        for nome in ("ficha-delegacao", "escrita-por-papel", "alerta-sessao"):
            self.assertEqual(resultado["capacidades"][nome]["codex"]["estado"], "ausente")
        self.assertEqual(resultado["escopo"], "registro-estatico")
        self.assertNotIn("paridade", resultado)

    def test_conferir_stale_retorna_1_e_json_nao_tem_mensagem_soltas(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            documento = self.escrever_marcadores(raiz, "conteúdo velho")
            proc = self.executar(raiz, "--conferir", "--json")
            self.assertEqual(proc.returncode, 1)
            self.assertNotIn("stale", proc.stdout.lower())
            self.assertEqual(json.loads(proc.stdout)["schema"], 1)
            documento.write_text("sem marcadores", encoding="utf-8")
            self.assertEqual(self.executar(raiz, "--conferir").returncode, 1)
            documento.write_text(f"{INICIO}\na\n{FIM}\n{INICIO}\nb\n{FIM}\n", encoding="utf-8")
            self.assertEqual(self.executar(raiz, "--conferir").returncode, 1)

    def test_saida_json_valida_deterministica_e_nao_expoe_comandos_config_ou_segredos(self):
        primeira = self.executar(RAIZ_PROJETO, "--json")
        segunda = self.executar(RAIZ_PROJETO, "--json")
        self.assertEqual(primeira.returncode, 0)
        self.assertEqual(primeira.stdout, segunda.stdout)
        json.loads(primeira.stdout)
        for proibido in ("gpt-6.1-sol", "guarda-gate.py", "49374", "__HOME__"):
            self.assertNotIn(proibido, primeira.stdout)

    def test_inventario_normaliza_nomes_e_preserva_associacoes(self):
        dados = self.json_cli(RAIZ_PROJETO)
        esperado = ["jarvis", "mcqueen", "mr-robot", "neo", "patrick-jane", "severino",
                    "sherlock", "spock", "tyrion", "yoda", "zima-blue"]
        self.assertEqual(dados["clientes"]["claude"]["papeis"], esperado)
        self.assertEqual(dados["clientes"]["codex"]["papeis"], esperado)
        self.assertEqual(dados["clientes"]["codex"]["aliases"]["patrick-jane"],
                         "clientes/codex/agents/patrick_jane.toml")
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            (raiz / "clientes/claude/agents/neo.md").unlink()
            assimetrico = self.json_cli(raiz)
            self.assertNotIn("neo", assimetrico["clientes"]["claude"]["papeis"])
            self.assertIn("neo", assimetrico["clientes"]["codex"]["papeis"])
            self.assertEqual(assimetrico["clientes"]["claude"]["adaptadores"], 10)

    def test_alterar_alvo_alias_valido_com_mesma_contagem_desatualiza_documento(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            self.assertEqual(self.executar(raiz, "--conferir").returncode, 0)
            config = raiz / "clientes/codex/config.toml"
            config.write_text(config.read_text(encoding="utf-8").replace(
                'config_file = "agents/severino.toml"', 'config_file = "agents/neo.toml"'), encoding="utf-8")
            dados = self.json_cli(raiz)
            self.assertEqual(len(dados["clientes"]["codex"]["aliases"]), 11)
            self.assertEqual(self.executar(raiz, "--conferir").returncode, 1)

    def test_matcher_personalizado_muda_evidencia_sem_expor_conteudo(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.copiar_projeto(tmp)
            arquivo = raiz / "clientes/claude/settings.json"
            original = self.json_cli(raiz)["capacidades"]["guarda-gate"]["claude"]
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            grupo = next(g for g in dados["hooks"]["PreToolUse"] if any(
                "guarda-gate.py" in h.get("command", "") for h in g["hooks"]))
            observados = []
            for matcher in ("Agent|Task", "SENTINELA_PRIVADA_A", "SENTINELA_PRIVADA_B"):
                grupo["matcher"] = matcher
                dados["env"] = {"SEGREDO_SINTETICO": "NAO_ECOAR_CONFIG"}
                arquivo.write_text(json.dumps(dados), encoding="utf-8")
                proc = self.executar(raiz, "--json")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertNotIn("SENTINELA_PRIVADA", proc.stdout + proc.stderr)
                self.assertNotIn("NAO_ECOAR_CONFIG", proc.stdout + proc.stderr)
                registro = json.loads(proc.stdout)["capacidades"]["guarda-gate"]["claude"]
                self.assertEqual(registro["estado"], "registrado")
                observados.append(registro)
                matriz = self.executar(raiz)
                self.assertNotIn("SENTINELA_PRIVADA", matriz.stdout + matriz.stderr)
                self.assertEqual(self.executar(raiz, "--conferir").returncode, 1)
            self.assertNotEqual(original, observados[0])
            self.assertNotEqual(observados[1], observados[2])
            for controle in (chr(0x202E), chr(0x85), chr(0x200B)):
                grupo["matcher"] = "SENTINELA_PRIVADA" + controle
                arquivo.write_text(json.dumps(dados), encoding="utf-8")
                proc = self.executar(raiz, "--json")
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertNotIn("SENTINELA_PRIVADA", proc.stderr)
                self.assertNotIn(controle, proc.stderr)

    def test_argumento_invalido_nao_ecoa_valor_recebido(self):
        proc = self.executar(RAIZ_PROJETO, "--SENTINELA_PRIVADA" + chr(0x202E))
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertNotIn("SENTINELA_PRIVADA", proc.stderr)
        self.assertNotIn(chr(0x202E), proc.stderr)


if __name__ == "__main__":
    unittest.main()
