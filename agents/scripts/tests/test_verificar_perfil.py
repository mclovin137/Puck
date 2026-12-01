import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "verificar-perfil.py"
AGENTS = Path(__file__).resolve().parents[2]


def carregar():
    spec = importlib.util.spec_from_file_location("verificar_perfil", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def montar(base: Path):
    """Catálogo mínimo e projeto vazio em base; devolve (catalogo, raiz)."""
    cat = base / "catalogo"
    for skill in ("security-audit", "padrao-visual", "e2e-testing"):
        (cat / "skills" / skill).mkdir(parents=True)
        (cat / "skills" / skill / "SKILL.md").write_text("---\nname: x\n---\n")
    (cat / "agentes").mkdir()
    for papel in ("oraculo", "neo", "zima-blue"):
        (cat / "agentes" / f"{papel}.md").write_text("x")
    (cat / "agentes" / "README.md").write_text("x")
    (cat / "hooks").mkdir()
    for hook in ("guarda-gate.py", "marcar-memoria.sh"):
        (cat / "hooks" / hook).write_text("x")
    (cat / "fluxos").mkdir()
    (cat / "fluxos" / "f.json").write_text(json.dumps({"etapas": [
        {"id": "a", "gates": ["plano-valido", "ci-rapida"]}, {"id": "b", "gates": ["prd-valido"]}]}))
    (cat / "perfil").mkdir()
    (cat / "perfil" / "nucleo-protegido.json").write_text(json.dumps({
        "versao_esquema": 1, "skills": ["security-audit"], "hooks": ["guarda-gate.py"],
        "gates": ["plano-valido"], "papeis": ["oraculo"]}))
    raiz = base / "projeto"
    (raiz / ".puck").mkdir(parents=True)
    return cat, raiz


class VerificarPerfilTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.cat, self.raiz = montar(self.base)
        self.m = carregar()

    def perfil(self, dados):
        arq = self.raiz / ".puck" / "perfil.json"
        arq.write_text(json.dumps(dados) if not isinstance(dados, str) else dados)
        return arq

    def verificar(self, dados):
        return self.m.verificar(self.m.carregar_perfil(self.perfil(dados)), self.m.carregar_catalogo(self.cat), self.raiz)

    def recusa(self, dados, trecho):
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.verificar(dados)
        self.assertIn(trecho, str(erro.exception))

    def valido(self, **extra):
        base = {"versao_esquema": 1}
        base.update(extra)
        return base

    def test_perfil_ausente_equivale_a_vazio(self):
        perfil = self.m.carregar_perfil(self.raiz / ".puck" / "perfil.json")
        comp = self.m.verificar(perfil, self.m.carregar_catalogo(self.cat), self.raiz)
        self.assertEqual(comp["skills"], ["e2e-testing", "padrao-visual", "security-audit"])
        self.assertEqual(comp["papeis"], ["neo", "oraculo", "zima-blue"])

    def test_desliga_item_fora_do_nucleo(self):
        comp = self.verificar(self.valido(desligar={"skills": ["padrao-visual"], "papeis": ["zima-blue"]}))
        self.assertNotIn("padrao-visual", comp["skills"])
        self.assertNotIn("zima-blue", comp["papeis"])
        self.assertIn("security-audit", comp["skills"])

    def test_recusa_desligar_cada_categoria_do_nucleo(self):
        casos = {"skills": "security-audit", "hooks": "guarda-gate.py", "gates": "plano-valido", "papeis": "oraculo"}
        for categoria, item in casos.items():
            with self.subTest(categoria=categoria):
                self.recusa(self.valido(desligar={categoria: [item]}), "núcleo protegido")

    def test_recusa_item_desconhecido(self):
        self.recusa(self.valido(desligar={"skills": ["nao-existe"]}), "desconhecid")

    def test_recusa_chave_desconhecida_e_versao(self):
        self.recusa(self.valido(extra=1), "chave")
        self.recusa({"versao_esquema": 2}, "versao_esquema")
        self.recusa(self.valido(desligar={"comandos": ["x"]}), "chave")

    def test_recusa_tipos_e_duplicados(self):
        self.recusa(self.valido(desligar={"skills": "padrao-visual"}), "lista")
        self.recusa(self.valido(desligar={"skills": [1]}), "texto")
        self.recusa(self.valido(desligar={"skills": ["padrao-visual", "padrao-visual"]}), "duplicad")
        self.recusa(self.valido(desligar={"skills": ["../x"]}), "identificador")
        self.recusa("[]", "objeto")
        self.recusa("{", "JSON")

    def test_adiciona_skill_local_existente(self):
        local = self.raiz / "agents" / "skills" / "minha-skill"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("x")
        comp = self.verificar(self.valido(adicionar={"skills": ["minha-skill"]}))
        self.assertIn("minha-skill", comp["skills"])

    def test_recusa_adicionar_inexistente_ou_colisao_com_catalogo(self):
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "não encontrada")
        local = self.raiz / "agents" / "skills" / "padrao-visual"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("x")
        self.recusa(self.valido(adicionar={"skills": ["padrao-visual"]}), "já existe")

    def test_recusa_skill_local_com_link_simbolico(self):
        alvo = self.base / "fora"
        alvo.mkdir()
        (alvo / "SKILL.md").write_text("x")
        pasta = self.raiz / "agents" / "skills"
        pasta.mkdir(parents=True)
        (pasta / "minha-skill").symlink_to(alvo, target_is_directory=True)
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "link simbólico")

    def test_recusa_perfil_link_simbolico_e_grande(self):
        real = self.base / "real.json"
        real.write_text(json.dumps(self.valido()))
        arq = self.raiz / ".puck" / "perfil.json"
        arq.symlink_to(real)
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.carregar_perfil(arq)
        self.assertIn("link simbólico", str(erro.exception))
        arq.unlink()
        arq.write_text(" " * (70 * 1024))
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.carregar_perfil(arq)
        self.assertIn("grande", str(erro.exception))

    def test_hash_estavel_e_sensivel_a_composicao(self):
        a = self.verificar(self.valido(desligar={"skills": ["padrao-visual", "e2e-testing"]}))
        b = self.verificar(self.valido(desligar={"skills": ["e2e-testing", "padrao-visual"]}))
        c = self.verificar(self.valido(desligar={"skills": ["padrao-visual"]}))
        self.assertEqual(self.m.hash_composicao(a), self.m.hash_composicao(b))
        self.assertNotEqual(self.m.hash_composicao(a), self.m.hash_composicao(c))
        self.assertRegex(self.m.hash_composicao(a), r"^[0-9a-f]{64}$")

    def test_nucleo_real_existe_no_catalogo_real(self):
        cat = self.m.carregar_catalogo(AGENTS)
        nucleo = json.loads((AGENTS / "perfil" / "nucleo-protegido.json").read_text())
        for categoria in ("skills", "hooks", "gates", "papeis"):
            for item in nucleo[categoria]:
                self.assertIn(item, cat[categoria], f"{categoria}: {item}")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--catalogo", str(self.cat), "--raiz", str(self.raiz), *args],
                              capture_output=True, text=True)

    def test_cli_codigos_e_composicao(self):
        self.perfil(self.valido(desligar={"skills": ["padrao-visual"]}))
        ok = self.cli("--composicao")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        saida = json.loads(ok.stdout)
        self.assertNotIn("padrao-visual", saida["skills"])
        self.assertRegex(saida["hash"], r"^[0-9a-f]{64}$")
        self.perfil(self.valido(desligar={"gates": ["plano-valido"]}))
        recusado = self.cli()
        self.assertEqual(recusado.returncode, 1)
        self.assertIn("núcleo protegido", recusado.stderr)
        self.assertEqual(self.cli("--perfil", str(self.base / "nao-existe.json")).returncode, 0)
        self.assertEqual(subprocess.run([sys.executable, "-I", str(SCRIPT), "--x"], capture_output=True).returncode, 2)


if __name__ == "__main__":
    unittest.main()
