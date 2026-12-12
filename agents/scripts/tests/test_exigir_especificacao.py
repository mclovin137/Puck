"""v1.15.0, fatia 1 (D2): `exigir_especificacao` no gates.json trava o início do desenvolvimento sem especificação."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402
import test_verificar_rastreabilidade as spec  # noqa: E402

HLD = "# HLD — Cadastro\n\nComponentes e fronteiras.\n"
ADR_ACEITO = "---\ndate: 2026-12-12\nstatus: aceito\n---\n# ADR 001 — Fila\n"
ADR_PROPOSTO = "---\ndate: 2026-12-12\nstatus: proposta\n---\n# ADR 001 — Fila\n"


class ExigirEspecificacaoTest(base.Repo):
    gates = {**base.Repo.gates, "exigir_especificacao": True}

    def base_com(self, arquivos, gates=None):
        """Recria a base (origin/dev) com os arquivos de especificação dados."""
        self.git("switch", "-q", "dev")
        if gates is not None:
            self.configurar(gates)
        for caminho, conteudo in arquivos.items():
            self.escrever(caminho, conteudo)
        self.base = self.commit("Especificação")
        self.git("update-ref", "refs/remotes/origin/dev", self.base)
        self.git("switch", "-qC", "feat/y")

    def completa(self, **troca):
        arquivos = {"docs/hld/cadastro.md": HLD, spec.PRD_ALVO: spec.PRD,
                    "docs/cards/T-001.md": spec.card(1, [(1, "RF-001")])}
        arquivos.update(troca)
        return {k: v for k, v in arquivos.items() if v is not None}

    def test_sem_especificacao_recusa(self):
        self.base_com({})
        r = self.iniciar(task="T-001", codigo=1)
        self.assertIn("especificação", r.stdout + r.stderr)

    def test_especificacao_completa_inicia(self):
        self.base_com(self.completa())
        self.iniciar(task="T-001")

    def test_arquitetura_vem_primeiro(self):
        self.base_com(self.completa(**{"docs/hld/cadastro.md": None}))
        r = self.iniciar(task="T-001", codigo=1)
        self.assertIn("arquitetura", r.stdout + r.stderr)

    def test_adr_aceito_substitui_hld_mas_proposto_nao(self):
        self.base_com(self.completa(**{"docs/hld/cadastro.md": None, "docs/adr/001-fila.md": ADR_PROPOSTO}))
        self.iniciar(task="T-001", codigo=1)
        self.base_com({"docs/adr/001-fila.md": ADR_ACEITO})
        self.iniciar(task="T-001")

    def test_dispensa_de_arquitetura_com_motivo(self):
        gates = {**self.gates, "dispensa_arquitetura": "projeto de exemplo sem decisão estrutural"}
        self.base_com(self.completa(**{"docs/hld/cadastro.md": None}), gates=gates)
        self.iniciar(task="T-001")

    def test_dispensa_curta_e_invalida(self):
        gates = {**self.gates, "dispensa_arquitetura": "x"}
        self.base_com(self.completa(), gates=gates)
        r = self.iniciar(task="T-001", codigo=2)  # configuração inválida, não recusa de fluxo
        self.assertIn("dispensa_arquitetura", r.stdout + r.stderr)

    def test_prd_invalido_recusa(self):
        self.base_com(self.completa(**{spec.PRD_ALVO: "# PRD sem seções\n"}))
        r = self.iniciar(task="T-001", codigo=1)
        self.assertIn("PRD", r.stdout + r.stderr)

    def test_card_da_tarefa_obrigatorio(self):
        self.base_com(self.completa(**{"docs/cards/T-001.md": None}))
        r = self.iniciar(task="T-001", codigo=1)
        self.assertIn("T-001", r.stdout + r.stderr)

    def test_tarefa_sem_id_de_card_e_recusada(self):
        self.base_com(self.completa())
        r = self.iniciar(task="T-1", codigo=1)
        self.assertIn("T-NNN", r.stdout + r.stderr)

    def test_outros_fluxos_nao_exigem(self):
        self.base_com({})
        self.iniciar(fluxo="descoberta", task="T-001")


class SemExigenciaTest(base.Repo):
    def test_padrao_continua_sem_exigir(self):
        self.iniciar()


if __name__ == "__main__":
    unittest.main()
