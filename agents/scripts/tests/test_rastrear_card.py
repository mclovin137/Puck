"""INC-08 (rascunho): card → PR → trace."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import importlib.util

SCRIPTS = Path(__file__).resolve().parents[1]
SCRIPT = SCRIPTS / "rastrear-card.py"
spec = importlib.util.spec_from_file_location("trace_rastro_teste", SCRIPTS / "registrar-trace.py")
trace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trace)
TS = "2026-12-14T12:00:00+00:00"
HEAD = "b" * 40


class RastrearCard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)

    def gravar(self, card, eventos):
        pasta = trace.pasta_traces(self.raiz, criar=True)
        linhas = []
        for seq, (etapa, evento, campos) in enumerate(eventos, 1):
            ev = dict(trace.montar(card, "desenvolvimento", etapa, evento, **campos), seq=seq, ts=TS)
            linhas.append(json.dumps(ev, ensure_ascii=False, separators=(",", ":")))
        caminho = pasta / f"{card}.jsonl"
        caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        os.chmod(caminho, 0o600)

    def rodar(self, corpo, *extra):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--corpo", "-", "--raiz", str(self.raiz), *extra],
                              input=corpo, capture_output=True, text=True, timeout=20)

    def test_card_com_trace_gera_resumo_sem_texto_livre(self):
        self.gravar("T-007", [("refinar", "iniciar", {}),
                              ("refinar", "gate", {"gate": "plano-valido", "gate_resultado": "reprovado"}),
                              ("refinar", "gate", {"gate": "plano-valido", "gate_resultado": "ok"}),
                              ("implementar", "avancar", {"papel": "severino"}),
                              ("integrar", "concluir", {"head": HEAD})])
        r = self.rodar("## O quê\nAjuste PRIVATE_TEXT\n\nCard: T-007\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        dados = json.loads(r.stdout)
        self.assertEqual(dados, {"vinculo": "card", "card": "T-007", "trace": "valido", "fluxo": "desenvolvimento",
                                 "eventos": 5, "etapas": ["refinar", "implementar", "integrar"],
                                 "gates": {"plano-valido": "ok"}, "gates_reprovados": 1,
                                 "ultimo_evento": "concluir", "head": HEAD, "concluida": True})
        self.assertNotIn("PRIVATE", r.stdout)

    def test_sem_card_com_motivo_e_aceito_sem_copiar_o_motivo(self):
        r = self.rodar("Sem card: ajuste de documentação PRIVATE_TEXT\n")
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, {"vinculo": "sem-card"}))

    def test_declaracao_ausente_repetida_ou_malformada_reprova(self):
        for corpo in ("sem nada\n", "Card: T-001\nCard: T-002\n", "Card: T-1\n", "card: T-001\n",
                      "Card: T-001\nSem card: motivo qualquer aqui\n", "Sem card: curto\n"):
            with self.subTest(corpo=corpo):
                r = self.rodar(corpo)
                self.assertEqual(r.returncode, 1)
                self.assertIn("vínculo inválido", r.stderr)

    def test_card_sem_trace_so_falha_quando_exigido(self):
        self.assertEqual(json.loads(self.rodar("Card: T-009\n").stdout)["trace"], "ausente")
        self.assertEqual(self.rodar("Card: T-009\n", "--exigir-trace").returncode, 1)

    def test_trace_invalido_e_erro(self):
        pasta = trace.pasta_traces(self.raiz, criar=True)
        (pasta / "T-010.jsonl").write_text("quebrado\n", encoding="utf-8")
        self.assertEqual(self.rodar("Card: T-010\n").returncode, 2)

    def test_templates_de_pr_pedem_o_card(self):
        raiz = SCRIPTS.parents[1]
        for modelo in (".github/PULL_REQUEST_TEMPLATE.md", "agents/templates/projeto/.github/PULL_REQUEST_TEMPLATE.md"):
            with self.subTest(modelo=modelo):
                texto = (raiz / modelo).read_text(encoding="utf-8")
                self.assertIn("Card: T-NNN", texto)
                self.assertIn("Sem card:", texto)


if __name__ == "__main__":
    unittest.main()
