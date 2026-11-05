import importlib.util, tempfile, unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("vi", RAIZ / "manutencao/verificar-instalacao.py")
vi = importlib.util.module_from_spec(spec); spec.loader.exec_module(vi)


class VerificarInstalacao(unittest.TestCase):
    def rodar(self, repo_files, inst_files):
        with tempfile.TemporaryDirectory() as t:
            r, i = Path(t) / "r", Path(t) / "i"
            for base, fs in ((r, repo_files), (i, inst_files)):
                for n, c in fs.items():
                    (base / n).parent.mkdir(parents=True, exist_ok=True); (base / n).write_text(c)
            return vi.comparar(r, i, "/home/x")

    def test_home_substituido_nao_diverge(self):
        self.assertEqual(self.rodar({"a.md": "__HOME__/x"}, {"a.md": "/home/x/x"}), [])

    def test_diverge_e_ausente(self):
        p = self.rodar({"a.md": "1", "b.md": "2"}, {"a.md": "9"})
        self.assertEqual(p, ["diverge: a.md", "não instalado: b.md"])

    def test_externa_ignorada_e_extra_apontado(self):
        p = self.rodar({}, {"skills/ai-memory-messaging/SKILL.md": "x", "skills/outra/SKILL.md": "y", ".puck-repo": "z"})
        self.assertEqual(p, ["só na instalação: skills/outra/SKILL.md"])


if __name__ == "__main__":
    unittest.main()
