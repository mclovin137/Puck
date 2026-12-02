"""expor-composicao.py (v1.9.0 bloco 2c, D1): hook SessionStart que expõe a composição do perfil.

Contrato fixado por estes testes, além do quadro:
- `PUCK_VERIFICAR_PERFIL` aponta o script verificador (padrão: ~/.agents/scripts/verificar-perfil.py);
  o hook o executa como `<python> -I <script> --raiz <raiz Git> --composicao`, sem shell.
- `PUCK_TIMEOUT_PERFIL` (segundos) substitui o prazo padrão de 10 s.
- rc 0: stdout do verificador é o JSON de `--composicao`; "skills locais" são as chaves de `conteudos`
  fora de `sobrescritas`.
- rc 1: o motivo vem do stderr do verificador (`perfil recusado: <motivo>`).
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "agents/hooks/expor-composicao.py"
COMANDO = "python3 -I __HOME__/.agents/hooks/expor-composicao.py"
HASH = "ab" * 32


class ExporComposicaoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, capture_output=True)
        (self.repo / ".puck").mkdir()
        self.marca = self.base / "chamado.json"

    def falso(self, rc=0, stdout="", stderr="", dormir=0):
        """Verificador falso: registra argv em self.marca e responde com rc/stdout/stderr dados."""
        script = self.base / "verificador-falso.py"
        script.write_text(
            "import json, sys, time\n"
            f"open({str(self.marca)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
            f"time.sleep({dormir!r})\n"
            f"sys.stdout.write({stdout!r})\n"
            f"sys.stderr.write({stderr!r})\n"
            f"sys.exit({rc!r})\n")
        return script

    def rodar(self, verificador, cwd=None, bruto=None, timeout_perfil=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["PUCK_VERIFICAR_PERFIL"] = str(verificador)
        if timeout_perfil is not None:
            env["PUCK_TIMEOUT_PERFIL"] = str(timeout_perfil)
        entrada = bruto if bruto is not None else json.dumps({"hook_event_name": "SessionStart",
                                                              "cwd": str(cwd or self.repo)})
        r = subprocess.run([sys.executable, "-I", str(HOOK)], input=entrada, capture_output=True,
                           text=True, timeout=20, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def composicao(self, conteudos=None, sobrescritas=None):
        return json.dumps({"skills": ["a"], "hooks": [], "gates": [], "papeis": [],
                           "sobrescritas": sobrescritas or [], "conteudos": conteudos or {}, "hash": HASH})

    def arvore(self):
        return sorted(str(p.relative_to(self.repo)) for p in self.repo.rglob("*") if ".git" not in p.parts)

    def test_hook_existe(self):
        self.assertTrue(HOOK.is_file(), HOOK)

    def test_sem_puck_nada_impresso_e_verificador_nao_chamado(self):
        (self.repo / ".puck").rmdir()
        self.assertEqual(self.rodar(self.falso(stdout=self.composicao())), "")
        self.assertFalse(self.marca.exists())

    def test_puck_link_simbolico_e_ignorado(self):
        (self.repo / ".puck").rmdir()
        fora = self.base / "puck-fora"
        fora.mkdir()
        (self.repo / ".puck").symlink_to(fora, target_is_directory=True)
        self.assertEqual(self.rodar(self.falso(stdout=self.composicao())), "")
        self.assertFalse(self.marca.exists())

    def test_rc0_imprime_hash_completo_e_listas(self):
        antes = self.arvore()
        sub = self.repo / "sub"
        sub.mkdir()
        conteudos = {"minha-skill": {".claude/skills": "1"}, "padrao-visual": {".agents/skills": "2"}}
        saida = self.rodar(self.falso(stdout=self.composicao(conteudos, ["padrao-visual"])), cwd=sub)
        self.assertIn(f"Puck: composição do perfil {HASH}", saida)
        self.assertIn("skills locais: minha-skill", saida)
        self.assertIn("sobrescritas: padrao-visual", saida)
        self.assertEqual(json.loads(self.marca.read_text()), ["--raiz", str(self.repo), "--composicao"])
        self.assertEqual([p for p in self.arvore() if p != "sub"], antes)  # não grava nada no projeto

    def test_rc0_listas_vazias_sao_omitidas(self):
        saida = self.rodar(self.falso(stdout=self.composicao()))
        self.assertIn(HASH, saida)
        self.assertNotIn("skills locais", saida)
        self.assertNotIn("sobrescritas", saida)

    def test_rc1_motivo_saneado_em_uma_linha(self):
        motivo = ("skills: \x1b[31mvermelho\x07 ‮desvio⁦ \x85c1 ls​\nsegunda linha "
                  + "Z" * 5000)
        saida = self.rodar(self.falso(rc=1, stderr=f"perfil recusado: {motivo}\n"))
        linha = saida.rstrip("\n")
        self.assertIn("Puck: perfil recusado", linha)
        self.assertIn("Corrija .puck/perfil.json", linha)
        self.assertNotIn("\n", linha)
        proibidos = [hex(ord(c)) for c in linha if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")]
        self.assertEqual(proibidos, [])
        self.assertIn("vermelho", linha)
        self.assertGreater(linha.count("Z"), 0)
        self.assertLessEqual(linha.count("Z"), 300)

    def test_indisponivel_sem_quebrar(self):
        casos = {
            "ausente": (self.base / "nao-existe.py", None),
            "rc2": (self.falso(rc=2, stderr="catálogo inválido: x\n"), None),
            "json-invalido": (self.falso(rc=0, stdout="{nao json"), None),
        }
        for nome, (verificador, prazo) in casos.items():
            with self.subTest(caso=nome):
                self.assertIn("Puck: composição indisponível", self.rodar(verificador, timeout_perfil=prazo))

    def test_timeout_imprime_indisponivel(self):
        verificador = self.falso(stdout=self.composicao(), dormir=8)
        saida = self.rodar(verificador, timeout_perfil=1)
        self.assertIn("Puck: composição indisponível", saida)
        self.assertNotIn(HASH, saida)

    def test_fora_de_git_ou_entrada_invalida_sai_0_sem_saida(self):
        solto = self.base / "solto"
        (solto / ".puck").mkdir(parents=True)
        verificador = self.falso(stdout=self.composicao())
        self.assertEqual(self.rodar(verificador, cwd=solto), "")
        for bruto in ("{", "[]", "", json.dumps({"cwd": 3}), json.dumps({"x": 1})):
            with self.subTest(bruto=bruto):
                self.assertEqual(self.rodar(verificador, bruto=bruto), "")
        self.assertFalse(self.marca.exists())


class RegistroDoHookTest(unittest.TestCase):
    def comandos_session_start(self, arquivo):
        dados = json.loads((ROOT / arquivo).read_text())
        return [h for grupo in dados["hooks"]["SessionStart"] for h in grupo["hooks"]]

    def test_registrado_depois_de_marcar_memoria_nos_dois_clientes(self):
        for arquivo in ("clientes/claude/settings.json", "clientes/codex/hooks.json"):
            with self.subTest(arquivo=arquivo):
                hooks = self.comandos_session_start(arquivo)
                comandos = [h["command"] for h in hooks]
                memoria = next(i for i, c in enumerate(comandos) if c.endswith("marcar-memoria.sh"))
                self.assertIn(COMANDO, comandos)
                expor = comandos.index(COMANDO)
                self.assertGreater(expor, memoria)
                self.assertEqual(hooks[expor].get("timeout"), 15)


if __name__ == "__main__":
    unittest.main()
